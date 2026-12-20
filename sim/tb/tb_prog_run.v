`timescale 1ns/1ps

// Phase A generic program runner:
//   * SRAM is preloaded from sim/build/prog_preload.hex (stored byte order).
//   * The bootloader still boots over UART, but only the first program word
//     is downloaded (identical to the preloaded image).  This initializes the
//     USART/PMT as usual without streaming the whole image over 37 kbaud.
//   * TX output is printed and scanned for "TEST PASSED SUCCESSFULLY".
module tb_prog_run;
    localparam integer BIT_NS = 26880;
    localparam integer PASS_LEN = 24;

`ifndef SIM_TIMEOUT_NS
    `define SIM_TIMEOUT_NS 1000000000
`endif

    reg clk = 1'b0;
    reg reset = 1'b0;
    reg rx = 1'b1;
    wire tx;
    wire tx2;

    always #5 clk = ~clk;

    reg [31:0] gpio_val = 32'b0;
    tri [31:0] gpio;
    assign gpio = gpio_val; // 0 for UART boot; bit2 set after bootloader enters UART path

    MIPSPL_FPGA3 emips(
        .CLK(clk),
        .CLK_IN_PER(clk),
        .RESET(reset),
        .RX(rx),
        .RX2(1'b1),
        .TX(tx),
        .TX2(tx2),
        .BRDY(1'b1),
        .IRQ_SYSACE(1'b0),
        .SRAMCLK_FB(clk),
        .GPIO(gpio)
    );

    reg [31:0] prog_mem [0:`PROG_WORDS-1];
    initial begin
        $readmemh("sim/build/prog.hex", prog_mem);
    end

    /* ---------- UART TX monitor ---------- */
    reg [7:0] tx_q [0:8191];
    integer tx_q_wr = 0;
    integer tx_q_rd = 0;

    reg [7:0] pass_pat [0:PASS_LEN-1];
    reg [7:0] fail_pat [0:10];
    integer pass_idx = 0;
    integer fail_idx = 0;
    reg [7:0] mon_byte;
    integer mon_i;
    reg mon_busy = 1'b0;

    initial begin
        pass_pat[0]=8'h54; pass_pat[1]=8'h45; pass_pat[2]=8'h53; pass_pat[3]=8'h54;
        pass_pat[4]=8'h20; pass_pat[5]=8'h50; pass_pat[6]=8'h41; pass_pat[7]=8'h53;
        pass_pat[8]=8'h53; pass_pat[9]=8'h45; pass_pat[10]=8'h44; pass_pat[11]=8'h20;
        pass_pat[12]=8'h53; pass_pat[13]=8'h55; pass_pat[14]=8'h43; pass_pat[15]=8'h43;
        pass_pat[16]=8'h45; pass_pat[17]=8'h53; pass_pat[18]=8'h53; pass_pat[19]=8'h46;
        pass_pat[20]=8'h55; pass_pat[21]=8'h4c; pass_pat[22]=8'h4c; pass_pat[23]=8'h59;

        fail_pat[0]=8'h54; fail_pat[1]=8'h45; fail_pat[2]=8'h53; fail_pat[3]=8'h54;
        fail_pat[4]=8'h20; fail_pat[5]=8'h46; fail_pat[6]=8'h41; fail_pat[7]=8'h49;
        fail_pat[8]=8'h4c; fail_pat[9]=8'h45; fail_pat[10]=8'h44;
    end

    always @(negedge tx) begin
        if (!mon_busy) begin
            mon_busy = 1'b1;
            #(BIT_NS/2);
            if (tx === 1'b0) begin
                mon_byte = 8'b0;
                for (mon_i = 0; mon_i < 8; mon_i = mon_i + 1) begin
                    #(BIT_NS);
                    mon_byte[mon_i] = tx;
                end
                tx_q[tx_q_wr] = mon_byte;
                tx_q_wr = tx_q_wr + 1;
                $write("%c", mon_byte);

                if (mon_byte == pass_pat[pass_idx]) begin
                    pass_idx = pass_idx + 1;
                    if (pass_idx == PASS_LEN) begin
                        $display("\nPASS: found TEST PASSED SUCCESSFULLY");
                        $finish;
                    end
                end else begin
                    pass_idx = (mon_byte == pass_pat[0]) ? 1 : 0;
                end

                if (mon_byte == fail_pat[fail_idx]) begin
                    fail_idx = fail_idx + 1;
                    if (fail_idx == 11) begin
                        $display("\nFAIL: program reported TEST FAILED");
                        $finish;
                    end
                end else begin
                    fail_idx = (mon_byte == fail_pat[0]) ? 1 : 0;
                end
            end
            mon_busy = 1'b0;
        end
    end

    /* ---------- UART TX host driver ---------- */
    task uart_send_byte(input [7:0] b);
        integer j;
        begin
            rx = 1'b0;
            #(BIT_NS);
            for (j = 0; j < 8; j = j + 1) begin
                rx = b[j];
                #(BIT_NS);
            end
            rx = 1'b1;
            #(BIT_NS);
        end
    endtask

    task wait_byte(input [7:0] exp);
        integer timeout;
        begin
            timeout = 0;
            while (tx_q_rd >= tx_q_wr) begin
                #1000;
                timeout = timeout + 1;
                if (timeout > 2000000) begin
                    $display("FAIL: timeout waiting for bootloader byte 0x%02x", exp);
                    $finish;
                end
            end
            if (tx_q[tx_q_rd] !== exp) begin
                $display("FAIL: expected bootloader byte 0x%02x, got 0x%02x",
                         exp, tx_q[tx_q_rd]);
                $finish;
            end
            tx_q_rd = tx_q_rd + 1;
        end
    endtask

    reg [7:0] b;
    integer k;

    initial begin
        $display("program runner start (PROG_WORDS=%0d, timeout=%0d ns)",
                 `PROG_WORDS, `SIM_TIMEOUT_NS);
        fork
            begin
                #(`SIM_TIMEOUT_NS);
                $display("\nFAIL: global simulation timeout");
                $finish;
            end
        join_none

        #1000 reset = 1'b1;

        // Wait for bootloader 'l' announcement.
        wait_byte(8'h6c);
        // Bootloader has already passed its DIP-switch boot-mode check; set
        // GPIO bit 2 (SW1_BOOT_FROM_SRAM) so tests such as mmldiv64_test2
        // skip their 1-second Delay while USART stays initialized.
        gpio_val = 32'h0000_0004;
        $display("\n[%0t] bootloader ready, sending bootstrap count=1 + word0",
                 $time);

        // Word count = 1 (big-endian, 4 bytes).
        uart_send_byte(8'h00);
        uart_send_byte(8'h00);
        uart_send_byte(8'h00);
        uart_send_byte(8'h01);

        // First word of the preloaded image.
        b = (prog_mem[0] >> 24) & 8'hff; uart_send_byte(b);
        b = (prog_mem[0] >> 16) & 8'hff; uart_send_byte(b);
        b = (prog_mem[0] >>  8) & 8'hff; uart_send_byte(b);
        b = (prog_mem[0] >>  0) & 8'hff; uart_send_byte(b);
    end
endmodule
