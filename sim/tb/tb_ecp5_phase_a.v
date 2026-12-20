`timescale 1ns/1ps

// Phase A simulation testbench: boot the eMIPS bootloader from BRAM, load a
// precompiled test image over the bootloader UART protocol, and check that a
// program runs from SRAM and communicates over the USART.
//
// The bootloader transmits at a bit period of 26880 ns with the reset
// configuration (USART CLK = 100 MHz, CLKDIV_4, baud register = 0x29,
// 8 data bits, no parity, 1 stop bit, LSB first).
module tb_ecp5_phase_a;
    localparam integer BIT_NS = 26880;

    reg clk = 1'b0;
    reg btn_reset = 1'b1; // active-high FIRE button; core reset = ~btn_reset
    reg rx = 1'b1;
    reg [3:0] sw = 4'b0000; // all off: UART download boot
    wire tx;
    wire [7:0] led;

    always #5 clk = ~clk; // 100 MHz simulation clock (pll_sim ties all clocks to it)

    MIPSPL_ECP5 emips(
        .clk25     (clk),
        .btn_reset (btn_reset),
        .uart_rx   (rx),
        .uart_tx   (tx),
        .sw        (sw),
        .led       (led)
    );

`ifndef PROG_WORDS
    `define PROG_WORDS 50
`endif

    reg [31:0] prog_mem [0:`PROG_WORDS-1];
    initial begin
        $readmemh("sim/build/prog.hex", prog_mem);
    end

    /* ---------- UART TX monitor (DUT -> host) ---------- */
    reg [7:0] tx_q [0:8191];
    integer tx_q_wr = 0;
    integer tx_q_rd = 0;
    integer tx_byte_count = 0;

    reg [7:0] mon_byte;
    integer mon_i;
    reg mon_busy = 1'b0;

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
                tx_byte_count = tx_byte_count + 1;
                $display("[%0t] UART TX byte 0x%02x", $time, mon_byte);
            end
            mon_busy = 1'b0;
        end
    end

    /* ---------- UART TX host driver (host -> DUT) ---------- */
    task uart_send_byte(input [7:0] b);
        integer j;
        begin
            rx = 1'b0;
            #(BIT_NS);
            for (j = 0; j < 8; j = j + 1) begin
                rx = b[j];
                #(BIT_NS);
            end
            rx = 1'b1; // stop bit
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
                    $display("FAIL: timeout waiting for UART TX byte 0x%02x", exp);
                    $finish;
                end
            end
            if (tx_q[tx_q_rd] !== exp) begin
                $display("FAIL: expected UART TX byte 0x%02x, got 0x%02x",
                         exp, tx_q[tx_q_rd]);
                $finish;
            end
            tx_q_rd = tx_q_rd + 1;
        end
    endtask

    integer w;
    integer k;
    integer cnt;
    reg [7:0] b;

    initial begin
        $display("phase A test start (PROG_WORDS=%0d)", `PROG_WORDS);

        // Watchdog
        fork
            begin
                #200000000;
                $display("FAIL: global simulation timeout");
                $finish;
            end
        join_none

        #1000 btn_reset = 1'b0;

        // 1. Bootloader announces UART download with 'l' (0x6c).
        wait_byte(8'h6c);
        $display("[%0t] bootloader sent 'l'", $time);

        // 2. Send word count, big-endian, 4 bytes.
        cnt = `PROG_WORDS;
        for (k = 3; k >= 0; k = k - 1) begin
            b = (cnt >> (8*k)) & 8'hff;
            uart_send_byte(b);
        end
        // Bootloader echoes the 4 bytes, then sends 's' (0x73).
        for (k = 3; k >= 0; k = k - 1) begin
            b = (cnt >> (8*k)) & 8'hff;
            wait_byte(b);
        end
        wait_byte(8'h73);
        $display("[%0t] bootloader accepted word count %0d and sent 's'", $time, cnt);

        // 3. Stream program image: 4 bytes per word, big-endian.
        for (w = 0; w < `PROG_WORDS; w = w + 1) begin
            for (k = 3; k >= 0; k = k - 1) begin
                b = (prog_mem[w] >> (8*k)) & 8'hff;
                uart_send_byte(b);
            end
        end
        // Bootloader echoes every received byte while loading.
        for (w = 0; w < `PROG_WORDS; w = w + 1) begin
            for (k = 3; k >= 0; k = k - 1) begin
                b = (prog_mem[w] >> (8*k)) & 8'hff;
                wait_byte(b);
            end
        end
        $display("[%0t] program image loaded and echoed", $time);

        // 4. Run test: for techo.bin, expect '?', then echo of 'A' and 'q'.
        wait_byte(8'h3f); // '?'
        $display("[%0t] program sent '?'", $time);

        uart_send_byte(8'h41); // 'A'
        wait_byte(8'h41);
        $display("[%0t] program echoed 'A'", $time);

        uart_send_byte(8'h71); // 'q' -> test complete
        wait_byte(8'h71);
        $display("[%0t] program echoed 'q'", $time);

        $display("PASS: Phase A UART/SRAM boot and techo program completed");
        $finish;
    end
endmodule
