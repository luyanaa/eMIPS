`timescale 1ns / 1ps
`default_nettype none

// ============================================================================
// Behavioral simulation replacement for the FABulous eFPGA_top_bridge fabric
// (used by sim/run_asic_efpga_sim.sh).
//
// Why this exists: the generated fabric RTL (LUT4AB switch matrices, config
// memories, RAM_IO tiles, ~32k lines of dense combinational nets) evaluates
// roughly 500x slower than the rest of the eMIPS core in Verilator, which
// turns the end-to-end CPU regression into a multi-hour run.  The fabric's
// gate-level behaviour is already covered by rtl/asic/tb/efpga_bridge_tb.v
// (real fabric RTL, same bitstream, same RAM_IO packing), so the end-to-end
// core regression only needs the fabric *contract*:
//
//   1. SelfWrite config stream: the EXT_CONFIG loader emits
//      SYNC (0xFAB0FAB1, auto-sync), then the raw bitstream words starting at
//      byte offset 20 (interleaved frame-address + row data words in file
//      order), then DESYNC (0x00100000) on COMMIT.  This model checks every
//      payload word against the golden image (cfu_golden.hex, the .bin file
//      re-expressed as big-endian 32-bit words) and reports mismatches with
//      $display; only a fully-matched stream raises `configured`.
//
//   2. CFU function: mirrors user_design/efpga_cfu_alu.v exactly (registered
//      result, one-cycle resp_done pulse) on the RAM_IO bus packing used by
//      MIPSPL_ASIC / ext0_efpga_bridge:
//        RAM2FAB_D_I: [0] req_valid, [2:1] op, [3] rst_n,
//                     [35:4] rs1, [67:36] rs2, [95:68] zero
//        FAB2RAM_D_O: [32] resp_done, [31:0] result
//      Requests are only honoured when `configured` is set, matching the real
//      fabric where an unprogrammed CFU never responds.
//
// This file is simulation-only and is never used in synthesis or PnR.
// ============================================================================

module eFPGA_top_bridge
    #(
        parameter include_eFPGA=1,
        parameter NumberOfRows=6,
        parameter NumberOfCols=8,
        parameter FrameBitsPerRow=32,
        parameter MaxFramesPerCol=20,
        parameter desync_flag=20,
        parameter FrameSelectWidth=5,
        parameter RowSelectWidth=5,
        // behavioral-model-only parameters (ignored by the real fabric)
        parameter GOLDEN_HEX  = "sim/build/cfu_golden.hex",
`ifdef CFU_GOLDEN_WORDS
        parameter GOLDEN_WORDS = `CFU_GOLDEN_WORDS
