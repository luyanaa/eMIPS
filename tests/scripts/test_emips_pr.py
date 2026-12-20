"""Tests for scripts/emips_pr.py, the modernized legacy ISE PR-flow driver."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "emips_pr.py"

sys.path.insert(0, str(ROOT / "scripts"))
import emips_pr  # noqa: E402


def q(value) -> str:
    return shlex.quote(str(value))


def run_pr(*args, env=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *[str(a) for a in args]],
        cwd=str(ROOT),
        env=env,
        text=True,
        capture_output=True,
    )


def common_args(t: Path):
    """Explicit paths under a temporary dir for deterministic dry-runs."""
    return (
        "--ucf", t / "mips_fp.ucf",
        "--synthesis-dir", t / "Synth",
        "--nmc-dir", t / "NMC",
        "--work-dir", t / "work",
    )


FAKE_ISE_STUB = """#!/usr/bin/env bash
set -e
name="$(basename "$0")"
printf '%s|%s|%s\\n' "$name" "$PWD" "$*" >> "$FAKE_TOOL_LOG"
case "$name" in
  ngdbuild) printf 'ngd:%s\\n' "$*" > MIPSPL_FPGA3.ngd ;;
  map) printf 'ncd-map\\n' > MIPSPL_FPGA3.ncd ;;
  par)
    last=""
    for arg in "$@"; do last="$arg"; done
    printf 'routed:%s\\n' "$last" > "$last"
    ;;
  PR_ASSEMBLE)
    printf 'assembled\\n' > "${2%.ncd}.full.bit"
    ;;
