"""Generate and run a small iverilog testbench for an m2v-ng generated core.

This file lives under tests/m2v because it is test infrastructure for the
m2v lane.  It uses the public port table from tools/m2v/emit.py and emulates
the eMIPS extension handshake closely enough to exercise the generated FSM:
read-port registers, one-cycle direct REGWRITE strobes, big-endian memory
responses, PCLK handshake and PCNEXT capture.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from typing import Dict, List, Optional, Tuple

from m2v.emit import INPUT_PORTS, OUTPUT_PORTS


MEM_SIZE = 512

# Inputs driven by the testbench itself.
_DRIVEN_INPUTS = {
    "CLK",
    "RESET",
    "EN",
    "GR",
    "PCLK",
    "INSTR",
    "PC",
    "RDREG1DATA",
    "RDREG2DATA",
    "RDREG3DATA",
    "RDREG4DATA",
    "REGRDY",
    "REGFULL",
    "REGEMPTY",
    "EXTNOP_MA",
    "MDATA_IN",
    "MDATA_VLD_IN",
    "EXCEXT",
}

_INPUT_DEFAULTS = {
    "BAT_EN_IN": "1'b0",
    "BYTES": "2'b0",
    "ENEXT": "1'b0",
    "EXTCLK_EN": "1'b0",
    "EXTNOP_EX": "1'b0",
    "LDEXT": "1'b1",
    "MADDR_IN": "32'b0",
    "OE_IN": "1'b0",
    "REGWRITE1_RG": "1'b0",
    "REGWRITE2_RG": "1'b0",
    "SRT": "1'b0",
    "WE_IN": "1'b0",
    "WRDATA1_RG": "32'b0",
    "WRDATA2_RG": "32'b0",
    "WRREG1_RG": "5'b0",
    "WRREG2_RG": "5'b0",
    "RX": "1'b1",
}


def make_testbench(
    *,
    core_name: str,
    instr_word: int,
    pc: int = 0x1000,
    reg_init: Optional[Dict[int, int]] = None,
    mem_init: Optional[Dict[int, int]] = None,
    watch_addrs: Optional[List[int]] = None,
) -> str:
    reg_init = reg_init or {}
    mem_init = mem_init or {}
    watch_addrs = watch_addrs or []
    L: List[str] = []
    L.append("`timescale 1ns / 1ps")
    L.append("module tb;")
    L.append("  reg CLK;")
    L.append("  reg RESET;")
    L.append("  reg EN;")
    L.append("  reg GR;")
    L.append("  reg PCLK;")
    L.append("  reg [31:0] INSTR;")
    L.append("  reg [31:0] PC;")
    L.append("  reg [31:0] RDREG1DATA;")
    L.append("  reg [31:0] RDREG2DATA;")
    L.append("  reg [31:0] RDREG3DATA;")
    L.append("  reg [31:0] RDREG4DATA;")
    L.append("  reg REGRDY;")
    L.append("  reg REGFULL;")
    L.append("  reg REGEMPTY;")
    L.append("  reg EXTNOP_MA;")
    L.append("  reg [31:0] MDATA_IN;")
    L.append("  reg MDATA_VLD_IN;")
    L.append("  reg EXCEXT;")
    L.append("  reg [31:0] regs [0:31];")
    L.append(f"  reg [7:0] mem [0:{MEM_SIZE - 1}];")
    L.append("  integer i;")
    L.append("  integer timeout;")
    L.append("  integer mem_timer;")
    L.append("  integer mem_vld_left;")
    L.append("  integer req_state;")
    L.append("  reg req_we;")
    L.append("  reg req_bls;")
    L.append("  reg req_hls;")
    L.append("  reg [31:0] req_addr;")
    L.append("  reg [31:0] req_wdata;")
    L.append("  reg got_pcnext;")
    L.append("  reg [31:0] got_pcnext_addr;")
    for name, width in OUTPUT_PORTS:
        if width:
            L.append(f"  wire [{width - 1}:0] w_{name};")
        else:
            L.append(f"  wire w_{name};")
    L.append("")
    L.append("  initial begin CLK = 1'b0; forever #5 CLK = ~CLK; end")
    L.append("  always @(posedge CLK) PCLK <= ~PCLK;")

    # Constant input connections and DUT instantiation.
    L.append(f"  {core_name} dut (")
    conns = []
    for name, _ in INPUT_PORTS:
        if name in _DRIVEN_INPUTS:
            conns.append((name, name))
        else:
            conns.append((name, _INPUT_DEFAULTS.get(name, "1'b0")))
    for name, _ in OUTPUT_PORTS:
        conns.append((name, f"w_{name}"))
    for i, (port, sig) in enumerate(conns):
        comma = "," if i + 1 < len(conns) else ""
        L.append(f"    .{port}({sig}){comma}")
    L.append("  );")
    L.append("")

    # Register read mux.  A single-cycle combinational model is sufficient
    # because the generated extension holds read addresses for 5 cycles.
    L.append("  always @(*) begin")
    for n in range(1, 5):
        L.append(f"    RDREG{n}DATA = (w_RDREG{n} == 5'd0) ? 32'b0 : regs[w_RDREG{n}];")
    L.append("  end")
    L.append("")

    # Direct register write capture (write address is multiplexed on RDREG1/2).
    L.append("  always @(posedge CLK) begin")
    L.append("    if (RESET && GR && REGRDY && !REGFULL) begin")
    L.append("      if (w_REGWRITE1 && (w_RDREG1 != 5'd0)) regs[w_RDREG1] = w_WRDATA1;")
    L.append("      if (w_REGWRITE2 && (w_RDREG2 != 5'd0)) regs[w_RDREG2] = w_WRDATA2;")
    L.append("    end")
    L.append("  end")
    L.append("")

    # Big-endian byte memory and extension transaction model.
    L.append("  function [31:0] mem_word;")
    L.append("    input [31:0] a;")
    L.append("    integer b;")
    L.append("    begin")
    L.append("      b = a[8:0] & ~32'd3;")
    L.append(f"      if (b + 3 < {MEM_SIZE})")
    L.append("        mem_word = {mem[b], mem[b+1], mem[b+2], mem[b+3]};")
    L.append("      else")
    L.append("        mem_word = 32'b0;")
    L.append("    end")
    L.append("  endfunction")
    L.append("")
    L.append("  task mem_write_req;")
    L.append("    input [31:0] a;")
    L.append("    input [31:0] d;")
    L.append("    input bls;")
    L.append("    input hls;")
    L.append("    integer b;")
    L.append("    reg [7:0] byt;")
    L.append("    begin")
    L.append("      b = a[8:0] & ~32'd3;")
    L.append("      if (bls) begin")
    L.append("        if (a[8:0] < 512)")
    L.append("          mem[a[8:0]] = (d >> (8 * (3 - a[1:0]))) & 8'hff;")
    L.append("      end else if (hls) begin")
    L.append("        if (b + 3 < 512) begin")
    L.append("          if (a[1]) begin")
    L.append("            mem[b+2] = (d >> 8) & 8'hff;")
    L.append("            mem[b+3] = d & 8'hff;")
    L.append("          end else begin")
    L.append("            mem[b+0] = (d >> 24) & 8'hff;")
    L.append("            mem[b+1] = (d >> 16) & 8'hff;")
    L.append("          end")
    L.append("        end")
    L.append("      end else begin")
    L.append("        if (b + 3 < 512) begin")
    L.append("          mem[b+0] = (d >> 24) & 8'hff;")
    L.append("          mem[b+1] = (d >> 16) & 8'hff;")
    L.append("          mem[b+2] = (d >> 8) & 8'hff;")
    L.append("          mem[b+3] = d & 8'hff;")
    L.append("        end")
    L.append("      end")
    L.append("    end")
    L.append("  endtask")
    L.append("")
    L.append("  always @(posedge CLK) begin")
    L.append("    if (!RESET) begin")
    L.append("      req_state <= 0;")
    L.append("      mem_timer <= 0;")
    L.append("      mem_vld_left <= 0;")
    L.append("      MDATA_VLD_IN <= 1'b0;")
    L.append("      MDATA_IN <= 32'b0;")
    L.append("      req_we <= 1'b0; req_bls <= 1'b0; req_hls <= 1'b0;")
    L.append("      req_addr <= 32'b0; req_wdata <= 32'b0;")
    L.append("      got_pcnext <= 1'b0; got_pcnext_addr <= 32'b0;")
    L.append("    end else begin")
    L.append("      if (GR && w_PCNEXT) begin")
    L.append("        got_pcnext <= 1'b1;")
    L.append("        got_pcnext_addr <= w_EXTADD;")
    L.append("      end")
    L.append("      if (mem_vld_left > 0) begin")
    L.append("        mem_vld_left <= mem_vld_left - 1;")
    L.append("        if (mem_vld_left == 1) MDATA_VLD_IN <= 1'b0;")
    L.append("      end")
    L.append("      case (req_state)")
    L.append("        0: begin")
    L.append("          MDATA_VLD_IN <= 1'b0;")
    L.append("          if (GR && (w_MOE_OUT || w_MWE_OUT)) begin")
    L.append("            req_addr <= w_MADDR_OUT;")
    L.append("            req_wdata <= w_MDATA_OUT;")
    L.append("            req_we <= w_MWE_OUT;")
    L.append("            req_bls <= w_BLS_OUT;")
    L.append("            req_hls <= w_HLS_OUT;")
    L.append("            mem_timer <= 12;")
    L.append("            req_state <= 1;")
    L.append("          end")
    L.append("        end")
    L.append("        1: begin")
    L.append("          if (mem_timer > 0) mem_timer <= mem_timer - 1;")
    L.append("          else begin")
    L.append("            if (req_we) mem_write_req(req_addr, req_wdata, req_bls, req_hls);")
    L.append("            else MDATA_IN <= mem_word(req_addr);")
    L.append("            MDATA_VLD_IN <= 1'b1;")
    L.append("            mem_vld_left <= 5;")
    L.append("            req_state <= 2;")
    L.append("          end")
    L.append("        end")
    L.append("        2: begin")
    L.append("          if (!(w_MOE_OUT || w_MWE_OUT)) req_state <= 0;")
    L.append("        end")
    L.append("        default: req_state <= 0;")
    L.append("      endcase")
    L.append("    end")
    L.append("  end")
    L.append("")

    # Initialization and run sequence.
    L.append("  initial begin")
    L.append("    RESET = 1'b0; EN = 1'b0; GR = 1'b0; PCLK = 1'b0;")
    L.append("    INSTR = 32'b0; PC = 32'b0; EXCEXT = 1'b0;")
    L.append("    REGRDY = 1'b1; REGFULL = 1'b0; REGEMPTY = 1'b1; EXTNOP_MA = 1'b1;")
    L.append("    MDATA_IN = 32'b0; MDATA_VLD_IN = 1'b0;")
    for r in range(32):
        L.append(f"    regs[{r}] = 32'h{reg_init.get(r, 0) & 0xFFFFFFFF:08x};")
    for a in range(MEM_SIZE):
        L.append(f"    mem[{a}] = 8'h{mem_init.get(a, 0) & 0xFF:02x};")
    L.append("    #1;")
    L.append("    repeat (5) @(negedge CLK);")
    L.append("    RESET = 1'b1;")
    L.append("    @(negedge CLK);")
    L.append(f"    INSTR = 32'h{instr_word & 0xFFFFFFFF:08x};")
    L.append(f"    PC = 32'h{pc & 0xFFFFFFFF:08x};")
    L.append("    EN = 1'b1;")
    L.append("    timeout = 0;")
    L.append("    while ((w_ACK !== 1'b1) && (timeout < 500)) begin")
    L.append("      @(negedge CLK); timeout = timeout + 1;")
    L.append("    end")
    L.append("    if (timeout >= 500) begin")
    L.append('      $display("TIMEOUT_ACK"); $finish;')
    L.append("    end")
    L.append("    GR = 1'b1;")
    L.append("    timeout = 0;")
    L.append("    while ((w_DNE_OUT !== 1'b1) && (timeout < 10000)) begin")
    L.append("      @(negedge CLK); timeout = timeout + 1;")
    L.append("    end")
    L.append("    if (timeout >= 10000) begin")
    L.append('      $display("TIMEOUT_DONE"); $finish;')
    L.append("    end")
    L.append("    repeat (10) @(negedge CLK);")
    L.append('    $display("RESULT pcnext=%0d addr=%08x", got_pcnext, got_pcnext_addr);')
    L.append('    for (i = 0; i < 32; i = i + 1) $display("REG %0d %08x", i, regs[i]);')
    for a in watch_addrs:
        L.append(f'    $display("MEM {a} %02x", mem[{a}]);')
    L.append('    $display("DONE");')
    L.append("    $finish;")
    L.append("  end")
    L.append("endmodule")
    L.append("")
    return "\n".join(L)


def run_case(
    verilog_path: str,
    *,
    core_name: str,
    instr_word: int,
    pc: int = 0x1000,
    reg_init: Optional[Dict[int, int]] = None,
    mem_init: Optional[Dict[int, int]] = None,
    watch_addrs: Optional[List[int]] = None,
) -> dict:
    """Compile and run one iverilog case; returns parsed result dictionary."""
    iverilog = shutil.which("iverilog")
    vvp = shutil.which("vvp")
    if not iverilog or not vvp:
        raise RuntimeError("iverilog/vvp not available")
    tb = make_testbench(
        core_name=core_name,
        instr_word=instr_word,
        pc=pc,
        reg_init=reg_init,
        mem_init=mem_init,
        watch_addrs=watch_addrs,
    )
    with tempfile.TemporaryDirectory(prefix="m2v-test-") as td:
        tb_path = os.path.join(td, "tb.v")
        out_path = os.path.join(td, "sim.vvp")
        with open(tb_path, "w", encoding="utf-8") as fh:
            fh.write(tb)
        cp = subprocess.run(
            [iverilog, "-g2005", "-o", out_path, tb_path, verilog_path],
            text=True,
            capture_output=True,
        )
        if cp.returncode != 0:
            raise RuntimeError(
                f"iverilog compile failed ({cp.returncode}):\n{cp.stdout}\n{cp.stderr}"
            )
        sim = subprocess.run(
            [vvp, out_path], text=True, capture_output=True, timeout=60
        )
        if sim.returncode != 0:
            raise RuntimeError(
                f"vvp failed ({sim.returncode}):\n{sim.stdout}\n{sim.stderr}"
            )
    text = sim.stdout
    if "TIMEOUT_ACK" in text or "TIMEOUT_DONE" in text:
        raise AssertionError(f"simulation timed out:\n{text}")
    regs: Dict[int, int] = {}
    mem: Dict[int, int] = {}
    pcnext = False
    addr = 0
    for line in text.splitlines():
        m = re.match(r"RESULT pcnext=(\d+) addr=([0-9a-fA-F]+)", line)
        if m:
            pcnext = m.group(1) != "0"
            addr = int(m.group(2), 16)
            continue
        m = re.match(r"REG (\d+) ([0-9a-fA-F]+)", line)
        if m:
            regs[int(m.group(1))] = int(m.group(2), 16)
            continue
        m = re.match(r"MEM (\d+) ([0-9a-fA-F]+)", line)
        if m:
            mem[int(m.group(1))] = int(m.group(2), 16)
    return {"writes": regs, "mem": mem, "pcnext": pcnext, "next_pc": addr, "raw": text}
