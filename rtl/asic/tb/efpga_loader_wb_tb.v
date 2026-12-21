`timescale 1ps / 1ps
`default_nettype none

// Wishbone B4 classic wrapper test: loads the real 8x8 seq4_counter bitstream
// through efpga_config_wb (EFPGA EXT_CONFIG core) and checks the fabric
// against the golden counter, including status/error handling and 160 frames.
module efpga_loader_wb_tb;
    localparam [31:0] CFG_BASE   = 32'hFFEE1000;
    localparam integer MAX_BYTES = 16384;
    localparam integer EFPGA_ROWS = 6;

    localparam [31:0] REG_CTRL       = CFG_BASE + 32'h00;
    localparam [31:0] REG_STATUS     = CFG_BASE + 32'h04;
    localparam [31:0] REG_FRAME_ADDR = CFG_BASE + 32'h08;
    localparam [31:0] REG_DATA       = CFG_BASE + 32'h0c;
    localparam [31:0] REG_COMMIT     = CFG_BASE + 32'h10;

    reg         CLK = 1'b0;
    reg         RST_I = 1'b1;
    reg         CYC_I = 1'b0;
    reg         STB_I = 1'b0;
    reg         WE_I = 1'b0;
    reg  [3:0]  SEL_I = 4'b0;
    reg  [31:0] ADR_I = 32'b0;
    reg  [31:0] DAT_I = 32'b0;
    wire [31:0] DAT_O;
    wire        ACK_O;
    wire        ERR_O;

    wire        fabric_resetn;
    wire [31:0] SelfWriteData;
    wire        SelfWriteStrobe;

    wire [23:0] A_config_C;
    wire [23:0] B_config_C;
    wire [23:0] Config_accessC;
    wire [11:0] I_top;
    wire [11:0] T_top;
    reg  [11:0] O_top = 12'b0;
    wire        ComActive;
    wire        ReceiveLED;

    wire [3:0]  I_top_gold;
    wire [3:0]  oeb_gold;
    wire [3:0]  T_top_gold;
    assign T_top_gold = ~oeb_gold;

    integer errors = 0;
    integer guard;
    integer i;
    integer j;
    integer nwords;
    integer nframes;
    integer word_idx;
    integer frame_idx;
    integer row_idx;
    reg [31:0] status_tmp;
    reg [31:0] ctrl_tmp;
    reg [7:0]  bitstream [0:MAX_BYTES-1];
    reg [2047:0] bitstream_hex_arg;
    reg [2047:0] output_waveform_arg;

    always #50000 CLK = ~CLK;

    efpga_config_wb #(
        .NumberOfRows(EFPGA_ROWS)
    ) loader (
        .CLK(CLK),
        .RST_I(RST_I),
        .CYC_I(CYC_I),
        .STB_I(STB_I),
        .WE_I(WE_I),
        .SEL_I(SEL_I),
        .ADR_I(ADR_I),
        .DAT_I(DAT_I),
        .DAT_O(DAT_O),
        .ACK_O(ACK_O),
        .ERR_O(ERR_O),
        .fabric_resetn(fabric_resetn),
        .SelfWriteData(SelfWriteData),
        .SelfWriteStrobe(SelfWriteStrobe)
    );

    eFPGA_top top_i (
        .A_config_C(A_config_C),
        .B_config_C(B_config_C),
        .Config_accessC(Config_accessC),
        .I_top(I_top),
        .O_top(O_top),
        .T_top(T_top),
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

    seq4_counter dut_i (
        .clk(CLK),
        .io_in(O_top[3:0]),
        .io_out(I_top_gold),
        .io_oeb(oeb_gold)
    );

    function [31:0] bs_word;
        input integer widx;
        begin
            bs_word = {bitstream[4*widx], bitstream[4*widx + 1],
                       bitstream[4*widx + 2], bitstream[4*widx + 3]};
        end
    endfunction

    task wb_write;
        input [31:0] addr;
        input [31:0] value;
        input [3:0]  sel;
        begin
            @(negedge CLK);
            CYC_I = 1'b1;
            STB_I = 1'b1;
            WE_I  = 1'b1;
            SEL_I = sel;
            ADR_I = addr;
            DAT_I = value;
            guard = 0;
            while (ACK_O !== 1'b1 && ERR_O !== 1'b1 && guard < 500) begin
                @(posedge CLK);
                #10;
                guard = guard + 1;
            end
            if (ERR_O === 1'b1) begin
                $display("ERROR: WB ERR_O for write %h", addr);
                errors = errors + 1;
            end else if (ACK_O !== 1'b1) begin
                $display("ERROR: WB ACK_O timeout for write %h", addr);
                errors = errors + 1;
            end
            @(negedge CLK);
            CYC_I = 1'b0;
            STB_I = 1'b0;
            WE_I  = 1'b0;
            SEL_I = 4'b0;
            ADR_I = 32'b0;
            DAT_I = 32'b0;
            @(posedge CLK);
            #10;
        end
    endtask

    task wb_read;
        input  [31:0] addr;
        output [31:0] value;
        begin
            @(negedge CLK);
            CYC_I = 1'b1;
            STB_I = 1'b1;
            WE_I  = 1'b0;
            SEL_I = 4'hF;
            ADR_I = addr;
            DAT_I = 32'b0;
            guard = 0;
            while (ACK_O !== 1'b1 && ERR_O !== 1'b1 && guard < 500) begin
                @(posedge CLK);
                #10;
                guard = guard + 1;
            end
            if (ERR_O === 1'b1) begin
                $display("ERROR: WB ERR_O for read %h", addr);
                errors = errors + 1;
            end else if (ACK_O !== 1'b1) begin
                $display("ERROR: WB ACK_O timeout for read %h", addr);
                errors = errors + 1;
            end else begin
                value = DAT_O;
            end
            @(negedge CLK);
            CYC_I = 1'b0;
            STB_I = 1'b0;
            WE_I  = 1'b0;
            SEL_I = 4'b0;
            ADR_I = 32'b0;
            @(posedge CLK);
            #10;
        end
    endtask

    initial begin
        if ($value$plusargs("output_waveform=%s", output_waveform_arg)) begin
            $dumpfile(output_waveform_arg);
            $dumpvars(0, efpga_loader_wb_tb);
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

        RST_I = 1'b1;
        repeat (4) @(posedge CLK);
        @(negedge CLK);
        RST_I = 1'b0;
        repeat (2) @(posedge CLK);

        wb_read(REG_CTRL, ctrl_tmp);
        if (ctrl_tmp !== 32'h0) begin
            $display("ERROR: WB CTRL reset value %h", ctrl_tmp);
            errors = errors + 1;
        end
        wb_read(REG_STATUS, status_tmp);
        if (status_tmp !== 32'h0) begin
            $display("ERROR: WB STATUS reset value %h", status_tmp);
            errors = errors + 1;
        end

        wb_write(REG_CTRL, 32'h0000_000D, 4'hF);
        wb_read(REG_CTRL, ctrl_tmp);
        if (ctrl_tmp !== 32'h0000_000D) begin
            $display("ERROR: WB CTRL readback %h", ctrl_tmp);
            errors = errors + 1;
        end
        if (fabric_resetn !== 1'b1) begin
            $display("ERROR: WB fabric_resetn not released");
            errors = errors + 1;
        end

        // Partial SEL write sets error bit without changing state.
        wb_write(REG_CTRL, 32'h0000_0000, 4'b0001);
        wb_read(REG_STATUS, status_tmp);
        if (status_tmp[4] !== 1'b1) begin
            $display("ERROR: partial SEL did not set status.error = %h", status_tmp);
            errors = errors + 1;
        end
        wb_write(REG_CTRL, 32'h0000_000F, 4'hF);

        nframes = (nwords - 6) / (EFPGA_ROWS + 1);
        word_idx = 5;
        for (frame_idx = 0; frame_idx < nframes; frame_idx = frame_idx + 1) begin
            wb_write(REG_FRAME_ADDR, bs_word(word_idx), 4'hF);
            word_idx = word_idx + 1;
            for (row_idx = 0; row_idx < EFPGA_ROWS; row_idx = row_idx + 1) begin
                wb_write(REG_DATA, bs_word(word_idx), 4'hF);
                word_idx = word_idx + 1;
            end
        end
        wb_write(REG_COMMIT, 32'h0, 4'hF);
        wb_read(REG_STATUS, status_tmp);
        if (status_tmp[0] !== 1'b0 || status_tmp[2] !== 1'b1 ||
            status_tmp[3] !== 1'b1 || status_tmp[4] !== 1'b0 ||
            status_tmp[31:16] !== (1 + nframes*(EFPGA_ROWS + 1) + 1)) begin
            $display("ERROR: WB final STATUS = %h", status_tmp);
            errors = errors + 1;
        end else begin
            $display("Wishbone EXT_CONFIG loaded %0d frames (word_count=%0d)",
                     nframes, status_tmp[31:16]);
        end

        repeat (100) @(posedge CLK);
        O_top[3:0] = 4'b0011;
        repeat (5) @(posedge CLK);
        O_top[3:0] = 4'b0010;
        for (i = 0; i < 100; i = i + 1) begin
            @(negedge CLK);
            $display("fabric(I_top)=0x%X gold=0x%X fabric(T_top)=0x%X gold=0x%X",
                     I_top[3:0], I_top_gold, T_top[3:0], T_top_gold);
            if (I_top[3:0] !== I_top_gold) errors = errors + 1;
            if (T_top[3:0] !== T_top_gold) errors = errors + 1;
        end

        if (errors != 0) begin
            $display("FAIL: efpga_loader_wb_tb errors=%0d", errors);
            $fatal;
        end else begin
            $display("PASS: efpga_loader_wb_tb loaded %0d frames and matched golden for 100 cycles", nframes);
            $finish;
        end
    end
endmodule
`resetall
