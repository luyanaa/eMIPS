`timescale 1ns/1ps

// ASIC eFPGA integration runner: instantiates MIPSPL_ASIC (eMIPS core with
// eFPGA fabric + ext0_efpga_bridge + EXT_CONFIG loader) with pll_sim.
//   * SRAM is preloaded from sim/build/prog_preload.hex (stored byte order).
//   * The bootloader still boots over UART, but only the first program word
//     is downloaded (identical to the preloaded image).  This initializes the
//     USART/PMT as usual without streaming the whole image over 37 kbaud.
//   * TX output is printed and scanned for "TEST PASSED SUCCESSFULLY".
module tb_asic_efpga;
    localparam integer BIT_NS = 26880;
    localparam integer PASS_LEN = 24;

`ifndef SIM_TIMEOUT_NS
    `define SIM_TIMEOUT_NS 1000000000
`endif

    reg clk = 1'b0;
    reg btn_reset = 1'b1; // active-high ULX3S FIRE button; core reset = ~btn_reset
    reg rx = 1'b1;
    reg [3:0] sw = 4'b0000;
    wire tx;
    wire [7:0] led;

    always #5 clk = ~clk; // 100 MHz in simulation (pll_sim ties all clocks to clk)

    MIPSPL_ASIC emips(
        .clk25   (clk),
        .btn_reset(btn_reset),
        .uart_rx (rx),
        .uart_tx (tx),
        .sw      (sw),
        .led     (led)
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
            // Stay busy through the stop bit (and any inter-character gap up
            // to one bit time).  Releasing mon_busy at the last data-bit
            // sample point races the next character's start-bit negedge,
            // which silently drops characters in back-to-back output.
            #(BIT_NS);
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

        #1000 btn_reset = 1'b0;

        // Wait for bootloader 'l' announcement.
        wait_byte(8'h6c);
        // Bootloader has already passed its DIP-switch boot-mode check; set
        // GPIO bit 2 (SW1_BOOT_FROM_SRAM) so tests such as mmldiv64_test2
        // skip their 1-second Delay while USART stays initialized.
        sw = 4'b0100;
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

    /* ---------- debug heartbeat: memory-controller FSM / bus probe ---------- */
    /* Prints every 2^20 clocks (~10.5ms sim time at 100 MHz); the sim-time
       stamps make wall-clock rate vs. sim progress directly measurable. */
    reg [31:0] hb = 0;
    always @(posedge clk) begin
        hb <= hb + 1;
        if (hb[19:0] == 20'h80000) begin
`ifdef EXT_EFPGA
            $display("[%0t] brg st=%0d en=%b gr=%b instr=%h rv=%b op=%0d rdn=%b rstn=%b rslt=%h dne=%b ri=%b ack=%b",
                     $time,
                     emips.ext0.bridge.state,
                     emips.ext0.bridge.en_r,
                     emips.ext0.bridge.gr_r,
                     emips.ext0.bridge.instr_r,
                     emips.ext0.bridge.fab_req_valid,
                     emips.ext0.bridge.fab_req_op,
                     emips.ext0.bridge.fab_resp_done,
                     emips.ext0.bridge.fab_rst_n,
                     emips.ext0.bridge.result_r,
                     emips.ext0.bridge.dne_r,
                     emips.ext0.bridge.ri_r,
                     emips.ext0.bridge.ack_r);
`endif
`ifdef FAB_BEHAV
            $display("[%0t] hb pc=%h mcstate=%0d MDNE=%b srt=%b addr=%h mcto=%0d dne{S,U,T,E}=%b%b%b%b cfg{en,rstn,stb,wcnt,ws,cst}=%b%b%b%h%0d%0d",
                     $time,
                     emips.mips.PC_WB,
                     emips.mips.mem.mc.state,
                     emips.mips.mem.mc.MDNE,
                     emips.mips.mem.mc.srt_r,
                     emips.mips.mem.mc.ADDR_IN,
                     emips.mips.mem.mc.timeout,
                     emips.mips.mem.mc.DNE_SRAM,
                     emips.mips.mem.mc.DNE_USART,
                     emips.mips.mem.mc.DNE_TIMER,
                     emips.mips.mem.mc.DNE_EFPGA,
                     emips.mips.mem.mc.efpga_cfg.core.ctrl_enable,
                     emips.mips.mem.mc.efpga_cfg.fabric_resetn,
                     emips.mips.mem.mc.efpga_cfg.SelfWriteStrobe,
                     emips.mips.mem.mc.efpga_cfg.core.word_count,
                     emips.mips.mem.mc.efpga_cfg.state,
                     emips.efpga.cfg_state);
`else
            $display("[%0t] hb pc=%h mcstate=%0d MDNE=%b srt=%b addr=%h mcto=%0d dne{S,U,T,E}=%b%b%b%b",
                     $time,
                     emips.mips.PC_WB,
                     emips.mips.mem.mc.state,
                     emips.mips.mem.mc.MDNE,
                     emips.mips.mem.mc.srt_r,
                     emips.mips.mem.mc.ADDR_IN,
                     emips.mips.mem.mc.timeout,
                     emips.mips.mem.mc.DNE_SRAM,
                     emips.mips.mem.mc.DNE_USART,
                     emips.mips.mem.mc.DNE_TIMER,
                     emips.mips.mem.mc.DNE_EFPGA);
`endif
        end
    end

    /* ---------- per-cycle tracer around the first CFU instruction ---------- */
    /* Arms when the efpga_add opcode word 0x78851000 is first visible at the
       extension instruction input, then dumps the arbitration handshake.
       Probes at the extension port level are extension-agnostic so the same
       trace can be captured for the mmldiv64 reference build (differential
       debugging); bridge-internals probes are guarded by EXT_EFPGA. */
    reg        trace_armed = 1'b0;
    reg [9:0]  trace_cnt = 0;
    reg        en_d = 1'b0;
    wire       cfu_seen = (emips.ext0.INSTR[31:26] == 6'b011110);
    always @(posedge clk) begin
        en_d <= emips.ext0.EN;
        if (!trace_armed && cfu_seen && emips.ext0.EN && !en_d) begin
            trace_armed <= 1'b1;
            trace_cnt   <= 0;
            $display("[%0t] TRACE-ARM en rose with cfu opcode at ext input, EXTCTR=%h", $time, emips.mips.cp0.EXTCTRreg);
        end else if (trace_armed && trace_cnt < 800) begin
            trace_cnt <= trace_cnt + 1;
            $display("[%0t] tr%03d pcwb=%h instrEX=%h | en=%b gr=%b ack=%b ri_e0=%b ri_pa=%b xstall=%b extctr=%h rewb=%b pcnext=%b",
                     $time, trace_cnt,
                     emips.mips.PC_WB,
                     emips.ext0.INSTR,
                     emips.ext0.EN, emips.ext0.GR, emips.ext0.ACK,
                     emips.ext0.RI,
                     emips.mips.RI_PA,
                     emips.mips.EXTSTALL_PA,
                     emips.mips.cp0.EXTCTRreg,
                     emips.ext0.REWB,
                     emips.ext0.PCNEXT);
            $display("[%0t] tr%03d+ regrdy=%b regfull=%b regempty=%b regwrite1=%b regwrite2=%b rdreg1=%h rdreg2=%h wrdata1e=%h xnopex=%b xnopma=%b xnopwb=%b extadd=%h extpc=%h | rf: GR_RG=%b fullwb=%b emptywb=%b rwma=%b rwb=%b wrstate=%b rden=%b wrpending=%b wr1rg=%b wrreg1rg=%h wrdata1rg=%h",
                     $time, trace_cnt,
                     emips.ext0.REGRDY,
                     emips.ext0.REGFULL,
                     emips.ext0.REGEMPTY,
                     emips.ext0.REGWRITE1,
                     emips.ext0.REGWRITE2,
                     emips.ext0.RDREG1,
                     emips.ext0.RDREG2,
                     emips.ext0.WRDATA1,
                     emips.mips.EXTNOP_EX,
                     emips.mips.EXTNOP_MA,
                     emips.mips.EXTNOP_WB,
                     emips.ext0.EXTADD,
                     emips.ext0.PC,
                     emips.mips.GR_RG,
                     emips.mips.regs.FULL_WRBUF,
                     emips.mips.regs.EMPTY_WRBUF,
                     emips.mips.REGWRITE_MA_RG,
                     emips.mips.REGWRITE_WB_RG,
                     emips.mips.regs.wrstate,
                     emips.mips.regs.rden,
                     emips.mips.regs.wrpending,
                     emips.mips.REGWRITE1_RG,
                     emips.mips.WRREG1_RG,
                     emips.mips.WRDATA1_RG);
`ifdef EXT_EFPGA
            $display("[%0t] tr%03d# brgst=%0d ri_b=%b rv=%b rdn=%b rw1=%b xnopma=%b rstn=%b rs1=%h rs2=%h",
                     $time, trace_cnt,
                     emips.ext0.bridge.state,
                     emips.ext0.bridge.ri_r,
                     emips.ext0.bridge.fab_req_valid,
                     emips.ext0.bridge.fab_resp_done,
                     emips.ext0.bridge.regwrite1_r,
                     emips.ext0.bridge.extnop_ma_r,
                     emips.ext0.bridge.fab_rst_n,
                     emips.ext0.bridge.fab_rs1,
                     emips.ext0.bridge.fab_rs2);
`endif
        end
    end
    /* ---------- retirement-order tracer ---------- */
    /* Logs each new PC_WB value (approximate retirement order) after the
       first CFU instruction is seen, for pipeline-ordering comparison
       between the efpga bridge and the mmldiv64 reference. */
    reg [31:0] pcwb_d = 32'b0;
    reg [7:0]  pcwb_cnt = 0;
    always @(posedge clk) begin
        if (trace_armed && (emips.mips.PC_WB != pcwb_d) && pcwb_cnt < 8'd200) begin
            pcwb_d   <= emips.mips.PC_WB;
            pcwb_cnt <= pcwb_cnt + 1;
            $display("[%0t] RETIRE pcwb=%h instrEX=%h", $time, emips.mips.PC_WB, emips.ext0.INSTR);
        end
    end

    /* ---------- register-file write commit logger ---------- */
    /* Logs every register write committed by the registerfile4 write FSM
       (entry into state 3'b011 normal / 3'b111 extension), with the muxed
       write-port inputs.  Active only after the tracer has armed, i.e. once
       the first CFU instruction is in flight. */
    reg [2:0] wrstate_d = 3'b0;
    always @(posedge clk) begin
        wrstate_d <= emips.mips.regs.wrstate;
        if (trace_armed &&
            (emips.mips.regs.wrstate == 3'b010 || emips.mips.regs.wrstate == 3'b110) &&
            (emips.mips.regs.wrbufs[41])) begin
            $display("[%0t] WRCOMMIT st=%b reg=%0d data=%h | rdreg1=%h rdreg2=%h wrdata1e=%h wrreg1rg=%h wrdata1rg=%h gr=%b rewb=%b xnopwb=%b",
                     $time, emips.mips.regs.wrstate,
                     emips.mips.regs.wrbufs[36:32],
                     emips.mips.regs.wrbufs[31:0],
                     emips.ext0.RDREG1, emips.ext0.RDREG2,
                     emips.ext0.WRDATA1,
                     emips.mips.WRREG1_RG, emips.mips.WRDATA1_RG,
                     emips.ext0.GR, emips.ext0.REWB, emips.mips.EXTNOP_WB);
        end
    end

    /* strobe emission tracer: first few config words through the loader */
    reg [7:0] stb_seen = 0;
    always @(posedge clk) begin
        if (emips.mips.mem.mc.efpga_cfg.SelfWriteStrobe && stb_seen < 8'd12) begin
            stb_seen <= stb_seen + 1;
            $display("[%0t] cfgstrobe #%0d data=%h", $time, stb_seen,
                     emips.mips.mem.mc.efpga_cfg.SelfWriteData);
        end
    end
endmodule
