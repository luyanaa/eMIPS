`timescale 1ns / 1ps
`default_nettype none

// AXI4-Lite slave wrapper for efpga_config_core.
// Single-outstanding implementation; AW and W channels are accepted
// independently, AR may be captured while waiting for W.  All responses are
// OKAY (2'b00); upper address decode is expected from the SoC interconnect
// and only address bits [4:0] are used for register offsets.
module efpga_config_axil #(
    parameter integer NumberOfRows = 6
) (
    input  wire        ACLK,
    input  wire        ARESETN,
    // Write address channel
    input  wire [31:0] AWADDR,
    input  wire [2:0]  AWPROT,
    input  wire        AWVALID,
    output wire        AWREADY,
    // Write data channel
    input  wire [31:0] WDATA,
    input  wire [3:0]  WSTRB,
    input  wire        WVALID,
    output wire        WREADY,
    // Write response channel
    output reg  [1:0]  BRESP,
    output reg         BVALID,
    input  wire        BREADY,
    // Read address channel
    input  wire [31:0] ARADDR,
    input  wire [2:0]  ARPROT,
    input  wire        ARVALID,
    output wire        ARREADY,
    // Read data channel
    output reg  [31:0] RDATA,
    output reg  [1:0]  RRESP,
    output reg         RVALID,
    input  wire        RREADY,
    // FABulous eFPGA_top configuration interface
    output wire        fabric_resetn,
    output wire [31:0] SelfWriteData,
    output wire        SelfWriteStrobe
);

    localparam [2:0] S_IDLE      = 3'd0;
    localparam [2:0] S_WRITE_REQ = 3'd1;
    localparam [2:0] S_WRITE_WAIT= 3'd2;
    localparam [2:0] S_BRESP     = 3'd3;
    localparam [2:0] S_READ_REQ  = 3'd4;
    localparam [2:0] S_READ_WAIT = 3'd5;
    localparam [2:0] S_RRESP     = 3'd6;

    reg [2:0]  state;
    reg        aw_pending;
    reg        w_pending;
    reg        ar_pending;
    reg [4:0]  aw_addr_r;
    reg [31:0] w_data_r;
    reg [3:0]  w_strb_r;
    reg [4:0]  ar_addr_r;

    wire        core_req_ready;
    wire        core_resp_valid;
    wire [31:0] core_resp_rdata;

    wire core_req_valid = (state == S_WRITE_REQ) || (state == S_READ_REQ);
    wire core_req_we    = (state == S_WRITE_REQ);
    wire [4:0] core_req_addr = (state == S_WRITE_REQ) ? aw_addr_r : ar_addr_r;
    wire [31:0] core_req_wdata = w_data_r;
    wire [3:0]  core_req_wstrb = w_strb_r;

    assign AWREADY = (state == S_IDLE) && !aw_pending;
    assign WREADY  = (state == S_IDLE) && !w_pending;
    assign ARREADY = (state == S_IDLE) && !ar_pending;

    wire _unused_prot = &{1'b0, AWPROT, ARPROT};

    efpga_config_core #(
        .NumberOfRows(NumberOfRows)
    ) core (
        .CLK(ACLK),
        .RESET(ARESETN),
        .req_valid(core_req_valid),
        .req_ready(core_req_ready),
        .req_we(core_req_we),
        .req_addr(core_req_addr),
        .req_wdata(core_req_wdata),
        .req_wstrb(core_req_wstrb),
        .resp_rdata(core_resp_rdata),
        .resp_valid(core_resp_valid),
        .fabric_resetn(fabric_resetn),
        .SelfWriteData(SelfWriteData),
        .SelfWriteStrobe(SelfWriteStrobe)
    );

    always @(posedge ACLK) begin
        if (!ARESETN) begin
            state          <= S_IDLE;
            aw_pending     <= 1'b0;
            w_pending      <= 1'b0;
            ar_pending     <= 1'b0;
            aw_addr_r      <= 5'b0;
            w_data_r       <= 32'b0;
            w_strb_r       <= 4'b0;
            ar_addr_r      <= 5'b0;
            BRESP          <= 2'b00;
            BVALID         <= 1'b0;
            RDATA          <= 32'b0;
            RRESP          <= 2'b00;
            RVALID         <= 1'b0;
        end else begin
            // Independent AW / W / AR channel capture when in IDLE.
            if (AWVALID && AWREADY) begin
                aw_pending <= 1'b1;
                aw_addr_r  <= AWADDR[4:0];
            end
            if (WVALID && WREADY) begin
                w_pending <= 1'b1;
                w_data_r  <= WDATA;
                w_strb_r  <= WSTRB;
            end
            if (ARVALID && ARREADY) begin
                ar_pending <= 1'b1;
                ar_addr_r  <= ARADDR[4:0];
            end

            case (state)
                S_IDLE: begin
                    if (aw_pending && w_pending) begin
                        aw_pending <= 1'b0;
                        w_pending  <= 1'b0;
                        state      <= S_WRITE_REQ;
                    end else if (ar_pending) begin
                        ar_pending <= 1'b0;
                        state      <= S_READ_REQ;
                    end
                end
                S_WRITE_REQ: begin
                    if (core_req_ready) state <= S_WRITE_WAIT;
                end
                S_WRITE_WAIT: begin
                    if (core_resp_valid) begin
                        BRESP  <= 2'b00;
                        BVALID <= 1'b1;
                        state  <= S_BRESP;
                    end
                end
                S_BRESP: begin
                    if (BVALID && BREADY) begin
                        BVALID <= 1'b0;
                        state  <= S_IDLE;
                    end
                end
                S_READ_REQ: begin
                    if (core_req_ready) state <= S_READ_WAIT;
                end
                S_READ_WAIT: begin
                    if (core_resp_valid) begin
                        RDATA  <= core_resp_rdata;
                        RRESP  <= 2'b00;
                        RVALID <= 1'b1;
                        state  <= S_RRESP;
                    end
                end
                S_RRESP: begin
                    if (RVALID && RREADY) begin
                        RVALID <= 1'b0;
                        state  <= S_IDLE;
                    end
                end
                default: begin
                    state <= S_IDLE;
                end
            endcase
        end
    end

endmodule
`resetall
