"""Focused tests for the clean-room m2v-ng lane.

Run from the repository root:
    PYTHONPATH=tools python3 -m unittest discover -s tests/m2v -v
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
TEST_DIR = Path(__file__).resolve().parent
for p in (str(TOOLS), str(TEST_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from m2v.bbw import BbwError, encode_extension_word, format_bbw, parse_bbw
from m2v.compiler import CompileError, compile_file, compile_pattern
from m2v.golden import execute_plan
from m2v.emit import emit_verilog
from m2v.sched import SequentialScheduler, get_scheduler, list_schedulers
from m2v.mips import decode, disassemble_word

try:
    from verilog_harness import run_case
except Exception:  # pragma: no cover
    run_case = None


PATS_BBW = ROOT / "tb" / "bbtools" / "patts.bbw"
SMALL_BBW = TEST_DIR / "small.bbw"


def run_cli(args, cwd=ROOT):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(TOOLS) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(
        [sys.executable, "-m", "m2v", *args],
        cwd=str(cwd),
        env=env,
        text=True,
        capture_output=True,
    )


def compare_hw_golden(testcase, plan, verilog, instr_word, *, pc=0x1000, reg_init=None, mem_init=None, watch=None):
    reg_init = dict(reg_init or {})
    mem_init = dict(mem_init or {})
    g = execute_plan(plan, instr_word, pc=pc, reg_init=reg_init, mem_init=mem_init)
    hw = run_case(
        verilog,
        core_name="ext_id",
        instr_word=instr_word,
        pc=pc,
        reg_init=reg_init,
        mem_init=mem_init,
        watch_addrs=watch or [],
    )
    # Check all architectural registers: only dirty writes should change state.
    expected_regs = {i: reg_init.get(i, 0) & 0xFFFFFFFF for i in range(32)}
    expected_regs.update(g.writes)
    for i in range(32):
        testcase.assertEqual(
            hw["writes"][i],
            expected_regs[i],
            f"register ${i} mismatch; raw simulation:\n{hw['raw'][-2000:]}",
        )
    testcase.assertEqual(hw["pcnext"], g.pcnext)
    if g.pcnext:
        testcase.assertEqual(hw["next_pc"], g.next_pc)
    else:
        testcase.assertEqual(g.next_pc, (pc + len(plan.decoded) * 4) & 0xFFFFFFFF)
    for a in watch or []:
        testcase.assertEqual(hw["mem"][a], g.memory.get(a, 0), f"memory byte 0x{a:x}")
    return g, hw


class TestBbwParsing(unittest.TestCase):
    def test_parse_patts(self):
        bbw = parse_bbw(str(PATS_BBW))
        self.assertEqual([p.name for p in bbw.patterns], ["return", "__ull_div", "R_DrawColumnLoop_c"])
        ret = bbw.patterns[0]
        self.assertEqual(ret.arch, "MIPSBE")
        self.assertEqual(ret.registers, [0, 29, 31])
        self.assertEqual([v.offset for v in ret.values], [0, 8])
        self.assertEqual([v.address for v in ret.values], [0x10, 0x18])
        self.assertEqual(ret.code_size, 12)
        # The BBW code hex is byte-swapped relative to the MIPSBE word.
        self.assertEqual(ret.mips_words()[0], 0x8C220010)  # lw r2,0x10(r1)
        self.assertEqual(disassemble_word(ret.mips_words()[0]), "lw r2,0x10(r1)")
        self.assertEqual(ret.mips_words()[1], 0x00400008)  # jr r2

    def test_valuess_typo_and_roundtrip(self):
        bbw = parse_bbw(str(PATS_BBW))
        div = bbw.patterns[1]
        self.assertEqual(len(div.values), 1)
        self.assertEqual(div.values[0].offset, 40)
        self.assertEqual(div.values[0].address, 5)
        text = format_bbw(bbw)
        from m2v.bbw import parse_bbw_text

        bbw2 = parse_bbw_text(text)
        self.assertEqual([p.name for p in bbw2.patterns], [p.name for p in bbw.patterns])
        self.assertEqual(bbw2.patterns[1].values[0].address, 5)

    def test_small_bbw(self):
        bbw = parse_bbw(str(SMALL_BBW))
        self.assertEqual(len(bbw.patterns), 1)
        self.assertEqual(bbw.patterns[0].code_size, 24)
        self.assertEqual(bbw.patterns[0].fields[0].kind, "c")
        self.assertEqual(bbw.patterns[0].fields[0].value, 0b010100)

    def test_bad_bbw_error(self):
        with self.assertRaises(BbwError):
            from m2v.bbw import parse_bbw_text

            parse_bbw_text("not a section\n")


class TestSchedulerAndCompiler(unittest.TestCase):
    def test_scheduler_registry(self):
        self.assertIn("sequential", list_schedulers())
        self.assertIsInstance(get_scheduler("sequential"), SequentialScheduler)
        with self.assertRaises(ValueError):
            get_scheduler("does-not-exist")

    def test_compile_patts_all_supported(self):
        bbw = parse_bbw(str(PATS_BBW))
        plans = compile_file(bbw)
        self.assertEqual([p.opcode for p in plans], [0x1F, 0x1E, 0x1D])
        self.assertEqual([len(p.decoded) for p in plans], [3, 12, 11])
        # Branch + delay-slot structure and self-loop recognition.
        self.assertEqual(len(plans[0].read_groups), 1)
        self.assertEqual(plans[1].read_groups, [[1, 2, 3, 4], [5, 6]])
        self.assertEqual(plans[2].read_groups, [[1, 2, 3, 4], [5, 6, 7, 8], [9]])
        for plan in plans:
            self.assertEqual(plan.schedule.scheduler, "sequential")
            self.assertEqual(len(plan.schedule.entries), len(plan.decoded))
            self.assertEqual(plan.schedule.total_cycles, len(plan.decoded))
            self.assertGreater(len(plan.states), 0)

    def test_symbolic_encoding_resolution(self):
        bbw = parse_bbw(str(PATS_BBW))
        plans = compile_file(bbw)
        div = plans[1]
        syms = div.sym_by_key()
        # Preconditions derive r1=r2+1, r5=r4+1, r6=r4+2 at runtime, and
        # r3 is the constant 11 from [registers].
        self.assertTrue(syms["r2"].encoded)
        self.assertTrue(syms["r4"].encoded)
        self.assertFalse(syms["r1"].encoded)
        self.assertEqual(syms["r1"].anchor, "r2")
        self.assertEqual(syms["r1"].delta, 1)
        self.assertEqual(syms["r6"].anchor, "r4")
        self.assertEqual(syms["r6"].delta, 2)
        self.assertFalse(syms["r3"].encoded)
        self.assertEqual(syms["r3"].const, 11)
        # return: v1 = v0 + 8, v1 encoded in the extension instruction.
        syms0 = plans[0].sym_by_key()
        self.assertEqual(syms0["v0"].anchor, "v1")
        self.assertEqual(syms0["v0"].delta, -8)

    def test_unsupported_instruction_clean_error(self):
        # A one-instruction pattern containing lwl (not supported by m2v-ng).
        def swap(x):
            return int.from_bytes((x & 0xFFFFFFFF).to_bytes(4, "big"), "little")

        word = (0x22 << 26) | (1 << 21) | (2 << 16) | 0  # lwl r2,0(r1)
        text = f"""[bbname bad]