esac
"""


class EmipsPrTests(unittest.TestCase):
    def test_extension_table_inventory(self):
        """The modern table must retain the original 7 names and routed tags."""
        expected = {
            "eBug_hw_watch_2": "EBUGHWW2",
            "eBug_hw_watch_8": "EBUGHWW8",
            "load_return": "LR",
            "mmldiv64": "MMLDIV64",
            "noext": "NOEXT",
            "timer": "TIMER",
            "usart": "USART",
        }
        self.assertEqual(
            {ext.name: ext.tag for ext in emips_pr.EXTENSIONS},
            expected,
        )

    def test_list(self):
        r = run_pr("list")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("MIPSPL_FPGA3_BASE_ROUTED.ncd", r.stdout)
        self.assertIn("eMIPS_PR_Top.bat", r.stdout)
        self.assertIn("eMIPS_PR_TISA.bat", r.stdout)
        for ext in emips_pr.EXTENSIONS:
            self.assertIn(ext.name, r.stdout)
            self.assertIn(ext.routed_ncd, r.stdout)
            self.assertIn(ext.legacy_build_script, r.stdout)
            self.assertIn(ext.legacy_merge_script, r.stdout)

    def test_dry_run_top_and_base(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            args = common_args(t)
            ucf, synth, nmc, work = t / "mips_fp.ucf", t / "Synth", t / "NMC", t / "work"

            r = run_pr(*args, "top", "--dry-run")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(
                f"(cd {q(work / 'Top')} && ngdbuild -uc {q(ucf)} -sd {q(nmc)} "
                f"-modular initial {q(synth / 'Top' / 'MIPSPL_FPGA3.ngc')})",
                r.stdout,
            )
            self.assertFalse(work.exists(), "dry-run must not create work dirs")

            r = run_pr(*args, "base", "--dry-run")
            self.assertEqual(r.returncode, 0, r.stderr)
            cwd = q(work / "TISA")
            self.assertIn(
                f"(cd {cwd} && ngdbuild -uc {q(ucf)} -sd {q(nmc)} "
                f"-sd {q(synth / 'TISA')} -modular initial "
                f"{q(synth / 'Top' / 'MIPSPL_FPGA3.ngc')})",
                r.stdout,
            )
            self.assertIn(
                f"(cd {cwd} && map -uc {q(ucf)} -ol high -pr b -timing "
                f"-xe c MIPSPL_FPGA3.ngd)",
                r.stdout,
            )
            self.assertIn(
                f"(cd {cwd} && par -w -uc {q(ucf)} -ol high -pl high -rl high "
                f"-xe c MIPSPL_FPGA3.ncd MIPSPL_FPGA3_BASE_ROUTED.ncd)",
                r.stdout,
            )
            self.assertFalse(work.exists(), "dry-run must not create work dirs")

    def test_dry_run_extension_and_merge(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            args = common_args(t)
            ucf, synth, nmc, work = t / "mips_fp.ucf", t / "Synth", t / "NMC", t / "work"
            extdir = work / "Extension0" / "usart"
            static_used = work / "TISA" / "static.used"

            r = run_pr(*args, "ext", "usart", "--dry-run")
            self.assertEqual(r.returncode, 0, r.stderr)
            cwd = q(extdir)
            self.assertIn(
                f"(cd {cwd} && cp {q(static_used)} {q(extdir / 'arcs.exclude')})",
                r.stdout,
            )
            self.assertIn(
                f"(cd {cwd} && ngdbuild -uc {q(ucf)} -sd {q(nmc)} "
                f"-sd {q(synth / 'Extension0' / 'usart')} -modular module "
                f"-active extension0 {q(synth / 'Top' / 'MIPSPL_FPGA3.ngc')})",
                r.stdout,
            )
            self.assertIn(
                f"(cd {cwd} && par -w -uc {q(ucf)} -ol high -pl high -rl high "
                f"-xe c MIPSPL_FPGA3.ncd MIPSPL_FPGA3_EXT0_USART_ROUTED.ncd)",
                r.stdout,
            )

            r = run_pr(*args, "merge", "usart", "--dry-run")
            self.assertEqual(r.returncode, 0, r.stderr)
            base_ncd = work / "TISA" / "MIPSPL_FPGA3_BASE_ROUTED.ncd"
            ext_ncd = "MIPSPL_FPGA3_EXT0_USART_ROUTED.ncd"
            self.assertIn(
                f"(cd {cwd} && cp {q(base_ncd)} "
                f"{q(extdir / 'MIPSPL_FPGA3_BASE_ROUTED.ncd')})",
                r.stdout,
            )
            self.assertIn(
                f"(cd {cwd} && PR_VERIFYDESIGN MIPSPL_FPGA3_BASE_ROUTED.ncd {ext_ncd})",
                r.stdout,
            )
            self.assertIn(
                f"(cd {cwd} && PR_ASSEMBLE MIPSPL_FPGA3_BASE_ROUTED.ncd {ext_ncd})",
                r.stdout,
            )

    def test_dry_run_all_extensions(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            r = run_pr(*common_args(t), "ext", "all", "--dry-run")
            self.assertEqual(r.returncode, 0, r.stderr)
            for ext in emips_pr.EXTENSIONS:
                self.assertIn(f"# ext {ext.name}:", r.stdout)
                self.assertIn(ext.routed_ncd, r.stdout)

    def test_execution_with_fake_ise_tools(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            ucf = t / "mips_fp.ucf"
            ucf.write_text("NET x LOC = y;\n")
            synth = t / "Synth"
            (synth / "Top").mkdir(parents=True)
            (synth / "Top" / "MIPSPL_FPGA3.ngc").write_text("top\n")
            (synth / "TISA").mkdir()
            (synth / "Extension0" / "timer").mkdir(parents=True)
            nmc = t / "NMC"
            nmc.mkdir()
            work = t / "work"
            static_used = work / "TISA" / "static.used"
            static_used.parent.mkdir(parents=True)
            static_used.write_text("static-arcs\n")

            fake_bin = t / "bin"
            fake_bin.mkdir()
            for tool in ("ngdbuild", "map", "par", "PR_VERIFYDESIGN", "PR_ASSEMBLE"):
                stub = fake_bin / tool
                stub.write_text(FAKE_ISE_STUB)
                stub.chmod(0o755)
            log = t / "tools.log"
            env = os.environ.copy()
            env["PATH"] = f"{fake_bin}{os.pathsep}{env.get('PATH', '')}"
            env["FAKE_TOOL_LOG"] = str(log)

            args = common_args(t)
            for step_args in (
                ("top",),
                ("base",),
                ("ext", "timer"),
                ("merge", "timer"),
            ):
                r = run_pr(*args, *step_args, env=env)
                self.assertEqual(r.returncode, 0, r.stdout + "\n" + r.stderr)

            extdir = work / "Extension0" / "timer"
            self.assertTrue((work / "Top" / "MIPSPL_FPGA3.ngd").exists())
            self.assertTrue((work / "TISA" / "MIPSPL_FPGA3_BASE_ROUTED.ncd").exists())
            self.assertEqual((extdir / "arcs.exclude").read_text(), "static-arcs\n")
            ext_ncd = extdir / "MIPSPL_FPGA3_EXT0_TIMER_ROUTED.ncd"
            self.assertTrue(ext_ncd.exists())
            self.assertTrue((extdir / "MIPSPL_FPGA3_BASE_ROUTED.ncd").exists())
            self.assertEqual(
                (extdir / "MIPSPL_FPGA3_BASE_ROUTED.ncd").read_text(),
                (work / "TISA" / "MIPSPL_FPGA3_BASE_ROUTED.ncd").read_text(),
            )
            self.assertTrue((extdir / "MIPSPL_FPGA3_EXT0_TIMER_ROUTED.full.bit").exists())

            lines = log.read_text().splitlines()
            self.assertIn(
                f"PR_VERIFYDESIGN|{extdir}|"
                "MIPSPL_FPGA3_BASE_ROUTED.ncd MIPSPL_FPGA3_EXT0_TIMER_ROUTED.ncd",
                lines,
            )
            self.assertIn(
                f"PR_ASSEMBLE|{extdir}|"
                "MIPSPL_FPGA3_BASE_ROUTED.ncd MIPSPL_FPGA3_EXT0_TIMER_ROUTED.ncd",
                lines,
            )
            self.assertTrue(
                any(
                    line.startswith(f"ngdbuild|{work / 'Top'}|")
                    for line in lines
                )
            )
            self.assertTrue(
                any(
                    line.startswith(f"par|{work / 'TISA'}|")
                    for line in lines
                )
            )

    def test_missing_inputs_reported(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            r = run_pr(*common_args(t), "base")
            self.assertEqual(r.returncode, 1)
            self.assertIn("missing input(s):", r.stderr)
            self.assertIn(str(t / "mips_fp.ucf"), r.stderr)
            self.assertFalse((t / "work").exists())

    def test_unknown_extension_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            r = run_pr(*common_args(Path(td)), "ext", "nope", "--dry-run")
            self.assertEqual(r.returncode, 2)
            self.assertIn("unknown extension 'nope'", r.stderr)

    def test_missing_name_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            r = run_pr(*common_args(Path(td)), "merge", "--dry-run")
            self.assertEqual(r.returncode, 2)
            self.assertIn("requires an extension name", r.stderr)


if __name__ == "__main__":
    unittest.main()
