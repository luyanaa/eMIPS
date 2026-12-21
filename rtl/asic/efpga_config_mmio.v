`timescale 1ns / 1ps
`default_nettype none

// eMIPS TISA-style MMIO wrapper for efpga_config_core (legacy SRT/OE/WE/DNE
// peripheral bus).  Keeps the existing register map/address at CADDR; the
// bus-agnostic logic lives in efpga_config_core.v.
module efpga_config_mmio #(
    parameter [31:0] CADDR = 32'hFFEE1000,
    parameter integer NumberOfRows = 6
) (
    input  wire        CLK,
    input  wire        RESET,       // active-low synchronous reset
    input  wire [31:0] ADDR_IN,
    input  wire [1:0]  BYTES,
    input  wire [31:0] DATA_IN,
    input  wire        OE,
    input  wire        WE,
    input  wire        SRT,
    output wire [31:0] DATA_OUT,
    output wire        DNE,
    // FABulous eFPGA_top configuration interface
    output wire        fabric_resetn,
    output wire [31:0] SelfWriteData,
    output wire        SelfWriteStrobe
);

    localparam [1:0] W_IDLE = 2'd0;
    localparam [1:0] W_REQ  = 2'd1;
    localparam [1:0] W_WAIT = 2'd2;

    wire sel_wire = (ADDR_IN[31:5] == CADDR[31:5]);

    reg [1:0]  state;
    reg        dne_r;
    reg        we_lat;
    reg [4:0]  addr_lat;
    reg [31:0] data_lat;
    reg [31:0] data_out_r;

    wire        core_req_valid;
    wire        core_req_ready;
    wire        core_resp_valid;
    wire [31:0] core_resp_rdata;

    // The memory_controller endian-flips the CPU data bus into peripheral
    // coordinates before distribution (edfin/data_align) and flips the read
    // data again on the way back (edfout).  Every legacy peripheral therefore
    // byte-reverses DATA_IN on the way in and DATA_OUT on the way out (see
    // usart_controller/gpio_controller/timer_controller endianflip32 usage).
    // Without these flips a CPU write of 32'h0000000D arrives as 32'h0D000000
    // and a readback is scrambled accordingly.
    wire [31:0] data_in_flip = {DATA_IN[7:0], DATA_IN[15:8],
                                DATA_IN[23:16], DATA_IN[31:24]};
    wire [31:0] data_out_flip = {data_out_r[7:0], data_out_r[15:8],
                                 data_out_r[23:16], data_out_r[31:24]};

    assign core_req_valid = (state == W_REQ);
    assign DATA_OUT       = (sel_wire && OE) ? data_out_flip : 32'b0;
    assign DNE            = dne_r;
    wire _unused_bytes    = &{1'b0, BYTES};

    efpga_config_core #(
        .NumberOfRows(NumberOfRows)
    ) core (
        .CLK(CLK),
        .RESET(RESET),
        .req_valid(core_req_valid),
        .req_ready(core_req_ready),
        .req_we(we_lat),
        .req_addr(addr_lat),
        .req_wdata(data_lat),
        .req_wstrb(4'hF),
        .resp_rdata(core_resp_rdata),
        .resp_valid(core_resp_valid),
        .fabric_resetn(fabric_resetn),
        .SelfWriteData(SelfWriteData),
        .SelfWriteStrobe(SelfWriteStrobe)
    );

    always @(posedge CLK) begin
        if (!RESET) begin
            state      <= W_IDLE;
            dne_r      <= 1'b1;
            we_lat     <= 1'b0;
            addr_lat   <= 5'b0;
            data_lat   <= 32'b0;
            data_out_r <= 32'b0;
        end else begin
            case (state)
                W_IDLE: begin
                    dne_r <= 1'b1;
                    if (SRT && sel_wire) begin
                        dne_r      <= 1'b0;
                        we_lat     <= WE;
                        addr_lat   <= ADDR_IN[4:0];
                        data_lat   <= data_in_flip;
                        data_out_r <= 32'b0;
                        state      <= W_REQ;
                    end
                end
                W_REQ: begin
                    if (core_req_ready) begin
                        state <= W_WAIT;
                    end
                end
                W_WAIT: begin
                    if (core_resp_valid) begin
                        data_out_r <= core_resp_rdata;
                        dne_r      <= 1'b1;
                        state      <= W_IDLE;
                    end
                end
                default: begin
                    state <= W_IDLE;
                    dne_r <= 1'b1;
                end
            endcase
        end
    end

endmodule
`resetall
