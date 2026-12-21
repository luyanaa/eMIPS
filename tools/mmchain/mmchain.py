#!/usr/bin/env python3
"""mmchain: rebuild the eMIPS bare-metal test programs with modern MIPS GNU tools.

The repository's original Win32 scripts (tb/compile4.cmd, tb/c_compile4.cmd)
targeted an old mips-elf GCC 4.2/binutils 2.17 SDK.  This driver reproduces the
same flow using a modern big-endian Linux-targeted cross toolchain such as
mips-linux-gnu-gcc-14, while keeping tb/ and eMIPS_Sources/ untouched.

Key compatibility fixes applied automatically:
  * Windows-style `#include <mips\\ml40x.h>` paths are normalized in a staged
    copy of the sources.
  * Legacy CP0 register aliases (`$cp0_status`, `mfc0 ...,$s0`) are converted to
    numeric CP0 fields accepted by binutils 2.44+.
  * The old `-gstabs` option is replaced with `-gdwarf-2`.
  * The original linker script's `elf32-bigmips` output format name is updated
    to modern binutils' `elf32-tradbigmips`.
  * Old-C pointer/integer warnings are downgraded (the test sources predate
    strict GCC 14 diagnostics).
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
TB = ROOT / "tb"
INCLUDE = Path(__file__).resolve().parent / "include"
DEFAULT_OUT = ROOT / "sim" / "build" / "mmchain"

# Tests listed in tb/mkall.bat, plus a few other bare-metal test sources present
# in tb/ that are useful for smoke testing.
ASM_TESTS = ["t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8", "t9", "ta", "tb",
             "techo", "tint"]
C_TESTS = ["ctimer", "ctint", "neg1", "jf", "pload", "pload_noint", "pmt",
           "snake", "tdiv", "tdiv2", "tdown", "tflash", "tgpio", "thfs",
           "thfs1", "thfs2", "tprintf", "treset", "tsb", "tsysace",
           "tthreads", "tth1", "tusart", "tusart1"]
MIXED_TESTS = {
    "ext_test": "ext_test_s",
    "mmldiv64_test2": "mmldiv64_test_s",
    "treturn": "treturn_s",
    "debug_extension_test": "debug_extension_test_s",
    "loadreturn": "loadreturn_s",
    "llsc_test": "llsc_test_s",
    "tefpga_cfu": "tefpga_cfu_s",
    "pload_sim": "extensionfunctions_s",
    "pload_sw": "extensionfunctions_s",
}
EXTRA_C_TESTS = ["mneg", "shift"]
ALL_TESTS = ASM_TESTS + C_TESTS + list(MIXED_TESTS) + EXTRA_C_TESTS
BOOT_TESTS = ["bram2"]

CP0_REG_NAMES = {
    "$zero": 0, "$at": 1, "$v0": 2, "$v1": 3, "$a0": 4, "$a1": 5,
    "$a2": 6, "$a3": 7, "$t0": 8, "$t1": 9, "$t2": 10, "$t3": 11,
    "$t4": 12, "$t5": 13, "$t6": 14, "$t7": 15, "$s0": 16, "$s1": 17,
    "$s2": 18, "$s3": 19, "$s4": 20, "$s5": 21, "$s6": 22, "$s7": 23,
    "$t8": 24, "$t9": 25, "$k0": 26, "$k1": 27, "$gp": 28, "$sp": 29,
    "$fp": 30, "$s8": 30, "$ra": 31,
    "$cp0_status": 12, "$cp0_cause": 13, "$cp0_epc": 14,
}

C_WARNING_FLAGS = [
    "-Wno-error=int-conversion",
    "-Wno-error=incompatible-pointer-types",
    "-Wno-error=implicit-function-declaration",
    "-Wno-error=implicit-int",
    "-Wno-error=return-type",
    "-Wno-error=int-to-pointer-cast",
    "-Wno-error=pointer-to-int-cast",
    "-Wno-error=declaration-after-statement",
    "-Wno-error=builtin-declaration-mismatch",
]


def run(cmd, cwd=ROOT, capture=False, check=True):
    cp = subprocess.run(
        [str(x) for x in cmd],
        cwd=str(cwd),
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
    )
    if check and cp.returncode != 0:
        raise RuntimeError(
            f"command failed ({cp.returncode}): {' '.join(map(str, cmd))}\n"
            + ((cp.stdout or "") + (cp.stderr or ""))
        )
    return cp


class Toolchain:
    def __init__(self, cc: str | None = None):
        candidates = [
            cc,
            os.environ.get("MMCHAIN_CC"),
            "mips-linux-gnu-gcc-14",
            "mips-linux-gnu-gcc",
            "gcc-mips-linux-gnu",
        ]
        self.cc = None
        for cand in candidates:
            if cand and shutil.which(cand):
                self.cc = shutil.which(cand)
                break
        if not self.cc:
            raise RuntimeError(
                "no MIPS cross compiler found (tried mips-linux-gnu-gcc-14, "
                "mips-linux-gnu-gcc, gcc-mips-linux-gnu); set MMCHAIN_CC"
            )
        self.as_ = self._prog("as")
        self.ld = self._prog("ld")
        self.objcopy = self._prog("objcopy")
        self.objdump = self._prog("objdump")
        self.libgcc = run([self.cc, "-print-libgcc-file-name"],
                          capture=True).stdout.strip()
        self.defines = self._probe_defines()

    def _prog(self, name: str) -> str:
        out = run([self.cc, f"-print-prog-name={name}"], capture=True).stdout.strip()
        if out and Path(out).exists():
            return out
        # fallback to sibling prefix
        base = Path(self.cc).name
        prefix = base.rsplit("-gcc", 1)[0]
        cand = shutil.which(f"{prefix}-{name}")
        if not cand:
            raise RuntimeError(f"could not locate MIPS {name}")
        return cand

    def _probe_defines(self) -> list[str]:
        cp = run([self.cc, "-dM", "-E", "-x", "c", "-"], capture=True, check=False)
        defines = set(cp.stdout.split())
        extra = []
        # Old MIPS GCC exposed bare `mips`; mmldiv64_test2.c branches on it.
        if "mips" not in {d.split("=", 1)[0] for d in defines}:
            extra.append("-Dmips=1")
        return extra

    def version(self) -> str:
        return run([self.cc, "--version"], capture=True).stdout.splitlines()[0]


def stage_sources(stage: Path) -> None:
    stage.mkdir(parents=True, exist_ok=True)
    for ext in ("*.c", "*.h", "*.s"):
        for src in TB.glob(ext):
            if src.name.startswith("win_"):
                continue
            data = src.read_bytes().decode("utf-8", "replace")
            data = data.replace("<mips\\ml40x.h>", "<mips/ml40x.h>")
            data = data.replace("<mips\\mips_asm.h>", "<mips/mips_asm.h>")
            if src.name == "print.s":
                # GCC 14 emits larger -O0 stack frames than the old SDK
                # (mmldiv64_test2's main frame is ~520 B).  Expand the staged
                # stack reservation so it cannot spill into .text/rodata.
                data = data.replace(".space 512", ".space 4096")
            (stage / src.name).write_text(data)


def rewrite_asm_pp(text: str) -> str:
    # Replace symbolic CP0 operands of mfc0/mtc0 with numeric register fields.
    out_lines = []
    c0_re = re.compile(r"^(\s*)(mfc0|mtc0)\b(.*)$", re.I)
    for line in text.splitlines():
        m = c0_re.match(line)
        if m:
            indent, op, rest = m.groups()
            # preserve trailing comment if any
            code, sep, comment = rest.partition("#")
            toks = [t for t in code.split(",")]
            if len(toks) >= 2:
                reg = toks[1].strip().lower()
                if reg in CP0_REG_NAMES:
                    toks[1] = toks[1].replace(toks[1].strip(), f"${CP0_REG_NAMES[reg]}")
                line = indent + op + ",".join(toks) + (sep + comment if sep else "")
        else:
            # Global substitutions occur only in cp0 aliases; avoid touching
            # normal general registers.
            for old, num in (("$cp0_status", "$12"), ("$cp0_cause", "$13"),
                             ("$cp0_epc", "$14")):
                if old in line:
                    line = line.replace(old, num)
        out_lines.append(line)
    return "\n".join(out_lines) + "\n"


BOOT_SRC = TB / "Software" / "BramLoader" / "bram2.s"
BOOT_LINKER_TEMPLATE = """\
OUTPUT_FORMAT("elf32-tradbigmips")
OUTPUT_ARCH(mips)
ENTRY(start)
SECTIONS
{
  . = 0;
  .text : { *(.text) *(.text.*) }
  /DISCARD/ : { *(.MIPS.abiflags) *(.reginfo) *(.comment) *(.pdr) *(.gnu.attributes) }
}
"""


def prepare_linker_script(dst: Path) -> None:
    src = TB / "Software" / "emips.x"
    text = src.read_text()
    text = text.replace('"elf32-bigmips"', '"elf32-tradbigmips"')
    text = text.replace('"elf32-littlemips"', '"elf32-tradlittlemips"')
    dst.write_text(text)


def stage_boot_source(stage: Path) -> Path:
    data = BOOT_SRC.read_bytes().decode("utf-8", "replace")
    data = data.replace("<mips\\ml40x.h>", "<mips/ml40x.h>")
    data = data.replace("<mips\\mips_asm.h>", "<mips/mips_asm.h>")
    dst = stage / BOOT_SRC.name
    dst.write_text(data)
    return dst


def build_bootloader(tc: Toolchain, stage: Path, build: Path, out_dir: Path,
                     *, verbose: bool = False) -> tuple[Path, Path, Path]:
    src = stage_boot_source(stage)
    obj = build / "bram2.o"
    preprocess_and_assemble(tc, src, stage, obj, verbose=verbose)
    linker = out_dir / "bram2.x"
    linker.write_text(BOOT_LINKER_TEMPLATE)
    elf = build / "bram2.elf"
    raw = build / "bram2.bin"
    run([tc.ld, "-T", linker, "-estart", "-d", "-o", elf, obj], capture=True)
    run([tc.objcopy, "-O", "binary", elf, raw], capture=True)
    data = raw.read_bytes()
    if len(data) != 128 * 4:
        raise RuntimeError(f"bootloader image size is {len(data)} bytes, expected 512")
    # The BRAM stores words byte-swapped so big-endian CPU words read back in
    # order (original BramLoader/bin2coe `swap` convention, sim/models/bram2.hex).
    hex_path = out_dir / "bram2.hex"
    lines = []
    for i in range(0, len(data), 4):
        lines.append("%08x" % int.from_bytes(data[i:i + 4], "little"))
    hex_path.write_text("\n".join(lines) + "\n")
    return elf, raw, hex_path


def preprocess_and_assemble(tc: Toolchain, staged_s: Path, stage: Path,
                            out_obj: Path, *, mips_flag: str = "mips2",
                            verbose: bool = False) -> None:
    pp_ref = out_obj.with_suffix(".pp")
    cp = run([
        tc.cc, "-E", "-x", "c",
        f"-I{INCLUDE}", f"-I{stage}",
        staged_s, "-o", pp_ref,
    ], capture=True)
    rewritten = rewrite_asm_pp(pp_ref.read_text(errors="replace"))
    pp_ref.write_text(rewritten)
    cmd = [
        tc.as_, f"-{mips_flag}", "-g", "-G", "0", "--trap",
        "-o", out_obj, pp_ref,
    ]
    cp = run(cmd, capture=True)
    if verbose and (cp.stderr or "").strip():
        sys.stderr.write(cp.stderr)
    if not verbose:
        try:
            pp_ref.unlink()
        except OSError:
            pass


def compile_c(tc: Toolchain, staged_c: Path, stage: Path, out_obj: Path,
              *, verbose: bool = False) -> None:
    cmd = [
        tc.cc,
        "-march=mips2", "-mabi=32",
        "-mno-abicalls", "-fno-pic", "-fno-pie",
        "-fno-builtin", "-fno-common", "-G0",
        "-ffreestanding", "-nostdlib",
        "-fno-asynchronous-unwind-tables", "-fno-unwind-tables",
        "-fno-stack-protector", "-fno-strict-aliasing",
        "-gdwarf-2",
        *tc.defines,
        *C_WARNING_FLAGS,
        f"-I{INCLUDE}", f"-I{stage}",
        "-c", staged_c, "-o", out_obj,
    ]
    cp = run(cmd, capture=True)
    if verbose and (cp.stderr or "").strip():
        sys.stderr.write(cp.stderr)


def link_and_objcopy(tc: Toolchain, objects: list[Path], linker_script: Path,
                     out_elf: Path, out_bin: Path, *, verbose: bool = False) -> None:
    # -d / -O / -S mirror the legacy command line; modern ld accepts them but
    # we keep the useful script/entry options and suppress RWX diagnostics.
    cmd = [
        tc.ld,
        "-T", linker_script,
        "-Ttext", "80000000",
        "-estart",
        "-d",
        "-o", out_elf,
        *objects,
    ]
    cp = run(cmd, capture=True)
    if verbose and (cp.stderr or "").strip():
        sys.stderr.write(cp.stderr)
    run([tc.objcopy, "-O", "binary", out_elf, out_bin], capture=True)


def build_test(tc: Toolchain, name: str, stage: Path, build: Path,
               print_obj: Path, linker: Path, *, verbose: bool = False) -> tuple[Path, Path]:
    objs: list[Path] = []
    if name in ASM_TESTS:
        src = stage / f"{name}.s"
        if not src.exists():
            raise RuntimeError(f"missing source {src}")
        obj = build / f"{name}.o"
        preprocess_and_assemble(tc, src, stage, obj,
                                mips_flag=("mips4" if name == "t5" else "mips2"),
                                verbose=verbose)
        objs.append(obj)
    elif name in MIXED_TESTS:
        src = stage / f"{name}.c"
        aux_name = MIXED_TESTS[name]
        aux = stage / f"{aux_name}.s"
        if not src.exists() or not aux.exists():
            raise RuntimeError(f"missing mixed sources for {name}")
        cobj = build / f"{name}.o"
        aobj = build / f"{aux_name}.o"
        compile_c(tc, src, stage, cobj, verbose=verbose)
        preprocess_and_assemble(tc, aux, stage, aobj, verbose=verbose)
        objs.extend([print_obj, cobj, aobj])
    elif name in C_TESTS or name in EXTRA_C_TESTS:
        src = stage / f"{name}.c"
        if not src.exists():
            raise RuntimeError(f"missing source {src}")
        obj = build / f"{name}.o"
        compile_c(tc, src, stage, obj, verbose=verbose)
        objs.extend([print_obj, obj])
    else:
        raise RuntimeError(f"unknown test {name}")

    out_elf = build / f"{name}.elf"
    out_bin = build / f"{name}.bin"
    link_and_objcopy(tc, objs, linker, out_elf, out_bin, verbose=verbose)
    return out_elf, out_bin


def build_print(tc: Toolchain, stage: Path, build: Path, *,
                verbose: bool = False) -> Path:
    obj = build / "print.o"
    preprocess_and_assemble(tc, stage / "print.s", stage, obj, verbose=verbose)
    return obj


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("tests", nargs="*", help="test name(s) to build")
    ap.add_argument("--all", action="store_true", help="build all canonical tests")
    ap.add_argument("--list", action="store_true", help="list known test names")
    ap.add_argument("--cc", help="cross compiler command (default auto)")
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    ap.add_argument("--stage-dir", default=None,
                    help="directory for normalized source copies (default temp under out-dir)")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)

    if args.list:
        print(f"assembly ({len(ASM_TESTS)}): " + " ".join(ASM_TESTS))
        print(f"C ({len(C_TESTS)}): " + " ".join(C_TESTS))
        print(f"mixed ({len(MIXED_TESTS)}): " + " ".join(MIXED_TESTS))
        print(f"boot ({len(BOOT_TESTS)}): " + " ".join(BOOT_TESTS))
        return 0

    tests = list(args.tests)
    if args.all:
        tests = ALL_TESTS + BOOT_TESTS
    if not tests:
        ap.print_usage(sys.stderr)
        return 2

    try:
        tc = Toolchain(args.cc)
        print(f"mmchain: compiler={tc.cc} ({tc.version()})")
        print(f"mmchain: assembler={tc.as_}")
        print(f"mmchain: linker={tc.ld}")
        out_dir = Path(args.out_dir).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        stage = Path(args.stage_dir).resolve() if args.stage_dir else (out_dir / "src")
        stage_sources(stage)
        linker = out_dir / "emips_tradbigmips.x"
        prepare_linker_script(linker)
        build = out_dir / "obj"
        build.mkdir(parents=True, exist_ok=True)
        print_obj = None
        if any(t not in BOOT_TESTS for t in tests):
            print_obj = build_print(tc, stage, build, verbose=args.verbose)
    except (RuntimeError, OSError) as e:
        print(f"mmchain: {e}", file=sys.stderr)
        return 2

    failures = 0
    for name in tests:
        try:
            if name in BOOT_TESTS:
                elf, raw, hexp = build_bootloader(tc, stage, build, out_dir,
                                                 verbose=args.verbose)
                try:
                    shown = hexp.relative_to(ROOT)
                except ValueError:
                    shown = hexp
                print(f"OK   {name}: {shown} ({raw.stat().st_size // 4} words)")
                continue
            elf, raw = build_test(tc, name, stage, build, print_obj, linker,
                                  verbose=args.verbose)
            try:
                shown = raw.relative_to(ROOT)
            except ValueError:
                shown = raw
            print(f"OK   {name}: {shown} ({raw.stat().st_size} bytes)")
        except (RuntimeError, OSError) as e:
            failures += 1
            print(f"FAIL {name}: {e}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
