"""Cross-tool integration tests for bbtools-ng and m2v-ng.

Run from the repository root:
    python3 -m pytest -q tests/integration

The full Phase B Verilator smoke test is separate and opt-in:
    RUN_ECP5_SMOKE=1 python3 -m pytest -q tests/integration/test_toolchain_pipeline.py
or directly:
    bash tests/integration/run_m2v_ecp5_smoke.sh
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
BBTOOLS = TOOLS / "bbtools"
INTEG = Path(__file__).resolve().parent
PATS_BBW = ROOT / "tb" / "bbtools" / "patts.bbw"
ECP5_EXT = ROOT / "rtl" / "ecp5" / "ext" / "extension0_noext.v"

sys.path.insert(0, str(BBTOOLS))
from bbtools.bbw import BbwFile  # noqa: E402


def run(cmd, *, cwd=ROOT, env=None, timeout=120):
    full_env = dict(os.environ)
    full_env["PYTHONPATH"] = str(TOOLS) + os.pathsep + full_env.get("PYTHONPATH", "")
    if env:
        full_env.update(env)
    return subprocess.run(
        [str(c) for c in cmd],
        cwd=str(cwd),
        env=full_env,
        text=True,
        capture_output=True,
        timeout=timeout,
    )


def parse_ports(text: str):
    no_comments = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    no_comments = re.sub(r"//.*", "", no_comments)
    ports = []
    for direction, width, name in re.findall(
        r"\b(input|output)\b(?:\s*\[(\d+):0\])?\s+(\w+)", no_comments
    ):
        ports.append((name, direction, int(width) + 1 if width else 1))
    return ports


class ToolchainPipelineTests(unittest.TestCase):
    def test_bbmatch_skeleton_to_m2v_and_lint(self):
        bbw = BbwFile.load(str(PATS_BBW))
        lint = shutil.which("verilator")
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            for i, pat in enumerate(bbw.patterns):
                raw = td / f"p{i}.bin"
                raw.write_bytes(pat.code_bytes())
                bbs = td / f"p{i}.bbs"
                r = run([BBTOOLS / "bbfind", "-b", bbs, "-T", "0", raw])
                self.assertEqual(r.returncode, 0, r.stderr)
                r = run([BBTOOLS / "bbmatch", "-c", "ignore", bbs])
                self.assertEqual(r.returncode, 0, r.stderr)
                skel = td / f"p{i}.bbw"
                skel.write_text(r.stdout)
                out = td / f"p{i}.v"
                r = run(
                    [sys.executable, "-m", "m2v", skel, "-o", out,
                     "--manifest", td / f"p{i}.json"],
                    timeout=120,
                )
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertTrue(out.exists())
                text = out.read_text()
                self.assertIn("module ext_id(", text)
                self.assertIn("module extension0(", text)
                if lint:
                    r = run([lint, "--lint-only", out], timeout=120)
                    self.assertEqual(r.returncode, 0, r.stderr)

    def test_dynamic_rewrite_uses_candidate_bindings(self):
        # Same block structure as patts return, but 0x20/0x28 stack frame.
        candidate = b"".join(w.to_bytes(4, "big") for w in (
            0x8FBF0020,  # lw $ra,0x20($sp)
            0x03E00008,  # jr $ra
            0x27BD0028,  # addiu $sp,$sp,0x28
        ))
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            src = td / "in.bin"
            dst = td / "out.bin"
            src.write_bytes(candidate)
            r = run([BBTOOLS / "bbfind", "-m", PATS_BBW, src, dst])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("Will rewrite 1 matching basic blocks", r.stdout)
            patched = dst.read_bytes()
            self.assertEqual(patched[:4], (0x7FBF0028).to_bytes(4, "big"))
            self.assertEqual(patched[4:], b"\x00" * 8)

    def test_generated_wrapper_matches_ecp5_extension_slot(self):
        out = None
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            out = td / "patts.v"
            r = run([sys.executable, "-m", "m2v", PATS_BBW, "-o", out])
            self.assertEqual(r.returncode, 0, r.stderr)
            gen_text = out.read_text()
        m = re.search(r"\bmodule extension0\s*\((.*?)\);", gen_text, re.S)
        self.assertIsNotNone(m)
        gen_ports = parse_ports(m.group(1))
        ecp5_ports = parse_ports(ECP5_EXT.read_text())
        self.assertEqual(gen_ports, ecp5_ports)
        self.assertEqual(len(gen_ports), 68)
        self.assertIn(("ACK", "output", 1), gen_ports)
        self.assertIn(("RDREG4DATA", "input", 32), gen_ports)
        self.assertIn(("REGWRITE1", "output", 1), gen_ports)

    @unittest.skipUnless(
        os.environ.get("RUN_ECP5_SMOKE") == "1",
        "set RUN_ECP5_SMOKE=1 to run the full ECP5 Verilator smoke test",
    )
    def test_ecp5_generated_extension_smoke(self):
        r = run(
            ["bash", INTEG / "run_m2v_ecp5_smoke.sh"],
            timeout=600,
        )
        self.assertEqual(r.returncode, 0, r.stdout + "\n" + r.stderr)
        self.assertIn("PASS: branch", r.stdout)
        self.assertIn("PASS: mem_fall", r.stdout)


if __name__ == "__main__":
    unittest.main()