`else
        parameter GOLDEN_WORDS = 1126
`endif
    )
    (
        //External IO port
        output  [23:0] A_config_C,
        output  [23:0] B_config_C,
        output  [23:0] Config_accessC,
        output  [11:0] I_top,
        input  [11:0] O_top,
        output  [11:0] T_top,
        // Re-exposed RAM_IO channels (raw eFPGA RAM2FAB/FAB2RAM buses)
        input  [95:0] RAM2FAB_D_I,
        output [95:0] FAB2RAM_D_O,
        output [47:0] FAB2RAM_A_O,
        output [23:0] FAB2RAM_C_O,
        //Config related ports
        input  CLK,
        input  resetn,
        input  SelfWriteStrobe,
        input  [31:0] SelfWriteData,
        input  Rx,
        output  ComActive,
        output  ReceiveLED,
        input  s_clk,
        input  s_data
    );

    // Tie off unused external outputs exactly like an idle fabric would.
    assign A_config_C    = 24'b0;
    assign B_config_C    = 24'b0;
    assign Config_accessC = 24'b0;
    assign I_top         = 12'b0;
    assign T_top         = 12'b0;
    assign FAB2RAM_A_O   = 48'b0;
    assign FAB2RAM_C_O   = 24'b0;
    assign ComActive     = 1'b0;
    assign ReceiveLED    = 1'b0;

    // ------------------------------------------------------------------
    // Config stream validation
    // ------------------------------------------------------------------
    localparam [31:0] SYNC_WORD   = 32'hFAB0_FAB1;
    localparam [31:0] DESYNC_WORD = 32'h0010_0000;

    reg [31:0] golden [0:GOLDEN_WORDS-1];
    initial begin
        $readmemh(GOLDEN_HEX, golden);
    end

    // cfg_state mirrors ConfigFSM in the real fabric:
    //   0 UNSYNCED         - scanning for the sync pattern
    //   1 SYNC_HEADER      - next word is a frame address; bit20 => desync
    //   2 WRITE_FRAME_DATA - consuming NumberOfRows data words verbatim
    // Golden-image comparison: the loader emits sync, then golden[5..]
    // (frame-address + row-data interleaved, file order).  golden[GOLDEN_WORDS-1]
    // is the bitstream's own terminal desync word, which the EXT_CONFIG COMMIT
    // write replaces/emits equivalently.
    reg [1:0]  cfg_state;
    reg [4:0]  row_index;
    reg [15:0] cfg_idx;       // next golden word index expected in stream
    reg [15:0] stream_errors;
    reg        configured;

    // payload words: skip sync word 0 and the 4 word header words 1..4,
    // i.e. the stream must match golden[5..] one-to-one until desync.
    localparam [15:0] PAYLOAD_BASE = 16'd5;

    task check_word;
        input [31:0] data;
        begin
            if (cfg_idx < GOLDEN_WORDS[15:0]) begin
                if (data !== golden[cfg_idx]) begin
                    stream_errors <= stream_errors + 1;
                    if (stream_errors < 16)
                        $display("[%0t] behav_fabric: ERROR stream word %0d got %h expect %h", $time, cfg_idx, data, golden[cfg_idx]);
                end
            end else begin
                stream_errors <= stream_errors + 1;
                if (stream_errors < 16)
                    $display("[%0t] behav_fabric: ERROR extra stream word %h beyond golden image", $time, data);
            end
            cfg_idx <= cfg_idx + 1;
        end
    endtask

    always @(posedge CLK) begin
        if (!resetn) begin
            cfg_state     <= 2'b00;
            row_index     <= 5'b0;
            cfg_idx       <= PAYLOAD_BASE;
            stream_errors <= 16'b0;
            configured    <= 1'b0;
        end else if (SelfWriteStrobe) begin
            case (cfg_state)
                2'b00: begin // UNSYNCED
                    if (SelfWriteData == SYNC_WORD) begin
                        cfg_state <= 2'b01;
                        cfg_idx   <= PAYLOAD_BASE;
                        $display("[%0t] behav_fabric: sync received, streaming bitstream", $time);
                    end else begin
                        stream_errors <= stream_errors + 1;
                        $display("[%0t] behav_fabric: ERROR stray config word %h before sync", $time, SelfWriteData);
                    end
                end
                2'b01: begin // SYNC_HEADER: frame address or desync
                    if (SelfWriteData[20]) begin
                        // Desync at a frame boundary: programming complete.
                        cfg_state <= 2'b00;
                        if ((stream_errors == 0) && (cfg_idx >= GOLDEN_WORDS[15:0] - 1)) begin
                            configured <= 1'b1;
                            $display("[%0t] behav_fabric: bitstream fully matched (%0d payload words), fabric CONFIGURED", $time, cfg_idx - PAYLOAD_BASE);
                        end else begin
                            configured <= 1'b0;
                            $display("[%0t] behav_fabric: desync with errors=%0d idx=%0d (expect terminal ~%0d), fabric NOT configured", $time, stream_errors, cfg_idx, GOLDEN_WORDS);
                        end
                    end else begin
                        check_word(SelfWriteData);
                        row_index <= NumberOfRows[4:0];
                        cfg_state <= 2'b10;
                    end
                end
                2'b10: begin // WRITE_FRAME_DATA: data words verbatim (never desync)
                    check_word(SelfWriteData);
                    row_index <= row_index - 1;
                    if (row_index == 1) begin
                        cfg_state <= 2'b01;
                    end
                end
                default: cfg_state <= 2'b00;
            endcase
        end
    end

    // ------------------------------------------------------------------
    // CFU function (mirrors user_design/efpga_cfu_alu.v exactly)
    // ------------------------------------------------------------------
    wire        req_valid = RAM2FAB_D_I[0];
    wire [1:0]  req_op    = RAM2FAB_D_I[2:1];
    wire        cfu_rst_n = RAM2FAB_D_I[3];
    wire [31:0] rs1       = RAM2FAB_D_I[35:4];
    wire [31:0] rs2       = RAM2FAB_D_I[67:36];

    reg [31:0] result;
    reg        resp_done;

    always @(posedge CLK) begin
        if (!cfu_rst_n || !configured) begin
            result    <= 32'b0;
            resp_done <= 1'b0;
        end else begin
            resp_done <= 1'b0;
            if (req_valid) begin
                case (req_op)
                    2'd0: result <= rs1 + rs2;
                    2'd1: result <= rs1 ^ rs2;
                    2'd2: result <= rs1 & rs2;
                    2'd3: result <= rs1 | rs2;
                endcase
                resp_done <= 1'b1;
            end
        end
    end

    assign FAB2RAM_D_O = {63'b0, resp_done, result};

endmodule
`resetall
