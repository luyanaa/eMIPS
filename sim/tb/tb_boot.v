`timescale 1ns / 1ps

// Smoke test: release reset and let the bootloader run from the
// BRAM at 0xffff0000.  With the mmchain-built bram2.hex image it should
// reach the USART bootloader wait loop (PC around 0xffff010c) within 2 ms
// of sim time.
module tb_boot;
    reg clk = 1'b0;
    reg reset = 1'b0;
    wire TX, TX2;

    always #5 clk = ~clk; // 100 MHz

    MIPSPL_FPGA3 emips(
        .CLK(clk),
        .CLK_IN_PER(clk),
        .RESET(reset),
        .RX(1'b1),
        .RX2(1'b1),
        .TX(TX),
        .TX2(TX2),
        .BRDY(1'b1),
        .IRQ_SYSACE(1'b0),
        .SRAMCLK_FB(clk)
    );

    integer cyc = 0;
    always @(posedge clk)
        cyc <= cyc + 1;

    initial begin
        $display("sim start");
        #1000 reset = 1'b1;
        #2000000;
        $display("sim done cyc=%0d RESET_G=%b PC=%h INSTR=%h PCLK=%b TX=%b TX2=%b",
                 cyc, emips.mips.RESET_G, emips.mips.PC_IF,
                 emips.mips.INSTR_IF, emips.mips.PCLK, TX, TX2);
        if (emips.mips.RESET_G !== 1'b1) begin
            $display("FAIL: global reset was not released");
            $finish;
        end
        if (emips.mips.PC_IF < 32'hffff0000) begin
            $display("FAIL: CPU did not enter the bootloader region");
            $finish;
        end
        $display("PASS: bootloader entered the 0xffff0000 boot region");
        $finish;
    end
endmodule
