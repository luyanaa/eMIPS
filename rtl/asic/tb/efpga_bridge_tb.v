`timescale 1ps / 1ps
`default_nettype none

// End-to-end M3 demo on the 8x8 FABulous fabric:
//   EXT_CONFIG MMIO loader loads the efpga_cfu_alu bitstream, then the
//   extension0-style ext0_efpga_bridge executes custom opcode 0x1E operations
//   through RAM_IO pass-through channels and writes results via register
//   write port 1.
module efpga_bridge_tb;
    localparam [31:0] CFG_BASE   = 32'hFFEE1000;
    localparam integer MAX_BYTES = 16384;
    localparam integer EFPGA_ROWS = 6;
    localparam [5:0] OP_EFPGA    = 6'b011110;

    localparam [31:0] REG_CTRL       = CFG_BASE + 32'h00;
    localparam [31:0] REG_STATUS     = CFG_BASE + 32'h04;
    localparam [31:0] REG_FRAME_ADDR = CFG_BASE + 32'h08;
    localparam [31:0] REG_DATA       = CFG_BASE + 32'h0c;
    localparam [31:0] REG_COMMIT     = CFG_BASE + 32'h10;

    reg         CLK = 1'b0;
    reg         RESET_SYS = 1'b0; // active-low loader + bridge reset
    reg  [31:0] ADDR_IN = 32'b0;
    reg  [31:0] DATA_IN = 32'b0;
    reg  [1:0]  BYTES_IN = 2'b11;
    reg         OE = 1'b0;
    reg         WE = 1'b0;
    reg         SRT = 1'b0;
    wire [31:0] DATA_OUT;
    wire        DNE;
    wire        fabric_resetn;
    wire [31:0] SelfWriteData;
    wire        SelfWriteStrobe;

    // Extension0-side stimulus / monitor wires
    reg         EN = 1'b0;
    reg         GR = 1'b0;
    reg  [31:0] INSTR = 32'b0;
    reg  [31:0] PC = 32'b0;
    reg         LDEXT = 1'b0;
    reg         ENEXT = 1'b1;
    reg         EXTCLK_EN = 1'b1;
    reg         EXTNOP_MA = 1'b1;
    reg         EXTNOP_EX = 1'b1;
    reg         EXCEXT = 1'b0;
    reg         REGRDY = 1'b1;
    reg         REGFULL = 1'b0;
    reg         REGEMPTY = 1'b1;
    wire        RI;
    wire        ACK;
    wire        DNE_OUT;
    wire [4:0]  RDREG1;
    wire [4:0]  RDREG2;
    wire [4:0]  RDREG3;
    wire [4:0]  RDREG4;
    wire        REGWRITE1;
    wire        REGWRITE2;
    wire [31:0] WRDATA1;
    wire [31:0] WRDATA2;
    wire [31:0] EXTADD;
    wire        PCNEXT;
    wire        REWB;
    wire        REMA;

    wire [31:0] fab_rs1;
    wire [31:0] fab_rs2;
    wire [1:0]  fab_req_op;
    wire        fab_req_valid;
    wire        fab_rst_n;

    // Fabric bridge-side buses
    wire [95:0] fab_in_bus;
    wire [95:0] fab_out_d_bus;
    wire [47:0] fab_out_a_bus;
    wire [23:0] fab_out_c_bus;
    wire [11:0] I_top;
    wire [11:0] T_top;
    wire [23:0] A_config_C;
    wire [23:0] B_config_C;
    wire [23:0] Config_accessC;
    wire        ComActive;
    wire        ReceiveLED;

    // Register file emulation for the extension0 read/write ports
    reg [31:0] rf [0:31];
    reg [31:0] last_write_data = 32'b0;
    reg [4:0]  last_write_reg = 5'b0;
    integer    write_count = 0;
    integer    errors = 0;
    integer    i;
    integer    j;
    integer    nwords;
    integer    nframes;
    integer    word_idx;
    integer    frame_idx;
    integer    row_idx;
    integer    guard;
    integer    prev_writes;
    reg [31:0] word_tmp;
    reg [31:0] status_tmp;
    reg [31:0] got_data;
    reg [4:0]  got_reg;
    reg [7:0]  bitstream [0:MAX_BYTES-1];
    reg [2047:0] bitstream_hex_arg;
    reg [2047:0] output_waveform_arg;
    reg [2:0] pclk_div = 3'b0;
    wire      PCLK = pclk_div[1];

    wire [31:0] RDREG1DATA = rf[RDREG1];
    wire [31:0] RDREG2DATA = rf[RDREG2];
    wire [31:0] RDREG3DATA = 32'b0;
    wire [31:0] RDREG4DATA = 32'b0;

    always #50000 CLK = (CLK === 1'b0);
    always @(posedge CLK) pclk_div <= pclk_div + 3'd1;

    // Write monitor / register file model
    always @(posedge CLK) begin
        if (GR && REGWRITE1) begin
            rf[RDREG1]      <= WRDATA1;
            last_write_reg  <= RDREG1;
            last_write_data <= WRDATA1;
            write_count     <= write_count + 1;
        end
    end

    efpga_config_mmio #(
        .CADDR(CFG_BASE),
        .NumberOfRows(EFPGA_ROWS)
    ) loader (
        .CLK(CLK),
        .RESET(RESET_SYS),
        .ADDR_IN(ADDR_IN),
        .BYTES(BYTES_IN),
        .DATA_IN(DATA_IN),
        .OE(OE),
        .WE(WE),
        .SRT(SRT),
        .DATA_OUT(DATA_OUT),
        .DNE(DNE),
        .fabric_resetn(fabric_resetn),
        .SelfWriteData(SelfWriteData),
        .SelfWriteStrobe(SelfWriteStrobe)
    );

    ext0_efpga_bridge bridge (
        .BAT_EN_IN(1'b0),
        .BYTES(2'b0),
        .CLK(CLK),
        .EN(EN),
        .ENEXT(ENEXT),
        .EXCEXT(EXCEXT),
        .EXTCLK_EN(EXTCLK_EN),
        .EXTNOP_EX(EXTNOP_EX),
        .EXTNOP_MA(EXTNOP_MA),
        .GR(GR),
        .INSTR(INSTR),
        .LDEXT(LDEXT),
        .MADDR_IN(32'b0),
        .MDATA_IN(32'b0),
        .MDATA_VLD_IN(1'b0),
        .OE_IN(1'b0),
        .PC(PC),
        .PCLK(PCLK),
        .RDREG1DATA(RDREG1DATA),
        .RDREG2DATA(RDREG2DATA),
        .RDREG3DATA(RDREG3DATA),
        .RDREG4DATA(RDREG4DATA),
        .REGEMPTY(REGEMPTY),
        .REGFULL(REGFULL),
        .REGRDY(REGRDY),
        .REGWRITE1_RG(1'b0),
        .REGWRITE2_RG(1'b0),
        .RESET(RESET_SYS),
        .SRT(1'b0),
        .WE_IN(1'b0),
        .WRDATA1_RG(32'b0),
        .WRDATA2_RG(32'b0),
        .WRREG1_RG(5'b0),
        .WRREG2_RG(5'b0),
        .RX(1'b1),
        .ACK(ACK),
        .DNE_OUT(DNE_OUT),
        .EXTADD(EXTADD),
        .PCNEXT(PCNEXT),
        .RDREG1(RDREG1),
        .RDREG2(RDREG2),
        .RDREG3(RDREG3),
        .RDREG4(RDREG4),
        .REGWRITE1(REGWRITE1),
        .REGWRITE2(REGWRITE2),
        .REMA(REMA),
        .REWB(REWB),
        .RI(RI),
        .WRDATA1(WRDATA1),
        .WRDATA2(WRDATA2),
        .fab_req_valid(fab_req_valid),
        .fab_req_op(fab_req_op),
        .fab_rs1(fab_rs1),
        .fab_rs2(fab_rs2),
        .fab_resp_done(fab_out_d_bus[32]),
        .fab_resp_data(fab_out_d_bus[31:0]),
        .fab_rst_n(fab_rst_n)
    );

    // RAM_IO bus packing: [0] req_valid, [2:1] op, [3] rst_n,
    // [35:4] rs1, [67:36] rs2, [95:68] zero.
    assign fab_in_bus = {28'b0, fab_rs2, fab_rs1, fab_rst_n,
                         fab_req_op, fab_req_valid};

    eFPGA_top_bridge top_i (
        .A_config_C(A_config_C),
        .B_config_C(B_config_C),
        .Config_accessC(Config_accessC),
        .I_top(I_top),
        .O_top(12'b0),
        .T_top(T_top),
        .RAM2FAB_D_I(fab_in_bus),
        .FAB2RAM_D_O(fab_out_d_bus),
        .FAB2RAM_A_O(fab_out_a_bus),
        .FAB2RAM_C_O(fab_out_c_bus),
        .CLK(CLK),
        .resetn(fabric_resetn),
        .SelfWriteStrobe(SelfWriteStrobe),
        .SelfWriteData(SelfWriteData),
        .Rx(1'b1),
        .ComActive(ComActive),
        .ReceiveLED(ReceiveLED),
        .s_clk(1'b0),
        .s_data(1'b0)
    );

    function [31:0] bs_word;
        input integer widx;
        begin
            bs_word = {bitstream[4*widx], bitstream[4*widx + 1],
                       bitstream[4*widx + 2], bitstream[4*widx + 3]};
        end
    endfunction

    task mmio_write;
        input [31:0] addr;
        input [31:0] value;
        begin
            @(negedge CLK);
            ADDR_IN = addr;
            DATA_IN = value;
            WE      = 1'b1;
            OE      = 1'b0;
            SRT     = 1'b1;
            @(posedge CLK);
            #10;
            if (DNE !== 1'b0) begin
                $display("ERROR: DNE did not assert for write %h @ %0t", addr, $time);
                errors = errors + 1;
            end
            wait (DNE === 1'b1);
            @(negedge CLK);
            SRT     = 1'b0;
            WE      = 1'b0;
            ADDR_IN = 32'b0;
            DATA_IN = 32'b0;
        end
    endtask

    task mmio_read;
        input  [31:0] addr;
        output [31:0] value;
        begin
            @(negedge CLK);
            ADDR_IN = addr;
            DATA_IN = 32'b0;
            WE      = 1'b0;
            OE      = 1'b1;
            SRT     = 1'b1;
            @(posedge CLK);
            #10;
            if (DNE !== 1'b0) begin
                $display("ERROR: DNE did not assert for read %h @ %0t", addr, $time);
                errors = errors + 1;
            end
            wait (DNE === 1'b1);
            #10;
            value = DATA_OUT;
            @(negedge CLK);
            SRT     = 1'b0;
            OE      = 1'b0;
            ADDR_IN = 32'b0;
        end
    endtask

    task extension_op;
        input [1:0]  op;
        input [4:0]  rs;
        input [4:0]  rt;
        input [4:0]  rd;
        input [31:0] expected;
        begin
            @(negedge CLK);
            EN    = 1'b0;
            GR    = 1'b0;
            EXCEXT = 1'b0;
            INSTR = {OP_EFPGA, rs, rt, rd, 5'b00000, 4'b0000, op};
            PC    = 32'h0000_1000;

            // Wait for decode to claim the opcode (RI active low).
            guard = 0;
            while (RI !== 1'b0 && guard < 100) begin
                @(posedge CLK);
                #10;
                guard = guard + 1;
            end
            if (RI !== 1'b0) begin
                $display("ERROR: op %0d RI never asserted low (@%0t)", op, $time);
                errors = errors + 1;
            end

            @(negedge CLK);
            EN = 1'b1;
            guard = 0;
            while (ACK !== 1'b1 && guard < 100) begin
                @(posedge CLK);
                #10;
                guard = guard + 1;
            end
            if (ACK !== 1'b1) begin
                $display("ERROR: op %0d ACK never asserted (@%0t)", op, $time);
                errors = errors + 1;
            end

            @(negedge CLK);
            GR = 1'b1;
            prev_writes = write_count;
            guard = 0;
            while (write_count == prev_writes && guard < 300) begin
                @(posedge CLK);
                #10;
                guard = guard + 1;
            end
            if (write_count == prev_writes) begin
                $display("ERROR: op %0d no register write (@%0t)", op, $time);
                errors = errors + 1;
            end else begin
                got_reg  = last_write_reg;
                got_data = last_write_data;
                if (got_reg !== rd) begin
                    $display("ERROR: op %0d wrote reg %0d expected %0d", op, got_reg, rd);
                    errors = errors + 1;
                end
                if (got_data !== expected) begin
                    $display("ERROR: op %0d result 0x%08X expected 0x%08X",
                             op, got_data, expected);
                    errors = errors + 1;
                end else begin
                    $display("CFU op=%0d rs1=0x%08X rs2=0x%08X -> 0x%08X (rd r%0d) OK",
                             op, rf[rs], rf[rt], got_data, rd);
                end
            end

            guard = 0;
            while (DNE_OUT !== 1'b1 && guard < 100) begin
                @(posedge CLK);
                #10;
                guard = guard + 1;
            end
            if (DNE_OUT !== 1'b1) begin
                $display("ERROR: op %0d DNE_OUT never asserted", op);
                errors = errors + 1;
            end

            guard = 0;
            while (ACK !== 1'b0 && guard < 100) begin
                @(posedge CLK);
                #10;
                guard = guard + 1;
            end
            if (ACK !== 1'b0) begin
                $display("ERROR: op %0d ACK never lowered", op);
                errors = errors + 1;
            end

            @(negedge CLK);
            EN    = 1'b0;
            GR    = 1'b0;
            INSTR = 32'b0;
            PC    = 32'b0;
            repeat (8) @(posedge CLK);
        end
    endtask

    initial begin
        for (j = 0; j < 32; j = j + 1) rf[j] = 32'b0;
        rf[1] = 32'h1234_5678;
        rf[2] = 32'h9ABC_DEF0;
        if ($value$plusargs("output_waveform=%s", output_waveform_arg)) begin
            $dumpfile(output_waveform_arg);
            $dumpvars(0, efpga_bridge_tb);
        end
        if ($value$plusargs("bitstream_hex=%s", bitstream_hex_arg)) begin
            $readmemh(bitstream_hex_arg, bitstream);
        end else begin
            $display("ERROR: no +bitstream_hex provided");
            $fatal;
        end
        if (!$value$plusargs("bitstream_words=%d", nwords)) begin
            $display("ERROR: no +bitstream_words provided");
            $fatal;
        end

        RESET_SYS = 1'b0;
        repeat (4) @(posedge CLK);
        @(negedge CLK);
        RESET_SYS = 1'b1;
        repeat (2) @(posedge CLK);

        // Load the CFU-ALU bitstream via EXT_CONFIG auto frame mode.
        mmio_write(REG_CTRL, 32'h0000_000D);
        nframes = (nwords - 6) / (EFPGA_ROWS + 1);
        word_idx = 5;
        for (frame_idx = 0; frame_idx < nframes; frame_idx = frame_idx + 1) begin
            mmio_write(REG_FRAME_ADDR, bs_word(word_idx));
            word_idx = word_idx + 1;
            for (row_idx = 0; row_idx < EFPGA_ROWS; row_idx = row_idx + 1) begin
                mmio_write(REG_DATA, bs_word(word_idx));
                word_idx = word_idx + 1;
            end
        end
        mmio_write(REG_COMMIT, 32'h0);
        mmio_read(REG_STATUS, status_tmp);
        if (status_tmp[0] !== 1'b0 || status_tmp[2] !== 1'b1 ||
            status_tmp[3] !== 1'b1 || status_tmp[4] !== 1'b0 ||
            status_tmp[31:16] !== (1 + nframes*(EFPGA_ROWS + 1) + 1)) begin
            $display("ERROR: loader final STATUS = %h", status_tmp);
            errors = errors + 1;
        end else begin
            $display("EXT_CONFIG loaded %0d frames (word_count=%0d)",
                     nframes, status_tmp[31:16]);
        end

        repeat (100) @(posedge CLK);
        // Release the CFU design reset via LDEXT (fab_rst_n = RESET & LDEXT).
        @(negedge CLK);
        LDEXT = 1'b1;
        repeat (10) @(posedge CLK);

        // Four operations; each result is written to rd through port 1.
        extension_op(2'd0, 5'd1, 5'd2, 5'd3, rf[1] + rf[2]); // add
        extension_op(2'd1, 5'd3, 5'd1, 5'd4, (rf[1] + rf[2]) ^ rf[1]); // xor chain
        extension_op(2'd2, 5'd3, 5'd2, 5'd5, (rf[1] + rf[2]) & rf[2]); // and
        extension_op(2'd3, 5'd1, 5'd2, 5'd6, rf[1] | rf[2]); // or

        if (errors != 0) begin
            $display("FAIL: efpga_bridge_tb errors=%0d", errors);
            $fatal;
        end else begin
            $display("PASS: efpga_bridge_tb loader + extension bridge + 8x8 CFU fabric verified");
            $finish;
        end
    end
endmodule
`resetall
