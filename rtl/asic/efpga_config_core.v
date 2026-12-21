`timescale 1ns / 1ps
`default_nettype none

// Bus-agnostic FABulous eFPGA configuration loader core.
//
// Simple valid/ready request interface:
//   - Request is accepted on a rising CLK when req_valid && req_ready.
//   - resp_valid pulses for one cycle when the operation has completed;
//     read data is valid in resp_rdata during that cycle and is held until the
//     next request.
//   - Register offsets use req_addr[4:0]; upper address decode belongs to the
//     bus wrapper / interconnect.
//   - Writes are full 32-bit words (req_wstrb == 4'hF); other strobes set the
//     sticky error bit without modifying state or emitting a config strobe.
//
// Register map (offsets):
//   0x00 CFG_CTRL (RW): bit0 enable, bit1 abort W1P, bit2 fabric_resetn,
//                       bit3 auto_sync
//   0x04 CFG_STATUS (RO): bit0 busy, bit1 sync_sent, bit2 frame_done,
//                        bit3 commit_done, bit4 error, [15:8] row_count,
//                        [31:16] word_count
//   0x08 CFG_FRAME_ADDR (RW): [31:27] column, [20] desync, [19:0] frame mask
//   0x0c CFG_DATA (WO): emit 32-bit row/stream word
//   0x10 CFG_COMMIT (WO): emit 0x00100000 desync word
//   0x14 CFG_SYNC (WO): emit 0xFAB0FAB1 sync word
module efpga_config_core #(
    parameter integer NumberOfRows = 6
) (
    input  wire        CLK,
    input  wire        RESET,        // active-low synchronous reset
    // Request interface
    input  wire        req_valid,
    output wire        req_ready,
    input  wire        req_we,
    input  wire [4:0]  req_addr,
    input  wire [31:0] req_wdata,
    input  wire [3:0]  req_wstrb,
    output reg  [31:0] resp_rdata,
    output reg         resp_valid,
    // FABulous eFPGA_top configuration interface
    output reg         fabric_resetn,
    output reg  [31:0] SelfWriteData,
    output reg         SelfWriteStrobe
);

    localparam [2:0] S_IDLE      = 3'd0;
    localparam [2:0] S_RESP      = 3'd1;
    localparam [2:0] S_SINGLE    = 3'd2;
    localparam [2:0] S_AUTO_SYNC = 3'd3;

    localparam [7:0]  NR = NumberOfRows;
    localparam [31:0] SYNC_WORD   = 32'hFAB0_FAB1;
    localparam [31:0] DESYNC_WORD = 32'h0010_0000;

    localparam [4:0] REG_CTRL       = 5'h00;
    localparam [4:0] REG_STATUS     = 5'h04;
    localparam [4:0] REG_FRAME_ADDR = 5'h08;
    localparam [4:0] REG_DATA       = 5'h0c;
    localparam [4:0] REG_COMMIT     = 5'h10;
    localparam [4:0] REG_SYNC       = 5'h14;

    reg [2:0]  state;
    reg        ctrl_enable;
    reg        ctrl_auto_sync;
    reg [31:0] frame_addr_r;
    reg        sync_sent;
    reg        frame_active;
    reg        frame_done;
    reg        commit_done;
    reg        error_r;
    reg [7:0]  row_count;
    reg [15:0] word_count;

    wire busy_status = (state != S_IDLE) || frame_active;

    function [15:0] sat_inc;
        input [15:0] value;
        begin
            sat_inc = (value == 16'hFFFF) ? value : (value + 16'd1);
        end
    endfunction

    assign req_ready = (state == S_IDLE);

    reg [31:0] rd_mux;
    always @* begin
        case (req_addr)
            REG_CTRL:       rd_mux = {28'b0, ctrl_auto_sync, fabric_resetn, 1'b0, ctrl_enable};
            REG_STATUS:     rd_mux = {word_count, row_count, 3'b000, error_r, commit_done, frame_done, sync_sent, busy_status};
            REG_FRAME_ADDR: rd_mux = frame_addr_r;
            default:        rd_mux = 32'b0;
        endcase
    end

    always @(posedge CLK) begin
        if (!RESET) begin
            state             <= S_IDLE;
            resp_rdata        <= 32'b0;
            resp_valid        <= 1'b0;
            SelfWriteData     <= 32'b0;
            SelfWriteStrobe   <= 1'b0;
            fabric_resetn     <= 1'b0;
            ctrl_enable       <= 1'b0;
            ctrl_auto_sync    <= 1'b0;
            frame_addr_r      <= 32'b0;
            sync_sent         <= 1'b0;
            frame_active      <= 1'b0;
            frame_done        <= 1'b0;
            commit_done       <= 1'b0;
            error_r           <= 1'b0;
            row_count         <= 8'b0;
            word_count        <= 16'b0;
        end else begin
            case (state)
                S_IDLE: begin
                    SelfWriteStrobe <= 1'b0;
                    resp_valid      <= 1'b0;
                    if (req_valid) begin
                        if (req_we) begin
                            if (req_wstrb != 4'hF) begin
                                error_r    <= 1'b1;
                                resp_rdata <= 32'b0;
                                resp_valid <= 1'b1;
                                state      <= S_RESP;
                            end else begin
                                case (req_addr)
                                    REG_CTRL: begin
                                        ctrl_enable    <= req_wdata[0];
                                        fabric_resetn  <= req_wdata[2];
                                        ctrl_auto_sync <= req_wdata[3];
                                        if (req_wdata[1]) begin
                                            frame_addr_r <= 32'b0;
                                            sync_sent    <= 1'b0;
                                            frame_active <= 1'b0;
                                            frame_done   <= 1'b0;
                                            commit_done  <= 1'b0;
                                            error_r      <= 1'b0;
                                            row_count    <= 8'b0;
                                            word_count   <= 16'b0;
                                        end
                                        resp_rdata <= 32'b0;
                                        resp_valid <= 1'b1;
                                        state      <= S_RESP;
                                    end
                                    REG_STATUS: begin
                                        // read-only
                                        resp_rdata <= 32'b0;
                                        resp_valid <= 1'b1;
                                        state      <= S_RESP;
                                    end
                                    REG_FRAME_ADDR: begin
                                        if (!ctrl_enable) begin
                                            error_r    <= 1'b1;
                                            resp_rdata <= 32'b0;
                                            resp_valid <= 1'b1;
                                            state      <= S_RESP;
                                        end else begin
                                            frame_addr_r <= req_wdata;
                                            row_count    <= 8'b0;
                                            frame_done   <= 1'b0;
                                            commit_done  <= 1'b0;
                                            frame_active <= ~req_wdata[20];
                                            if (ctrl_auto_sync && !sync_sent) begin
                                                SelfWriteData   <= SYNC_WORD;
                                                SelfWriteStrobe <= 1'b1;
                                                word_count      <= sat_inc(word_count);
                                                state           <= S_AUTO_SYNC;
                                            end else begin
                                                SelfWriteData   <= req_wdata;
                                                SelfWriteStrobe <= 1'b1;
                                                word_count      <= sat_inc(word_count);
                                                if (req_wdata[20]) begin
                                                    sync_sent <= 1'b0;
                                                end else if (ctrl_auto_sync) begin
                                                    sync_sent <= 1'b1;
                                                end
                                                state <= S_SINGLE;
                                            end
                                        end
                                    end
                                    REG_DATA: begin
                                        if (!ctrl_enable) begin
                                            error_r    <= 1'b1;
                                            resp_rdata <= 32'b0;
                                            resp_valid <= 1'b1;
                                            state      <= S_RESP;
                                        end else begin
                                            SelfWriteData   <= req_wdata;
                                            SelfWriteStrobe <= 1'b1;
                                            word_count      <= sat_inc(word_count);
                                            if (frame_active) begin
                                                if (row_count == NR) begin
                                                    error_r <= 1'b1;
                                                end else if (row_count + 8'd1 == NR) begin
                                                    row_count    <= NR;
                                                    frame_active <= 1'b0;
                                                    frame_done   <= 1'b1;
                                                end else begin
                                                    row_count <= row_count + 8'd1;
                                                end
                                            end
                                            state <= S_SINGLE;
                                        end
                                    end
                                    REG_COMMIT: begin
                                        if (!ctrl_enable) begin
                                            error_r    <= 1'b1;
                                            resp_rdata <= 32'b0;
                                            resp_valid <= 1'b1;
                                            state      <= S_RESP;
                                        end else begin
                                            SelfWriteData   <= DESYNC_WORD;
                                            SelfWriteStrobe <= 1'b1;
                                            word_count      <= sat_inc(word_count);
                                            commit_done     <= 1'b1;
                                            frame_active    <= 1'b0;
                                            row_count       <= 8'b0;
                                            sync_sent       <= 1'b0;
                                            state           <= S_SINGLE;
                                        end
                                    end
                                    REG_SYNC: begin
                                        if (!ctrl_enable) begin
                                            error_r    <= 1'b1;
                                            resp_rdata <= 32'b0;
                                            resp_valid <= 1'b1;
                                            state      <= S_RESP;
                                        end else begin
                                            SelfWriteData   <= SYNC_WORD;
                                            SelfWriteStrobe <= 1'b1;
                                            word_count      <= sat_inc(word_count);
                                            sync_sent       <= 1'b1;
                                            frame_active    <= 1'b0;
                                            row_count       <= 8'b0;
                                            state           <= S_SINGLE;
                                        end
                                    end
                                    default: begin
                                        resp_rdata <= 32'b0;
                                        resp_valid <= 1'b1;
                                        state      <= S_RESP;
                                    end
                                endcase
                            end
                        end else begin
                            // Read transaction
                            resp_rdata <= rd_mux;
                            resp_valid <= 1'b1;
                            state      <= S_RESP;
                        end
                    end
                end
                S_RESP: begin
                    resp_valid <= 1'b0;
                    SelfWriteStrobe <= 1'b0;
                    state <= S_IDLE;
                end
                S_SINGLE: begin
                    // ConfigFSM sampled the strobe on this edge.
                    SelfWriteStrobe <= 1'b0;
                    resp_rdata      <= 32'b0;
                    resp_valid      <= 1'b1;
                    state           <= S_RESP;
                end
                S_AUTO_SYNC: begin
                    // Sync word was sampled on this edge; present frame address.
                    SelfWriteData   <= frame_addr_r;
                    SelfWriteStrobe <= 1'b1;
                    word_count      <= sat_inc(word_count);
                    if (frame_addr_r[20]) begin
                        sync_sent    <= 1'b0;
                        frame_active <= 1'b0;
                    end else begin
                        sync_sent    <= 1'b1;
                        frame_active <= 1'b1;
                    end
                    state <= S_SINGLE;
                end
                default: begin
                    state           <= S_IDLE;
                    resp_valid      <= 1'b0;
                    SelfWriteStrobe <= 1'b0;
                end
            endcase
        end
    end
endmodule
`resetall