MIPSBE
[encoding]
[r1=r0+1;r2=r0+2]b26.6:c010101;b21.5:r1;b16.5:r2;
[code 4]
{swap(word):x}
[disasm]
lwl r2,0(r1)
[registers 3]
0,1,2
"""
        from m2v.bbw import parse_bbw_text

        pat = parse_bbw_text(text).patterns[0]
        with self.assertRaises(CompileError) as cm:
            compile_pattern(pat, 0)
        self.assertIn("unsupported MIPS instruction", str(cm.exception))
        self.assertIn("lwl", str(cm.exception))

    def test_unsupported_opcode_cli(self):
        def swap(x):
            return int.from_bytes((x & 0xFFFFFFFF).to_bytes(4, "big"), "little")

        word = (0x22 << 26) | (1 << 21) | (2 << 16) | 0
        text = f"""[bbname bad]
MIPSBE
[encoding]
[r1=r0+1;r2=r0+2]b26.6:c010101;b21.5:r1;b16.5:r2;
[code 4]
{swap(word):x}
[disasm]
lwl r2,0(r1)
[registers 3]
0,1,2
"""
        with tempfile.TemporaryDirectory() as td:
            bbw = Path(td) / "bad.bbw"
            out = Path(td) / "bad.v"
            bbw.write_text(text)
            cp = run_cli([str(bbw), "-o", str(out)])
            self.assertNotEqual(cp.returncode, 0)
            self.assertIn("unsupported MIPS instruction", cp.stderr)
            self.assertFalse(out.exists())


class TestGoldenModel(unittest.TestCase):
    def test_small_straight_exact(self):
        bbw = parse_bbw(str(SMALL_BBW))
        plan = compile_file(bbw)[0]
        pat = bbw.patterns[0]
        w = encode_extension_word(pat)
        reg_init = {1: 10, 2: 20, 4: 0x40}
        mem_init = {0x40: 0xDE, 0x41: 0xAD, 0x42: 0xBE, 0x43: 0xEF}
        res = execute_plan(plan, w, pc=0x1000, reg_init=reg_init, mem_init=mem_init)
        self.assertEqual(res.writes, {1: 11, 2: 31, 3: 124, 5: 248})
        self.assertEqual(
            [res.memory[a] for a in (0x40, 0x41, 0x42, 0x43)], [0, 0, 0, 0x7C]
        )
        self.assertEqual(res.next_pc, 0x1018)
        self.assertFalse(res.pcnext)

    def test_small_dynamic_value_field(self):
        bbw = parse_bbw(str(SMALL_BBW))
        plan = compile_file(bbw)[0]
        pat = bbw.patterns[0]
        w = encode_extension_word(pat, value_overrides={0: 5})
        self.assertEqual(w & 0xFFFF, 5)
        res = execute_plan(plan, w, pc=0x1000, reg_init={1: 10, 2: 20, 4: 0x40})
        self.assertEqual(res.writes, {1: 15, 2: 35, 3: 140, 5: 280})

    def test_patts_return_exact(self):
        bbw = parse_bbw(str(PATS_BBW))
        plans = compile_file(bbw)
        pat = bbw.patterns[0]
        w = encode_extension_word(pat)
        # Return address 0x200 stored at sp+0x10 (big-endian word).
        mem_init = {
            0x110: 0x00,
            0x111: 0x00,
            0x112: 0x02,
            0x113: 0x00,
        }
        res = execute_plan(plans[0], w, pc=0x1000, reg_init={29: 0x100, 31: 0}, mem_init=mem_init)
        self.assertEqual(res.writes, {29: 0x118, 31: 0x200})
        self.assertEqual(res.next_pc, 0x200)
        self.assertTrue(res.pcnext)

    def test_patts_ull_div(self):
        bbw = parse_bbw(str(PATS_BBW))
        plan = compile_file(bbw)[1]
        w = encode_extension_word(bbw.patterns[1])
        res = execute_plan(plan, w, pc=0x1000, reg_init={i: (i * 0x11) & 0xFFFFFFFF for i in range(32)})
        # Branch is at offset 40: beq r0,r3,0x40 -> target pc+0x40=0x1040.
        self.assertTrue(res.pcnext)
        self.assertEqual(res.next_pc, 0x1040)
        self.assertEqual(res.steps, 12)

    def test_patts_draw_self_loop(self):
        bbw = parse_bbw(str(PATS_BBW))
        plan = compile_file(bbw)[2]
        w = encode_extension_word(bbw.patterns[2])
        reg_init = {i: 0 for i in range(32)}
        reg_init.update(
            {
                7: 0x00050000,  # canonical r1
                6: 0x40,        # canonical r3 source table
                5: 0x80,        # canonical r4 palette table
                3: 5,           # canonical r6 counter
                8: 2,           # canonical r8 limit
                4: 0x100,       # canonical r7 destination
                9: 1,           # canonical r9 destination stride
                10: 0x30000,    # canonical r5 r1 stride
                2: 0,
            }
        )
        mem_init = {i: 0 for i in range(128)}
        mem_init[0x45] = 7
        mem_init[0x87] = 0xAB
        res = execute_plan(plan, w, pc=0x1000, reg_init=reg_init, mem_init=mem_init, max_steps=1000)
        self.assertFalse(res.pcnext)
        self.assertEqual(res.next_pc, 0x102C)
        self.assertEqual(res.steps, 33)  # 3 loop iterations x 11 instructions
        self.assertEqual(res.memory[0x100], 0xAB)
        self.assertEqual(res.writes[3], 2)  # counter reached limit
        self.assertEqual(res.writes[4], 0x103)

    def test_mips_decoder_coverage(self):
        # Spot check key MIPS-I subset mnemonics used by m2v-ng.
        cases = {
            0x00010840: "sll",
            0x00021FC2: "srl",
            0x0026182B: "sltu",
            0x10030005: "beq",
            0x14C8FFF6: "bne",
            0x8C220010: "lw",
            0x90420000: "lbu",
            0xA0E20000: "sb",
            0x24C6FFFF: "addiu",
            0x3042007F: "andi",
        }
        for word, name in cases.items():
            self.assertEqual(decode(word).mnemonic, name)


class TestEmitAndCli(unittest.TestCase):
    def test_cli_patts_and_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "patts.v"
            manifest_path = Path(td) / "patts.json"
            cp = run_cli(
                ["-v", str(PATS_BBW), "-o", str(out), "--manifest", str(manifest_path)]
            )
            self.assertEqual(cp.returncode, 0, cp.stderr)
            self.assertTrue(out.exists())
            text = out.read_text()
            self.assertIn("module ext_id(", text)
            self.assertIn("module extension0(", text)
            manifest = json.loads(manifest_path.read_text())
            self.assertEqual(manifest["status"], "ok")
            self.assertEqual(manifest["module"], "ext_id")
            self.assertEqual(manifest["wrapper"], "extension0")
            self.assertEqual([p["status"] for p in manifest["patterns"]], ["supported"] * 3)
            self.assertEqual([p["name"] for p in manifest["patterns"]], ["return", "__ull_div", "R_DrawColumnLoop_c"])
            for entry in manifest["patterns"]:
                self.assertEqual(entry["schedule"]["scheduler"], "sequential")
                self.assertEqual(len(entry["schedule"]["entries"]), len(entry["instructions"]))

    def test_cli_default_output_and_custom_modules(self):
        with tempfile.TemporaryDirectory() as td:
            bbw = Path(td) / "small.bbw"
            bbw.write_text(SMALL_BBW.read_text())
            cp = run_cli([str(bbw), "--module", "my_ext", "--no-wrapper", "--no-manifest"], cwd=td)
            self.assertEqual(cp.returncode, 0, cp.stderr)
            out = Path(td) / "a.v"
            self.assertTrue(out.exists())
            text = out.read_text()
            self.assertIn("module my_ext(", text)
            self.assertNotIn("module extension0(", text)

    def test_cli_skip_unsupported(self):
        def swap(x):
            return int.from_bytes((x & 0xFFFFFFFF).to_bytes(4, "big"), "little")

        word = (0x22 << 26) | (1 << 21) | (2 << 16)
        bad = f"""[bbname bad]
