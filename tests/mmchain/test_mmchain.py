"""Focused tests for tools/mmchain (skipped if a MIPS cross compiler is absent)."""

from __future__ import annotations

import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MMCHAIN = ROOT / "tools" / "mmchain" / "mmchain"
CANDIDATES = ("mips-linux-gnu-gcc-14", "mips-linux-gnu-gcc", "gcc-mips-linux-gnu")


def compiler_available() -> bool:
    return any(shutil.which(c) for c in CANDIDATES)


class MmchainTests(unittest.TestCase):
    def run_mm(self, *args, timeout=180):
        return subprocess.run(
            [str(MMCHAIN), *map(str, args)],
            cwd=str(ROOT),
            text=True,
            capture_output=True,
            timeout=timeout,
        )

    def test_list(self):
        r = self.run_mm("--list")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("tprintf", r.stdout)
        self.assertIn("mmldiv64_test2", r.stdout)
        self.assertIn("t1", r.stdout)
        self.assertIn("bram2", r.stdout)

    @unittest.skipUnless(compiler_available(), "mips-linux-gnu-gcc-14 not installed")
    def test_build_assembly_c_and_mixed(self):
        with tempfile.TemporaryDirectory() as td:
            r = self.run_mm("--out-dir", td, "t1", "tdiv", "treturn", "bram2")
            self.assertEqual(r.returncode, 0, r.stdout + "\n" + r.stderr)
            for name in ("t1", "tdiv", "treturn"):
                elf = Path(td) / "obj" / f"{name}.elf"
                raw = Path(td) / "obj" / f"{name}.bin"
                self.assertTrue(elf.exists(), name)
                self.assertTrue(raw.exists(), name)
                self.assertGreater(raw.stat().st_size, 100)
                eh = elf.read_bytes()[:20]
                self.assertEqual(eh[:4], b"\x7fELF")
                self.assertEqual(eh[4], 1)   # ELF32
                self.assertEqual(eh[5], 2)   # MSB
                self.assertEqual(struct.unpack(">H", eh[18:20])[0], 8)  # EM_MIPS
            # t1 is a pure assembly fixture: 26 words, first lw s0,0x4c(zero).
            t1 = (Path(td) / "obj" / "t1.bin").read_bytes()
            self.assertEqual(len(t1), 104)
            self.assertEqual(t1[:4], bytes.fromhex("8c10004c"))
            # C test starts with print.s startup (lui sp,0x8000).
            self.assertEqual(
                (Path(td) / "obj" / "tdiv.bin").read_bytes()[:4],
                bytes.fromhex("3c1d8000"),
            )
            # Bootloader: 128 swapped words, bootloader's first word.
            boot_bin = (Path(td) / "obj" / "bram2.bin").read_bytes()
            self.assertEqual(len(boot_bin), 512)
            hex_lines = (Path(td) / "bram2.hex").read_text().splitlines()
            self.assertEqual(len(hex_lines), 128)
            self.assertEqual(hex_lines[0], "07001104")

    @unittest.skipUnless(compiler_available(), "mips-linux-gnu-gcc-14 not installed")
    def test_reproducible_builds(self):
        with tempfile.TemporaryDirectory() as td1, tempfile.TemporaryDirectory() as td2:
            for td in (td1, td2):
                r = self.run_mm("--out-dir", td, "t1", "tdiv", "bram2")
                self.assertEqual(r.returncode, 0, r.stdout + "\n" + r.stderr)
            for rel in ("obj/t1.bin", "obj/tdiv.bin", "bram2.hex"):
                self.assertEqual(
                    (Path(td1) / rel).read_bytes(),
                    (Path(td2) / rel).read_bytes(),
                    rel,
                )

    @unittest.skipUnless(compiler_available(), "mips-linux-gnu-gcc-14 not installed")
    def test_strict_modern_toolchain_accepts_legacy_include_paths(self):
        with tempfile.TemporaryDirectory() as td:
            r = self.run_mm("--out-dir", td, "tprintf")
            self.assertEqual(r.returncode, 0, r.stdout + "\n" + r.stderr)
            # The staged source should have normalized the Windows include.
            staged = (Path(td) / "src" / "tprintf.c").read_text()
            self.assertIn("<mips/ml40x.h>", staged)
            self.assertNotIn("<mips\\ml40x.h>", staged)


if __name__ == "__main__":
    unittest.main()
