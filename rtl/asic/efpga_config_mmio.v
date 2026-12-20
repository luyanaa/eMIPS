`timescale 1ns / 1ps
`default_nettype none

// eMIPS MMIO loader for the FABulous eFPGA parallel configuration port.
//
// Word-addressed peripheral in the eMIPS TISA peripheral style (active-low
// RESET, SRT/OE/WE/DNE handshake).  It converts 32-bit CPU writes into the
// eFPGA_Config SelfWriteData/SelfWriteStrobe stream and owns the fabric reset.
//
// Register map (offsets from CADDR, default 0xFFEE1000):
//   0x00 CFG_CTRL (RW)
//        bit0 enable       allow config stream writes
//        bit1 abort        W1P: clear sync/frame/counter/error state
//        bit2 fabric_resetn  direct value driven to fabric resetn (1=run)
//        bit3 auto_sync    auto-send 0xFAB0FAB1 before the first frame address
//   0x04 CFG_STATUS (RO)
//        bit0 busy         state machine active or a frame is in progress
//        bit1 sync_sent    sync header sent since last abort/commit/desync
//        bit2 frame_done   sticky: NumberOfRows row words written for a frame
//        bit3 commit_done  sticky: CFG_COMMIT emitted desync word
//        bit4 error        sticky: write attempted while disabled or frame overflow
//        [15:8] row_count  row words written in the current frame
//        [31:16] word_count  number of SelfWriteStrobe words emitted (saturating)
//   0x08 CFG_FRAME_ADDR (RW)
//        write [31:27]=column, [20]=desync, [19:0]=frame strobe mask; emits word
//        (automatically preceded by sync header when CTRL.auto_sync=1 and the
//        stream is currently unsynchronised).  Read returns last stored word.
//   0x0c CFG_DATA (WO)
//        emit one 32-bit row-data word (or raw stream word when no frame active)
//   0x10 CFG_COMMIT (WO)
//        emit 0x00100000 desync word (terminate frame stream)
//   0x14 CFG_SYNC (WO)
//        emit 0xFAB0FAB1 sync header explicitly (raw-stream mode helper)
//
// Writes are 32-bit word accesses; BYTES is accepted for interface
// compatibility but byte-masked updates are not implemented.
module efpga_config_mmio #(
    parameter [31:0] CADDR = 32'hFFEE1000,
    parameter integer NumberOfRows = 6
) (
    input  wire        CLK,
    input  wire        RESET,       // active-low, matches TISA controllers
    input  wire [31:0] ADDR_IN,
    input  wire [1:0]  BYTES,
    input  wire [31:0] DATA_IN,
    input  wire        OE,
    input  wire        WE,
    input  wire        SRT,
    output wire [31:0] DATA_OUT,
    output wire        DNE,
    // FABulous eFPGA_top configuration interface
    output reg         fabric_resetn,
    output reg  [31:0] SelfWriteData,
    output reg         SelfWriteStrobe
);

    localparam [2:0] S_IDLE      = 3'd0;
    localparam [2:0] S_HOLD      = 3'd1;
    localparam [2:0] S_SINGLE    = 3'd2;
    localparam [2:0] S_AUTO_SYNC = 3'd3;

    localparam [7:0] NR = NumberOfRows;
    localparam [31:0] SYNC_WORD = 32'hFAB0_FAB1;
    localparam [31:0] DESYNC_WORD = 32'h0010_0000;

    localparam [4:0] REG_CTRL       = 5'h00;
    localparam [4:0] REG_STATUS     = 5'h04;
    localparam [4:0] REG_FRAME_ADDR = 5'h08;
    localparam [4:0] REG_DATA       = 5'h0c;
    localparam [4:0] REG_COMMIT     = 5'h10;
    localparam [4:0] REG_SYNC       = 5'h14;

    reg [2:0]  state;
    reg        dne_r;

    reg        ctrl_enable;
    reg        ctrl_auto_sync;
    reg        ctrl_fabric_run;
    reg [31:0] frame_addr_r;
    reg        sync_sent;
    reg        frame_active;
    reg        frame_done;
    reg        commit_done;
    reg        error_r;
    reg [7:0]  row_count;
    reg [15:0] word_count;

    wire sel_wire = (ADDR_IN[31:5] == CADDR[31:5]);
    wire busy_status = (state != S_IDLE) || frame_active;

    function [15:0] sat_inc;
        input [15:0] value;
        begin
            sat_inc = (value == 16'hFFFF) ? value : (value + 16'd1);
        end
    endfunction

    assign DNE = dne_r;

    // Combinational register read mux, gated so unselected peripherals drive 0
    // onto the shared peripheral read bus.
    reg [31:0] rd_mux;
    always @* begin
        case (ADDR_IN[4:0])
            REG_CTRL:       rd_mux = {28'b0, ctrl_auto_sync, ctrl_fabric_run, 1'b0, ctrl_enable};
            REG_STATUS:     rd_mux = {word_count, row_count, 3'b000, error_r, commit_done, frame_done, sync_sent, busy_status};
            REG_FRAME_ADDR: rd_mux = frame_addr_r;
            default:        rd_mux = 32'b0;
        endcase
    end
    assign DATA_OUT = (sel_wire && OE) ? rd_mux : 32'b0;

    // BYTES is not used: loader writes are full 32-bit words.
    wire _unused_bytes = &{1'b0, BYTES};

    always @(posedge CLK) begin
        if (!RESET) begin
            state             <= S_IDLE;
            dne_r             <= 1'b1;
            SelfWriteData     <= 32'b0;
            SelfWriteStrobe   <= 1'b0;
            ctrl_enable       <= 1'b0;
            ctrl_auto_sync    <= 1'b0;
            ctrl_fabric_run   <= 1'b0;
            fabric_resetn     <= 1'b0;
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
                    dne_r           <= 1'b1;
                    SelfWriteStrobe <= 1'b0;
                    if (SRT && sel_wire) begin
                        dne_r <= 1'b0;
                        if (WE) begin
                            case (ADDR_IN[4:0])
                                REG_CTRL: begin
                                    ctrl_enable     <= DATA_IN[0];
                                    ctrl_fabric_run <= DATA_IN[2];
                                    ctrl_auto_sync  <= DATA_IN[3];
                                    fabric_resetn   <= DATA_IN[2];
                                    if (DATA_IN[1]) begin
                                        frame_addr_r <= 32'b0;
                                        sync_sent    <= 1'b0;
                                        frame_active <= 1'b0;
                                        frame_done   <= 1'b0;
                                        commit_done  <= 1'b0;
                                        error_r      <= 1'b0;
                                        row_count    <= 8'b0;
                                        word_count   <= 16'b0;
                                    end
                                    state <= S_HOLD;
                                end
                                REG_STATUS: begin
                                    // read-only
                                    state <= S_HOLD;
                                end
                                REG_FRAME_ADDR: begin
                                    if (!ctrl_enable) begin
                                        error_r <= 1'b1;
                                        state <= S_HOLD;
                                    end else begin
                                        frame_addr_r <= DATA_IN;
                                        row_count    <= 8'b0;
                                        frame_done   <= 1'b0;
                                        commit_done  <= 1'b0;
                                        frame_active <= ~DATA_IN[20];
                                        if (ctrl_auto_sync && !sync_sent) begin
                                            SelfWriteData   <= SYNC_WORD;
                                            SelfWriteStrobe <= 1'b1;
                                            word_count      <= sat_inc(word_count);
                                            state           <= S_AUTO_SYNC;
                                        end else begin
                                            SelfWriteData   <= DATA_IN;
                                            SelfWriteStrobe <= 1'b1;
                                            word_count      <= sat_inc(word_count);
                                            if (DATA_IN[20]) begin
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
                                        error_r <= 1'b1;
                                        state <= S_HOLD;
                                    end else begin
                                        SelfWriteData   <= DATA_IN;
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
                                        error_r <= 1'b1;
                                        state <= S_HOLD;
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
                                        error_r <= 1'b1;
                                        state <= S_HOLD;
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
                                    state <= S_HOLD;
                                end
                            endcase
                        end else begin
                            // OE read or idle bus cycle
                            state <= S_HOLD;
                        end
                    end
                end
                S_HOLD: begin
                    dne_r           <= 1'b1;
                    SelfWriteStrobe <= 1'b0;
                    state           <= S_IDLE;
                end
                S_SINGLE: begin
                    dne_r           <= 1'b1;
                    SelfWriteStrobe <= 1'b0;
                    state           <= S_IDLE;
                end
                S_AUTO_SYNC: begin
                    // Sync word was on the bus during this cycle; ConfigFSM
                    // sampled it on this edge.  Present the frame address next.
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
                    dne_r           <= 1'b1;
                    SelfWriteStrobe <= 1'b0;
                    state           <= S_IDLE;
                end
            endcase
        end
    end

endmodule
`resetall
