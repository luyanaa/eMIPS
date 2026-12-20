`timescale 1ns / 1ps
// Phase B ECP5 SRAM bridge backend: 64 KB on-chip block RAM window.
// Keeps the sram_controller register interface (base/tag/size at 0xFFFD0000)
// and replaces the external ZBT SRAM pins with a single-port DP16KD-backed
// bram_wrap.  Word address is ADDR_IN[15:2] (16K x 32 = 64 KB); higher address
// bits mirror within the window.
module sram_bridge(
    input  [24:0] ADDR_IN,
    input         BURST_ORDER,
    input  [1:0]  BYTES,
    input         CLOCK_MASK,
    input  [31:0] DATA_IN,
    input  [31:0] DQ_OUT,
    input  [3:0]  DQP_OUT,
    input         OE,
    input         RESET,
    input         SLEEP,
    input         SRAMCLK,
    input         SRT,
    input         WE,
    output [22:0] ADDR_OUT,
    output        CE2,
    output        CEN,
    output [31:0] DATA_OUT,
    output        DNE,
    output [31:0] DQ_IN,
    output [31:0] DQ_TR,
    output [3:0]  DQP_IN,
    output [3:0]  DQP_TR,
    output        MODE,
    output        NADVLD,
    output [3:0]  NBW,
    output        NCE1,
    output        NCE3,
    output        NOE,
    output        NWE,
    output [3:0]  PR,
    output        ZZ
);
    localparam integer WORD_ADDR_WIDTH = 14; // 16K x 32 = 64 KB

`ifdef SRAM_PRELOAD
    localparam INIT_FILE = "sim/build/prog_preload.hex";
`else
    localparam INIT_FILE = "";
`endif

    wire [3:0]  bw_n;
    wire        accept, mem_ce;
    wire [31:0] mem_dout;
    reg         busy, srt_seen, dne_r;
    reg  [31:0] data_out_r;

    bytesel2 bs(
        .ADDR  (ADDR_IN[1:0]),
        .BYTES (BYTES),
        .BW    (bw_n)
    );

    assign accept = SRT & ~srt_seen & ~busy & RESET;
    assign mem_ce = accept;

    bram_wrap #(
        .ADDR_WIDTH (WORD_ADDR_WIDTH),
        .DATA_WIDTH (32),
        .BYTE_WIDTH (4),
        .INIT_FILE  (INIT_FILE)
    ) u_mem (
        .clk  (SRAMCLK),
        .ce   (mem_ce),
        .we   (WE),
        .bwe  (~bw_n),
        .addr (ADDR_IN[2+WORD_ADDR_WIDTH-1:2]),
        .din  (DATA_IN),
        .dout (mem_dout)
    );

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
            end else if (busy && !SRT) begin
                busy  <= 1'b0;
                dne_r <= 1'b1;
                if (OE)
                    data_out_r <= mem_dout;
            end
        end
    end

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
