`timescale 1ns / 1ps
`default_nettype none

// Wishbone B4 classic single-cycle ACK slave wrapper for efpga_config_core.
// Address bits [4:0] select the register offset; upper decode is provided by
// the Wishbone interconnect/decoder.  RST_I is active-high (converted to the
// core's active-low RESET); ERR_O is tied low (partial SEL writes set the
// core's error bit and otherwise complete normally).
module efpga_config_wb #(
    parameter integer NumberOfRows = 6
) (
    input  wire        CLK,
    input  wire        RST_I,
    input  wire        CYC_I,
    input  wire        STB_I,
    input  wire        WE_I,
    input  wire [3:0]  SEL_I,
    input  wire [31:0] ADR_I,
    input  wire [31:0] DAT_I,
    output reg  [31:0] DAT_O,
    output reg         ACK_O,
    output reg         ERR_O,
    // FABulous eFPGA_top configuration interface
    output wire        fabric_resetn,
    output wire [31:0] SelfWriteData,
    output wire        SelfWriteStrobe
);

    localparam [1:0] W_IDLE = 2'd0;
    localparam [1:0] W_REQ  = 2'd1;
    localparam [1:0] W_WAIT = 2'd2;
    localparam [1:0] W_ACK  = 2'd3;

    reg [1:0]  state;
    reg        we_r;
    reg [3:0]  sel_r;
    reg [4:0]  addr_r;
    reg [31:0] data_r;

    wire        core_req_ready;
    wire        core_resp_valid;
    wire [31:0] core_resp_rdata;
    wire        core_req_valid = (state == W_REQ);

    efpga_config_core #(
        .NumberOfRows(NumberOfRows)
    ) core (
        .CLK(CLK),
        .RESET(~RST_I),
        .req_valid(core_req_valid),
        .req_ready(core_req_ready),
        .req_we(we_r),
        .req_addr(addr_r),
        .req_wdata(data_r),
        .req_wstrb(sel_r),
        .resp_rdata(core_resp_rdata),
        .resp_valid(core_resp_valid),
        .fabric_resetn(fabric_resetn),
        .SelfWriteData(SelfWriteData),
        .SelfWriteStrobe(SelfWriteStrobe)
    );

    always @(posedge CLK) begin
        if (RST_I) begin
            state <= W_IDLE;
            we_r  <= 1'b0;
            sel_r <= 4'b0;
            addr_r <= 5'b0;
            data_r <= 32'b0;
            DAT_O <= 32'b0;
            ACK_O <= 1'b0;
            ERR_O <= 1'b0;
        end else begin
            case (state)
                W_IDLE: begin
                    ACK_O <= 1'b0;
                    ERR_O <= 1'b0;
                    if (CYC_I && STB_I) begin
                        we_r   <= WE_I;
                        sel_r  <= SEL_I;
                        addr_r <= ADR_I[4:0];
                        data_r <= DAT_I;
                        state  <= W_REQ;
                    end
                end
                W_REQ: begin
                    if (core_req_ready) state <= W_WAIT;
                end
                W_WAIT: begin
                    if (core_resp_valid) begin
                        DAT_O <= core_resp_rdata;
                        ACK_O <= 1'b1;
                        state <= W_ACK;
                    end
                end
                W_ACK: begin
                    ACK_O <= 1'b0;
                    state <= W_IDLE;
                end
                default: begin
                    state <= W_IDLE;
                    ACK_O <= 1'b0;
                    ERR_O <= 1'b0;
                end
            endcase
        end
    end

endmodule
`resetall
