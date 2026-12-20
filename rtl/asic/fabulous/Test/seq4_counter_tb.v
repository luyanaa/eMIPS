`ifndef VERILATOR
`timescale 1ps / 1ps
`default_nettype none

module seq4_counter_tb ();
    wire [11:0] I_top;
    wire [11:0] T_top;
    reg  [11:0] O_top = 12'b0;
    wire [23:0] A_cfg, B_cfg, Config_accessC;

    reg         CLK               = 1'b0;
    reg         resetn            = 1'b1;
    reg         self_write_strobe = 1'b0;
    reg  [31:0] self_write_data   = 32'b0;
    reg         rx                = 1'b1;
    wire        com_active;
    wire        receive_led;
    reg         s_clk             = 1'b0;
    reg         s_data            = 1'b0;
    reg         config_done       = 1'b0;

    eFPGA_top top_i (
        .I_top          (I_top),
        .T_top          (T_top),
        .O_top          (O_top),
        .A_config_C     (A_cfg),
        .B_config_C     (B_cfg),
        .Config_accessC (Config_accessC),
        .CLK            (CLK),
        .resetn         (resetn),
        .SelfWriteStrobe(self_write_strobe),
        .SelfWriteData  (self_write_data),
        .Rx             (rx),
        .ComActive      (com_active),
        .ReceiveLED     (receive_led),
        .s_clk          (s_clk),
        .s_data         (s_data)
    );

    wire [3:0] I_top_gold, oeb_gold, T_top_gold;
    seq4_counter dut_i (
        .clk   (CLK),
        .io_out(I_top_gold),
        .io_oeb(oeb_gold),
        .io_in (O_top)
    );
    assign T_top_gold = ~oeb_gold;

    localparam integer MAX_BITBYTES = 16384;
    reg [7:0] bitstream [MAX_BITBYTES];

    always #500000 CLK = (CLK === 1'b0);

    integer i;
    reg have_errors = 1'b0;

    reg [2047:0] bitstream_hex_arg;
    reg [2047:0] output_waveform_arg;

    // Gate-level only: the hardened fabric powers up X-pessimistic. The
    // generated force_block.vh deposits 0 onto every still-X fabric net and
    // clears sky130 flip-flop outputs once config_done is high.
`ifdef GL_SIM
    `include "force_block.vh"
`endif

    initial begin
        if ($value$plusargs("output_waveform=%s", output_waveform_arg)) begin
            $dumpfile(output_waveform_arg);
            $dumpvars(0, seq4_counter_tb);
            $display("Output waveform set to %s", output_waveform_arg);
        end

        if ($value$plusargs("bitstream_hex=%s", bitstream_hex_arg)) begin
            $readmemh(bitstream_hex_arg, bitstream);
            $display("Read bitstream hex from %s", bitstream_hex_arg);
        end else begin
            $display("Error: No bitstream provided as $plusargs bitstream_hex.");
            $fatal;
        end

        #100;
        resetn = 1'b0;
        #10000;
        resetn = 1'b1;
        #10000;
        O_top = 12'b0;
        repeat (20) @(posedge CLK);
        #2500;
        for (i = 0; i < MAX_BITBYTES; i = i + 4) begin
            self_write_data <= {bitstream[i], bitstream[i+1], bitstream[i+2], bitstream[i+3]};
            repeat (2) @(posedge CLK);
            self_write_strobe <= 1'b1;
            @(posedge CLK);
            self_write_strobe <= 1'b0;
            repeat (2) @(posedge CLK);
        end
        config_done = 1'b1;
        repeat (100) @(posedge CLK);
        O_top[3:0] = 4'b0011;
        repeat (5) @(posedge CLK);
        O_top[3:0] = 4'b0010;
        for (i = 0; i < 100; i = i + 1) begin
            @(negedge CLK);
            $display("fabric(I_top) = 0x%X gold = 0x%X, fabric(T_top) = 0x%X gold = 0x%X",
                     I_top[3:0], I_top_gold, T_top[3:0], T_top_gold);
            if (I_top[3:0] !== I_top_gold) have_errors = 1'b1;
            if (T_top[3:0] !== T_top_gold) have_errors = 1'b1;
        end

        if (have_errors) begin
            $display("FAIL: fabric output mismatched golden model");
            $fatal;
        end else begin
            $display("PASS: fabric matched golden model for 100 cycles");
            $finish;
        end
    end
endmodule
`endif
`resetall
