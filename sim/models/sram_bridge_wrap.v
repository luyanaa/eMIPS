`timescale 1ns / 1ps

// Simulation replacement for the board ZBT SRAM path
// (`sram_bridge` + `sram_interface`).  It keeps the original
// `sram_controller` configuration/endian logic and replaces the external
// ZBT SRAM pins with an on-chip memory wrapper:
//
//   default        -> sram_macro_wrap (ASIC macro wrapper + behavioral macro)
//   +define+SRAM_USE_BRAM -> bram_wrap (FPGA block RAM wrapper)
//
// The module name and port list match eMIPS_Sources/TISA/sram_bridge.v so it
// can be substituted in the simulation build without touching the original
// read-only sources.
module sram_bridge(
/*****Ports****************************************************************/
    input [24:0]    ADDR_IN,            /* Address bus from SRAM Controller */
    input           BURST_ORDER,        /* Mode Control */
    input [1:0]     BYTES,              /* Bytes to be written */
    input           CLOCK_MASK,         /* Clock Enable Control */
    input [31:0]    DATA_IN,            /* Data bus from SRAM Controller */
    input [31:0]    DQ_OUT,             /* Data bus from SRAM IC */
    input [3:0]     DQP_OUT,            /* Data bus parity from SRAM IC */
    input           OE,                 /* Output Enable */
    input           RESET,              /* System Reset */
    input           SLEEP,              /* Sleep Control */
    input           SRAMCLK,            /* SRAM Clock 50 - 100 MHZ */
    input           SRT,                /* Start */
    input           WE,                 /* Write Enable */
    output [22:0]   ADDR_OUT,           /* Address bus to SRAM IC */
    output          CE2,                /* Chipselect 2 */
    output          CEN,                /* Clock Enable */
    output [31:0]   DATA_OUT,           /* Data bus to SRAM Controller */
    output          DNE,                /* Done */
    output [31:0]   DQ_IN,              /* Data bus to SRAM IC */
    output [31:0]   DQ_TR,              /* Data bus Tristable Enable */
    output [3:0]    DQP_IN,             /* Data bus parity to SRAM IC */
    output [3:0]    DQP_TR,             /* Data bus parity Tristate Enable */
    output          MODE,               /* Mode */
    output          NADVLD,             /* Advanced Load */
    output [3:0]    NBW,                /* Byte Enable */
    output          NCE1,               /* Chipselect 1 */
    output          NCE3,               /* Chipselect 3 */
    output          NOE,                /* Output Enable to SRAM IC */
    output          NWE,                /* Write Enable to SRAM IC */
    output [3:0]    PR,                 /* Parity Error */
    output          ZZ                  /* Sleep */
);

    // eMIPS SRAM controller exposes a 16 MB byte aperture default; word
    // address is ADDR_IN[23:2] (ADDR_IN[24] is 0 for < 16 MB accesses).
    localparam integer WORD_ADDR_WIDTH = 22;
    localparam integer DATA_WIDTH     = 32;
    localparam integer BYTE_WIDTH     = DATA_WIDTH / 8;

`ifdef SRAM_PRELOAD
    localparam INIT_FILE = "sim/build/prog_preload.hex";
`else
    localparam INIT_FILE = "";
`endif

    wire [3:0] bw_n;                    /* active-low byte write selects */
    wire       accept;
    wire       mem_ce;
    wire [31:0] mem_dout;

    reg        busy;
    reg        srt_seen;
    reg        dne_r;
    reg [31:0] data_out_r;

    /* Byte enables follow the same bytesel2 mapping as the original path. */
    bytesel2 bs(
        .ADDR   (ADDR_IN[1:0]),
        .BYTES  (BYTES),
        .BW     (bw_n)
    );

    /* Accept a transaction once per SRT assertion, in the cycle where SRT
       first becomes visible to this bridge.  The synchronous memory wrapper
       performs the write or read on that SRAMCLK edge; read data returns from
       the wrapper one cycle later and is held in data_out_r until the next
       transaction. */
    assign accept = SRT & ~srt_seen & ~busy & RESET;
    assign mem_ce = accept;

`ifdef SRAM_USE_BRAM
    bram_wrap #(
        .ADDR_WIDTH (WORD_ADDR_WIDTH),
        .DATA_WIDTH (DATA_WIDTH),
        .BYTE_WIDTH (BYTE_WIDTH),
        .INIT_FILE  (INIT_FILE)
    ) u_mem (
        .clk  (SRAMCLK),
        .ce   (mem_ce),
        .we   (WE),
        .bwe  (~bw_n),
        .addr (ADDR_IN[23:2]),
        .din  (DATA_IN),
        .dout (mem_dout)
    );
`else
    sram_macro_wrap #(
        .ADDR_WIDTH (WORD_ADDR_WIDTH),
        .DATA_WIDTH (DATA_WIDTH),
        .BYTE_WIDTH (BYTE_WIDTH),
        .INIT_FILE  (INIT_FILE)
    ) u_mem (
        .clk  (SRAMCLK),
        .ce   (mem_ce),
        .we   (WE),
        .bwe  (~bw_n),
        .addr (ADDR_IN[23:2]),
        .din  (DATA_IN),
        .dout (mem_dout)
    );
`endif

    always @(posedge SRAMCLK) begin
        if (!RESET) begin
            busy       <= 1'b0;
            srt_seen   <= 1'b0;
            dne_r      <= 1'b1;
            data_out_r <= 32'b0;
        end else begin
            srt_seen <= SRT;
            if (accept) begin
                busy  <= 1'b1;
                dne_r <= 1'b0;
                if (!WE && OE)
                    data_out_r <= 32'b0; /* overwritten below when read data is valid */
            end else if (busy && !SRT) begin
                busy  <= 1'b0;
                dne_r <= 1'b1;
                if (OE)
                    data_out_r <= mem_dout;
            end
        end
    end

    /* Keep legacy ZBT pin outputs in inactive states; internal memory is used. */
    assign ADDR_OUT = {1'b0, ADDR_IN[24:2]};
    assign CE2      = 1'b0;
    assign CEN      = 1'b0;
    assign DATA_OUT = data_out_r;
    assign DNE      = dne_r;
    assign DQ_IN    = 32'b0;
    assign DQ_TR    = 32'b0;
    assign DQP_IN   = 4'b0;
    assign DQP_TR   = 4'b0;
    assign MODE     = 1'b0;
    assign NADVLD   = 1'b0;
    assign NBW      = bw_n;
    assign NCE1     = 1'b1;
    assign NCE3     = 1'b1;
    assign NOE      = 1'b1;
    assign NWE      = 1'b1;
    assign PR       = 4'b0;
    assign ZZ       = 1'b0;

endmodule
