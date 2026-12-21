`timescale 1ps / 1ps
`default_nettype none

// AXI4-Lite wrapper test: loads the real 8x8 seq4_counter bitstream through
// efpga_config_axil (EFPGA EXT_CONFIG core) and checks the fabric against the
// golden counter.  Exercises AW-before-W ordering, independent response
// channels, status reads, and the 160-frame auto-sync stream.
module efpga_loader_axil_tb;
    localparam [31:0] CFG_BASE   = 32'hFFEE1000;
    localparam integer MAX_BYTES = 16384;
    localparam integer EFPGA_ROWS = 6;

    localparam [31:0] REG_CTRL       = CFG_BASE + 32'h00;
    localparam [31:0] REG_STATUS     = CFG_BASE + 32'h04;
    localparam [31:0] REG_FRAME_ADDR = CFG_BASE + 32'h08;
    localparam [31:0] REG_DATA       = CFG_BASE + 32'h0c;
    localparam [31:0] REG_COMMIT     = CFG_BASE + 32'h10;

    reg         ACLK = 1'b0;
    reg         ARESETn = 1'b0;

    reg  [31:0] AWADDR = 32'b0;
    reg  [2:0]  AWPROT = 3'b0;
    reg         AWVALID = 1'b0;
    wire        AWREADY;
    reg  [31:0] WDATA = 32'b0;
    reg  [3:0]  WSTRB = 4'hF;
    reg         WVALID = 1'b0;
    wire        WREADY;
    wire [1:0]  BRESP;
    wire        BVALID;
    reg         BREADY = 1'b0;
    reg  [31:0] ARADDR = 32'b0;
    reg  [2:0]  ARPROT = 3'b0;
    reg         ARVALID = 1'b0;
    wire        ARREADY;
    wire [31:0] RDATA;
    wire [1:0]  RRESP;
    wire        RVALID;
    reg         RREADY = 1'b0;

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

    always #50000 ACLK = ~ACLK;

    efpga_config_axil #(
        .NumberOfRows(EFPGA_ROWS)
    ) loader (
        .ACLK(ACLK),
        .ARESETN(ARESETn),
        .AWADDR(AWADDR),
        .AWPROT(AWPROT),
        .AWVALID(AWVALID),
        .AWREADY(AWREADY),
        .WDATA(WDATA),
        .WSTRB(WSTRB),
        .WVALID(WVALID),
        .WREADY(WREADY),
        .BRESP(BRESP),
        .BVALID(BVALID),
        .BREADY(BREADY),
        .ARADDR(ARADDR),
        .ARPROT(ARPROT),
        .ARVALID(ARVALID),
        .ARREADY(ARREADY),
        .RDATA(RDATA),
        .RRESP(RRESP),
        .RVALID(RVALID),
        .RREADY(RREADY),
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
        .CLK(ACLK),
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
        .clk(ACLK),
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

    task axil_write;
        input [31:0] addr;
        input [31:0] value;
        input [3:0]  strb;
        begin
            // AW channel first, W channel after (independent channels).
            @(negedge ACLK);
            AWADDR  = addr;
            AWPROT  = 3'b000;
            AWVALID = 1'b1;
            #10;
            guard = 0;
            while (AWREADY !== 1'b1 && guard < 300) begin
                @(posedge ACLK);
                #10;
                guard = guard + 1;
            end
            if (AWREADY !== 1'b1) begin
                $display("ERROR: AXI AWREADY timeout for %h", addr);
                errors = errors + 1;
            end
            @(posedge ACLK);
            #10;
            @(negedge ACLK);
            AWVALID = 1'b0;

            WDATA  = value;
            WSTRB  = strb;
            WVALID = 1'b1;
            #10;
            guard = 0;
            while (WREADY !== 1'b1 && guard < 300) begin
                @(posedge ACLK);
                #10;
                guard = guard + 1;
            end
            if (WREADY !== 1'b1) begin
                $display("ERROR: AXI WREADY timeout for %h", addr);
                errors = errors + 1;
            end
            @(posedge ACLK);
            #10;
            @(negedge ACLK);
            WVALID = 1'b0;

            guard = 0;
            while (BVALID !== 1'b1 && guard < 500) begin
                @(posedge ACLK);
                #10;
                guard = guard + 1;
            end
            if (BVALID !== 1'b1) begin
                $display("ERROR: AXI BVALID timeout for %h", addr);
                errors = errors + 1;
            end else if (BRESP !== 2'b00) begin
                $display("ERROR: AXI BRESP=%b for %h", BRESP, addr);
                errors = errors + 1;
            end
            @(negedge ACLK);
            BREADY = 1'b1;
            @(posedge ACLK);
            #10;
            if (BVALID !== 1'b0) begin
                $display("ERROR: AXI BVALID did not clear");
                errors = errors + 1;
            end
            @(negedge ACLK);
            BREADY = 1'b0;
        end
    endtask

    task axil_read;
        input  [31:0] addr;
        output [31:0] value;
        begin
            @(negedge ACLK);
            ARADDR  = addr;
            ARPROT  = 3'b000;
            ARVALID = 1'b1;
            #10;
            guard = 0;
            while (ARREADY !== 1'b1 && guard < 300) begin
                @(posedge ACLK);
                #10;
                guard = guard + 1;
            end
            if (ARREADY !== 1'b1) begin
                $display("ERROR: AXI ARREADY timeout for %h", addr);
                errors = errors + 1;
            end
            @(posedge ACLK);
            #10;
            @(negedge ACLK);
            ARVALID = 1'b0;

            guard = 0;
            while (RVALID !== 1'b1 && guard < 500) begin
                @(posedge ACLK);
                #10;
                guard = guard + 1;
            end
            if (RVALID !== 1'b1) begin
                $display("ERROR: AXI RVALID timeout for %h", addr);
                errors = errors + 1;
            end else begin
                value = RDATA;
                if (RRESP !== 2'b00) begin
                    $display("ERROR: AXI RRESP=%b for %h", RRESP, addr);
                    errors = errors + 1;
                end
            end
            @(negedge ACLK);
            RREADY = 1'b1;
            @(posedge ACLK);
            #10;
            if (RVALID !== 1'b0) begin
                $display("ERROR: AXI RVALID did not clear");
                errors = errors + 1;
            end
            @(negedge ACLK);
            RREADY = 1'b0;
        end
    endtask

    initial begin
        if ($value$plusargs("output_waveform=%s", output_waveform_arg)) begin
            $dumpfile(output_waveform_arg);
            $dumpvars(0, efpga_loader_axil_tb);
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

        ARESETn = 1'b0;
        repeat (4) @(posedge ACLK);
        @(negedge ACLK);
        ARESETn = 1'b1;
        repeat (2) @(posedge ACLK);

        // Read reset state, then enable loader + release fabric reset + auto sync.
        axil_read(REG_CTRL, ctrl_tmp);
        if (ctrl_tmp !== 32'h0) begin
            $display("ERROR: AXI CTRL reset value %h", ctrl_tmp);
            errors = errors + 1;
        end
        axil_read(REG_STATUS, status_tmp);
        if (status_tmp !== 32'h0) begin
            $display("ERROR: AXI STATUS reset value %h", status_tmp);
            errors = errors + 1;
        end
        axil_write(REG_CTRL, 32'h0000_000D, 4'hF);
        axil_read(REG_CTRL, ctrl_tmp);
        if (ctrl_tmp !== 32'h0000_000D) begin
            $display("ERROR: AXI CTRL readback %h", ctrl_tmp);
            errors = errors + 1;
        end
        if (fabric_resetn !== 1'b1) begin
            $display("ERROR: AXI fabric_resetn not released");
            errors = errors + 1;
        end

        // Partial WSTRB write sets the core error bit and is otherwise a no-op.
        axil_write(REG_CTRL, 32'h0000_0000, 4'b0001);
        axil_read(REG_STATUS, status_tmp);
        if (status_tmp[4] !== 1'b1) begin
            $display("ERROR: partial WSTRB did not set status.error = %h", status_tmp);
            errors = errors + 1;
        end
        // Clear the error via abort (CTRL bit1) while keeping enable/run/auto_sync.
        axil_write(REG_CTRL, 32'h0000_000F, 4'hF);

        nframes = (nwords - 6) / (EFPGA_ROWS + 1);
        word_idx = 5;
        for (frame_idx = 0; frame_idx < nframes; frame_idx = frame_idx + 1) begin
            axil_write(REG_FRAME_ADDR, bs_word(word_idx), 4'hF);
            word_idx = word_idx + 1;
            for (row_idx = 0; row_idx < EFPGA_ROWS; row_idx = row_idx + 1) begin
                axil_write(REG_DATA, bs_word(word_idx), 4'hF);
                word_idx = word_idx + 1;
            end
        end
        axil_write(REG_COMMIT, 32'h0, 4'hF);
        axil_read(REG_STATUS, status_tmp);
        if (status_tmp[0] !== 1'b0 || status_tmp[2] !== 1'b1 ||
            status_tmp[3] !== 1'b1 || status_tmp[4] !== 1'b0 ||
            status_tmp[31:16] !== (1 + nframes*(EFPGA_ROWS + 1) + 1)) begin
            $display("ERROR: AXI final STATUS = %h", status_tmp);
            errors = errors + 1;
        end else begin
            $display("AXI4-Lite EXT_CONFIG loaded %0d frames (word_count=%0d)",
                     nframes, status_tmp[31:16]);
        end

        repeat (100) @(posedge ACLK);
        O_top[3:0] = 4'b0011;
        repeat (5) @(posedge ACLK);
        O_top[3:0] = 4'b0010;
        for (i = 0; i < 100; i = i + 1) begin
            @(negedge ACLK);
            $display("fabric(I_top)=0x%X gold=0x%X fabric(T_top)=0x%X gold=0x%X",
                     I_top[3:0], I_top_gold, T_top[3:0], T_top_gold);
            if (I_top[3:0] !== I_top_gold) errors = errors + 1;
            if (T_top[3:0] !== T_top_gold) errors = errors + 1;
        end

        if (errors != 0) begin
            $display("FAIL: efpga_loader_axil_tb errors=%0d", errors);
            $fatal;
        end else begin
            $display("PASS: efpga_loader_axil_tb loaded %0d frames and matched golden for 100 cycles", nframes);
            $finish;
        end
    end
endmodule
`resetall