MIPSBE
[encoding]
[r1=r0+1;r2=r0+2]b26.6:c010101;b21.5:r1;b16.5:r2;
[code 4]
{swap(word):x}
[disasm]
lwl r2,0(r1)
[registers 3]
0,1,2
"""
        with tempfile.TemporaryDirectory() as td:
            bbw = Path(td) / "mixed.bbw"
            bbw.write_text(SMALL_BBW.read_text() + "\n" + bad)
            out = Path(td) / "mixed.v"
            man = Path(td) / "mixed.json"
            cp = run_cli(
                [str(bbw), "-o", str(out), "--manifest", str(man), "--skip-unsupported"]
            )
            self.assertEqual(cp.returncode, 0, cp.stderr)
            self.assertTrue(out.exists())
            manifest = json.loads(man.read_text())
            statuses = {p["name"]: p["status"] for p in manifest["patterns"]}
            self.assertEqual(statuses["small_straight"], "supported")
            self.assertEqual(statuses["bad"], "unsupported")

    @unittest.skipUnless(shutil.which("verilator"), "verilator not installed")
    def test_verilator_lint(self):
        with tempfile.TemporaryDirectory() as td:
            for bbw_path in (SMALL_BBW, PATS_BBW):
                out = Path(td) / (bbw_path.stem + ".v")
                cp = run_cli([str(bbw_path), "-o", str(out), "--no-manifest"])
                self.assertEqual(cp.returncode, 0, cp.stderr)
                lint = subprocess.run(
                    ["verilator", "--lint-only", str(out)],
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(lint.returncode, 0, lint.stdout + lint.stderr)

    @unittest.skipUnless(shutil.which("yosys"), "yosys not installed")
    def test_yosys_check(self):
        with tempfile.TemporaryDirectory() as td:
            for bbw_path in (SMALL_BBW, PATS_BBW):
                out = Path(td) / (bbw_path.stem + ".v")
                cp = run_cli([str(bbw_path), "-o", str(out), "--no-manifest"])
                self.assertEqual(cp.returncode, 0, cp.stderr)
                y = subprocess.run(
                    [
                        "yosys",
                        "-q",
                        "-p",
                        f"read_verilog {out}; hierarchy -check; proc; check",
                    ],
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(y.returncode, 0, y.stdout + y.stderr)


@unittest.skipUnless(
    shutil.which("iverilog") and shutil.which("vvp") and run_case is not None,
    "iverilog/vvp not installed",
)
class TestVerilogDifferential(unittest.TestCase):
    def _emit(self, bbw_path, td):
        out = Path(td) / (bbw_path.stem + ".v")
        cp = run_cli([str(bbw_path), "-o", str(out), "--no-manifest"])
        self.assertEqual(cp.returncode, 0, cp.stderr)
        return str(out)

    def test_small_straight_hw_vs_golden(self):
        bbw = parse_bbw(str(SMALL_BBW))
        plan = compile_file(bbw)[0]
        pat = bbw.patterns[0]
        with tempfile.TemporaryDirectory() as td:
            v = self._emit(SMALL_BBW, td)
            for vi, vo in enumerate((None, {0: 7})):
                w = encode_extension_word(pat, value_overrides=vo)
                reg_init = {1: 10 + vi, 2: 20, 4: 0x40, 7: 0x9999}
                mem_init = {0x40: 0xDE, 0x41: 0xAD, 0x42: 0xBE, 0x43: 0xEF}
                compare_hw_golden(
                    self,
                    plan,
                    v,
                    w,
                    pc=0x1000,
                    reg_init=reg_init,
                    mem_init=mem_init,
                    watch=[0x40, 0x41, 0x42, 0x43],
                )

    def test_patts_return_hw_vs_golden(self):
        bbw = parse_bbw(str(PATS_BBW))
        plan = compile_file(bbw)[0]
        w = encode_extension_word(bbw.patterns[0])
        mem_init = {0x110: 0, 0x111: 0, 0x112: 2, 0x113: 0}
        with tempfile.TemporaryDirectory() as td:
            v = self._emit(PATS_BBW, td)
            compare_hw_golden(
                self,
                plan,
                v,
                w,
                pc=0x1000,
                reg_init={29: 0x100, 31: 0},
                mem_init=mem_init,
                watch=[0x110, 0x111, 0x112, 0x113],
            )

    def test_patts_div_hw_vs_golden(self):
        bbw = parse_bbw(str(PATS_BBW))
        plan = compile_file(bbw)[1]
        w = encode_extension_word(bbw.patterns[1])
        random.seed(12345)
        with tempfile.TemporaryDirectory() as td:
            v = self._emit(PATS_BBW, td)
            for _ in range(2):
                reg_init = {i: random.getrandbits(32) for i in range(32)}
                compare_hw_golden(self, plan, v, w, pc=0x1000, reg_init=reg_init)

    def test_patts_draw_loop_hw_vs_golden(self):
        bbw = parse_bbw(str(PATS_BBW))
        plan = compile_file(bbw)[2]
        w = encode_extension_word(bbw.patterns[2])
        reg_init = {i: 0 for i in range(32)}
        reg_init.update(
            {
                7: 0x00050000,
                6: 0x40,
                5: 0x80,
                3: 5,
                8: 2,
                4: 0x100,
                9: 1,
                10: 0x30000,
                2: 0,
            }
        )
        mem_init = {i: 0 for i in range(128)}
        mem_init[0x45] = 7
        mem_init[0x87] = 0xAB
        with tempfile.TemporaryDirectory() as td:
            v = self._emit(PATS_BBW, td)
            compare_hw_golden(
                self,
                plan,
                v,
                w,
                pc=0x1000,
                reg_init=reg_init,
                mem_init=mem_init,
                watch=[0x100, 0x101, 0x102, 0x103],
            )


if __name__ == "__main__":
    unittest.main()
