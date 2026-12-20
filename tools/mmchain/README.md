# mmchain — modern MIPS GNU toolchain rebuild driver

`tools/mmchain` rebuilds the repository's bare-metal `tb/` test images without
the missing Win32 MMLite SDK, using a modern big-endian MIPS GNU toolchain.
It is the **only** source of test images in this repository: the original
prebuilt `tb/*.bin`/ELF files were removed (archived outside the repo, see
`tools/bbtools/README.md`), and the simulation scripts auto-build missing or
stale images via `sim/ensure_test_bin.sh`.  It never edits `tb/` or
`eMIPS_Sources/`; all normalized sources and objects go under the output
directory (default `sim/build/mmchain/`).

## Tested toolchain

The driver was validated with Debian's cross packages:

- `mips-linux-gnu-gcc-14` / `mips-linux-gnu-gcc-14` **14.2.0** (`mips-linux-gnu`
  target, big endian, MIPS32/II)
- `mips-linux-gnu-as`, `mips-linux-gnu-ld`, `mips-linux-gnu-objcopy` **2.44**
- No Linux libc/startup files are used: tests are linked `-nostdlib` against
  `tb/print.s` using the repository's `tb/Software/emips.x` linker script.
- On this host the generic `mips-linux-gnu-gcc` alias is absent; the driver
  auto-detects `mips-linux-gnu-gcc-14`.  Use `--cc` or `MMCHAIN_CC` for a
  different command/toolchain.

## Usage

```sh
tools/mmchain/mmchain --list
tools/mmchain/mmchain tprintf
tools/mmchain/mmchain --out-dir sim/build/mmchain --all
tools/mmchain/mmchain -v treturn
```

Outputs per requested test:

- `sim/build/mmchain/obj/<test>.elf` — ELF32 MSB MIPS executable
- `sim/build/mmchain/obj/<test>.bin` — flat binary loaded at `0x80000000`
  (directly accepted by `sim/run_ecp5_sim.sh` via `TEST_BIN=...`)

The special `bram2` target rebuilds the bootloader BRAM image
(`tb/Software/BramLoader/bram2.s`, linked at base 0 with a minimal script):

- `sim/build/mmchain/obj/bram2.elf` / `obj/bram2.bin` — bootloader image
- `sim/build/mmchain/bram2.hex` — 128 byte-swapped little-endian words,
  byte-identical to the original prebuilt boot ROM contents; copied to
  `sim/models/bram2.hex` by `sim/ensure_boot_hex.sh` for the Verilog
  testbenches.

Example run with the Phase B top:

```sh
FAST_DELAY=1 TEST_BIN=$PWD/sim/build/mmchain/obj/tprintf.bin \
    bash sim/run_ecp5_sim.sh mm_tprintf 300
EXT=mmldiv64 FAST_DELAY=1 FAST_REPEATS=1 FAST_TESTS=1 \
    TEST_BIN=$PWD/sim/build/mmchain/obj/mmldiv64_test2.bin \
    bash sim/run_ecp5_sim.sh mm_mmldiv64_test2 500
```

## Compatibility shims applied to the staged copy

- `<mips\ml40x.h>` / `<mips\mips_asm.h>` Windows include paths are normalized to
  POSIX paths in the staged copies.
- Legacy MIPS CP0 register aliases (`$cp0_status`, `$cp0_cause`, `$cp0_epc`,
  and `mfc0/mtc0 ...,$s0` in the extension helper assembly) are rewritten to
  numeric CP0 fields (`$12`, `$13`, `$14`, `$16`) because binutils 2.44 no
  longer accepts those symbolic names.
- The old SDK's `-gstabs` is replaced by `-gdwarf-2`; debug sections are not
  included in the flat `.bin` images.
- The linker script's old output format names `elf32-bigmips` /
  `elf32-littlemips` are mapped to modern binutils' `elf32-tradbigmips` /
  `elf32-tradlittlemips`.
- GCC 14's stricter C diagnostics for legacy pointer/integer conversions are
  downgraded with `-Wno-error=...`; `-fno-builtin -fno-common -G0 -march=mips2
  -mno-abicalls -fno-pic -ffreestanding -nostdlib` mirror the original bare-metal
  intent (without the old unsupported `-fPIC`/ABI assumptions).
- Modern `-O0` frames are larger than the old SDK's: the staged copy of
  `tb/print.s` expands its stack reservation from 512 to 4096 bytes so frames
  such as `mmldiv64_test2` main (520 B) cannot overwrite `.text` rodata.
- `mips_asm.h` / `ml40x.h` are clean-room reconstructed headers under
  `tools/mmchain/include/mips/`: assembler entry/export/DCD/label macros, the
  ML401 peripheral windows and bit fields derived from the RTL, and the C
  peripheral/PMT structs.  Main controller layouts match the RTL/test binaries;
  legacy System Ace/watchdog/flash detail fields are compile-compatible and the
  original SDK header remains the preferred source if it becomes available.

## Validation status in this environment

- `--all` builds 48 targets: the 47 bare-metal tests (the 40 tests in
  `tb/mkall.bat` plus 7 additional `tb/` C/mixed tests) plus the `bram2`
  bootloader image, all compiling and linking cleanly with
  `mips-linux-gnu-gcc-14`.
- The original prebuilt images were compared before removal: pure assembly
  images `t1`–`tb` and `techo` rebuilt byte-identically to the precompiled
  `tb/*.bin` golden files, and `bram2.hex` is byte-identical to the original
  boot ROM contents.  `tint` is the same size with only GNU-as
  pseudo-instruction encoding differences (`move`/`or` vs `addu`).  Builds
  are reproducible: two independent output trees are byte-identical
  (covered by `tests/mmchain`).
- Rebuilt images verified in the Phase B `MIPSPL_ECP5` Verilator testbench:
  `tdiv`, `tprintf`, `neg1`, and `mmldiv64_test2` (with `EXT=mmldiv64`) all
  print `TEST PASSED SUCCESSFULLY`; `mmldiv64_test2` reports
  `Errors = 00000000`.
- Header/peripheral-only tests (`pmt`, `ctimer`) produce the expected register
  dumps in the same simulation, though their long UART logs exceed short
  smoke-test timeouts.
- Windows host-only sources (`tb/win_*.c`) are intentionally not part of the
  bare-metal build list.  MMLite RTOS image compilation (route A) remains a
  separate task; this driver covers the standalone `tb/` tests plus the boot
  image.
