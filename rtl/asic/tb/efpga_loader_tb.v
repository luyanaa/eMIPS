`timescale 1ps / 1ps
`default_nettype none

// End-to-end 8x8 FABulous RTL simulation through the eMIPS EXT_CONFIG loader.
// Loads user_design/seq4_counter bitstream frames via efpga_config_mmio using
// the auto-sync CFG_FRAME_ADDR/CFG_DATA/CFG_COMMIT sequence, then checks the
// fabric counter against the golden seq4_counter model.
module efpga_loader_tb;
    localparam [31:0] CFG_BASE   = 32'hFFEE1000;
    localparam integer MAX_BYTES = 16384;
    localparam integer EFPGA_ROWS = 6;

    reg         CLK = 1'b0;
    reg         RESET_BUS = 1'b0; // active-low loader bus reset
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

    // Fabric external IO (12 W_IO bits; the user wrapper uses the lower 4).
    wire [23:0] A_config_C;
    wire [23:0] B_config_C;
    wire [23:0] Config_accessC;
    wire [11:0] I_top;
    wire [11:0] T_top;
    reg  [11:0] O_top = 12'b0;
    wire        ComActive;
    wire        ReceiveLED;

    // Golden user design
    wire [3:0] I_top_gold;
    wire [3:0] oeb_gold;
    wire [3:0] T_top_gold;
    assign T_top_gold = ~oeb_gold;

    integer errors = 0;
    integer i;
    integer nwords;
    integer nframes;
    integer frame_idx;
    integer row_idx;
    integer word_idx;
    reg [31:0] word_tmp;
    reg [31:0] status_tmp;
    reg [31:0] ctrl_tmp;
    reg [7:0] bitstream [0:MAX_BYTES-1];
    reg [2047:0] bitstream_hex_arg;
    reg [2047:0] output_waveform_arg;

    localparam [31:0] REG_CTRL       = CFG_BASE + 32'h00;
    localparam [31:0] REG_STATUS     = CFG_BASE + 32'h04;
    localparam [31:0] REG_FRAME_ADDR = CFG_BASE + 32'h08;
    localparam [31:0] REG_DATA       = CFG_BASE + 32'h0c;
    localparam [31:0] REG_COMMIT     = CFG_BASE + 32'h10;

    always #500000 CLK = (CLK === 1'b0);

    efpga_config_mmio #(
        .CADDR(CFG_BASE),
        .NumberOfRows(EFPGA_ROWS)
    ) loader (
        .CLK(CLK),
        .RESET(RESET_BUS),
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

    initial begin
        if ($value$plusargs("output_waveform=%s", output_waveform_arg)) begin
            $dumpfile(output_waveform_arg);
            $dumpvars(0, efpga_loader_tb);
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

        // Loader bus reset.
        RESET_BUS = 1'b0;
        repeat (4) @(posedge CLK);
        @(negedge CLK);
        RESET_BUS = 1'b1;
        repeat (2) @(posedge CLK);

        // Reset state: fabric held in reset, loader idle.
        mmio_read(REG_CTRL, ctrl_tmp);
        if (ctrl_tmp !== 32'h0) begin
            $display("ERROR: CTRL reset value %h", ctrl_tmp);
            errors = errors + 1;
        end
        mmio_read(REG_STATUS, status_tmp);
        if (status_tmp !== 32'h0) begin
            $display("ERROR: STATUS reset value %h", status_tmp);
            errors = errors + 1;
        end

        // Enable loader, release fabric reset, enable auto sync header.
        mmio_write(REG_CTRL, 32'h0000_000D);
        mmio_read(REG_CTRL, ctrl_tmp);
        if (ctrl_tmp !== 32'h0000_000D) begin
            $display("ERROR: CTRL readback %h", ctrl_tmp);
            errors = errors + 1;
        end
        if (fabric_resetn !== 1'b1) begin
            $display("ERROR: fabric_resetn not released");
            errors = errors + 1;
        end

        // FABulous .bin layout: 4 metadata words, sync word, N frames of
        // {frame_addr + EFPGA_ROWS row words}, then one desync word (bit20=1).
        nframes = (nwords - 6) / (EFPGA_ROWS + 1);
        if (nframes <= 0) begin
            $display("ERROR: bad bitstream words %0d", nwords);
            $fatal;
        end
        $display("Loading %0d words (%0d frames of %0d rows)",
                 nwords, nframes, EFPGA_ROWS);

        word_idx = 5;
        for (frame_idx = 0; frame_idx < nframes; frame_idx = frame_idx + 1) begin
            mmio_write(REG_FRAME_ADDR, bs_word(word_idx));
            word_idx = word_idx + 1;
            if (frame_idx == 0) begin
                mmio_read(REG_STATUS, status_tmp);
                if (status_tmp[0] !== 1'b1 || status_tmp[1] !== 1'b1 ||
                    status_tmp[2] !== 1'b0 || status_tmp[15:8] !== 8'd0) begin
                    $display("ERROR: STATUS after first frame addr = %h", status_tmp);
                    errors = errors + 1;
                end
            end
            for (row_idx = 0; row_idx < EFPGA_ROWS; row_idx = row_idx + 1) begin
                mmio_write(REG_DATA, bs_word(word_idx));
                word_idx = word_idx + 1;
                if (frame_idx == 0 && row_idx == 1) begin
                    mmio_read(REG_STATUS, status_tmp);
                    if (status_tmp[15:8] !== 8'd2 || status_tmp[2] !== 1'b0 ||
                        status_tmp[0] !== 1'b1) begin
                        $display("ERROR: STATUS mid-frame = %h", status_tmp);
                        errors = errors + 1;
                    end
                end
            end
            if (frame_idx == 0) begin
                mmio_read(REG_STATUS, status_tmp);
                if (status_tmp[2] !== 1'b1 || status_tmp[15:8] !== EFPGA_ROWS) begin
                    $display("ERROR: STATUS after first frame = %h", status_tmp);
                    errors = errors + 1;
                end
            end
        end
        // Terminate the stream with the FABulous desync word.
        mmio_write(REG_COMMIT, 32'h0);
        mmio_read(REG_STATUS, status_tmp);
        if (status_tmp[0] !== 1'b0 || status_tmp[1] !== 1'b0 ||
            status_tmp[2] !== 1'b1 || status_tmp[3] !== 1'b1 ||
            status_tmp[4] !== 1'b0 || status_tmp[15:8] !== 8'd0 ||
            status_tmp[31:16] !== (1 + nframes*(EFPGA_ROWS + 1) + 1)) begin
            $display("ERROR: final STATUS = %h", status_tmp);
            errors = errors + 1;
        end

        // Let the fabric settle and verify the counter against the golden model.
        repeat (100) @(posedge CLK);
        O_top[3:0] = 4'b0011; // rst=1, en=1 -> clear counter
        repeat (5) @(posedge CLK);
        O_top[3:0] = 4'b0010; // rst=0, en=1 -> count

        for (i = 0; i < 100; i = i + 1) begin
            @(negedge CLK);
            $display("fabric(I_top)=0x%X gold=0x%X fabric(T_top)=0x%X gold=0x%X",
                     I_top[3:0], I_top_gold, T_top[3:0], T_top_gold);
            if (I_top[3:0] !== I_top_gold) errors = errors + 1;
            if (T_top[3:0] !== T_top_gold) errors = errors + 1;
        end

        if (errors != 0) begin
            $display("FAIL: efpga_loader_tb errors=%0d", errors);
            $fatal;
        end else begin
            $display("PASS: efpga_loader_tb loaded %0d frames and matched golden for 100 cycles", nframes);
            $finish;
        end
    end
endmodule
`resetall
