# eMIPS clean-room toolchain port: `bbtools-ng` and `m2v-ng`

This milestone replaces the closed Win32 basic-block tools and MIPS-to-Verilog
compiler with Python implementations while keeping `eMIPS_Sources/` read-only
and preserving the Microsoft Shared Source License 1.0 headers/attribution.

## `tools/bbtools` (`bbtools-ng`)

Zero-install Python package and executable wrappers:

`bbfind`, `bbdump`, `bbmatch`, `bbsort`, `bbselect`, `bbcat`, `bbmerge`,
`bbuniq`, `bbrewrite`, `bbsprof`.

- MIPS-I big-endian decoder/disassembler and ELF32-MSB loader (plus raw image
  mapping), delay-slot-aware CFG/basic-block discovery, and layout-preserving
  patch serialization.
- BBW parser/serializer is byte-exact on `tb/bbtools/patts.bbw`, including
  `[valuess]`, byte-swapped `[code]` words, `[encoding]` fields/preconditions,
  first-use `[registers]` ordering, and `{%d,%d,%x}` `[values]` entries.
- Structural matching canonicalizes candidate register tables, masks/binds
  `[values]` low-16-bit immediates, evaluates preconditions, and encodes
  extension fields from the matched candidate bindings.
- `bbfind -m` / `bbrewrite` replace a matched whole CFG block with the encoded
  extension instruction and NOP fill, preserving block length and file layout.
- `bbsprof` adds dynamic counts from text profiles to the selected blocks'
  `DRep` fields; `bbsort`/`bbselect` consume those counts.

The closed Win32 BBS binary layout is undocumented, so this implementation uses
a documented, versioned `BBSNG1` format (magic/version/arch/offsets, 40-byte
block records with Offset/Size/Hash[4]/SRep/DRep/LAddr/code offset, metadata,
and embedded block code).  It is self-consistent and round-trip safe, but not
claimed to be byte-identical to original `.bbs` files.

## `tools/m2v` (`m2v-ng`)

Zero-install CLI: `tools/m2v/m2v [-v] input.bbw [-o output.v]` (also
`PYTHONPATH=tools python3 -m m2v ...`).

- Parses the BBW dialect and lowers a MIPS-I subset to a multi-cycle eMIPS
  extension FSM.  Supported instructions include R/I ALU, shifts, multiply/
  divide, `lw/lb/lbu/lh/lhu/sw/sb/sh`, branches/jumps/delay slots, and
  `mfhi/mflo/mthi/mtlo`; unsupported instructions fail with a readable error.
- Emits a core module (`ext_id`) and an `extension0`-compatible wrapper whose
  68-port interface matches `rtl/ecp5/ext/extension0_noext.v` exactly.
- Implements the TISA handshake: active-low registered `RI`, level `EN`,
  ACK-before-GR sequencing, conservative read wait (`REG_READ_WAIT_STATES = 6`),
  direct one-cycle `REGWRITE1/2` writeback, `GR && REGEMPTY && EXTNOP_MA`
  completion drain, PCLK-edge `PCNEXT` branch exit, PCLK-edge ACK release,
  `EXCEXT` abort, and `EXTADD` fall-through/redirect addressing.  `REMA`/`REWB`
  are tied low; results use direct register writes.
- Includes a deterministic sequential scheduler behind a scheduler registry,
  a Python golden interpreter, and a Verilog differential harness.  OR-Tools
  CP-SAT is not required in this environment; a CP-SAT scheduler can be added
  behind the same interface later.
- Emits a JSON manifest/report of patterns, decoded instructions, register read/
  write groups, micro-op scheduling, and skipped unsupported patterns.

## Validation performed

- `python3 -m pytest -q tests/bbtools tests/m2v tests/integration tests/mmchain tests/scripts`
  from a clean tree -> **74 passed, 1 skipped** (the skipped test is the
  opt-in full ECP5 smoke).
- `bash tests/integration/run_m2v_ecp5_smoke.sh` -> **PASS**:
  - `branch`: `bbtools-ng` patches a raw MIPS image's register-only block;
    `m2v-ng` generates the extension; the generated extension runs inside the
    real `MIPSPL_ECP5` top under Verilator, reads `$a0/$a1`, writes `$v0`
    (`100 + 23 = 123`), and redirects via `PCNEXT` to `$ra`; the program prints
    `TEST PASSED SUCCESSFULLY`.
  - `mem_fall`: generated extension performs `lw`, `addiu`, `sw`, takes a
    not-taken conditional branch and falls through via `EXTADD`; the program
    checks `$v0` and memory contain `17` and prints
    `TEST PASSED SUCCESSFULLY`.
- Generated Verilog for `patts.bbw` and fixtures passes `verilator --lint-only`
  and `yosys -p 'read_verilog ...; hierarchy -check; proc; check'`.
- Existing Phase B regressions re-run unchanged:
  - `FAST_DELAY=1 bash sim/run_ecp5_sim.sh tprintf 300` -> PASS.
  - `EXT=mmldiv64 FAST_DELAY=1 FAST_REPEATS=1 FAST_TESTS=1 bash sim/run_ecp5_sim.sh mmldiv64_test2 500`
    -> PASS, `Errors = 00000000`.
- `sim/run_ecp5_sim.sh` and `sim/run_ecp5.sh` now accept
  `EXT=generated EXT_V=/path/to/m2v_output.v`; the full ECP5 Verilator run of a
  generated extension is covered by the smoke script above.

## Modern MIPS GCC 14 rebuild (`tools/mmchain`)

`tools/mmchain` rebuilds the standalone bare-metal `tb/` tests with the
installed `mips-linux-gnu-gcc-14` 14.2.0 and binutils 2.44 (note: the generic
`mips-linux-gnu-gcc` alias is not installed; the driver auto-detects the `-14`
binary).  It uses clean-room recreated `mips_asm.h` / `ml40x.h` headers under
`tools/mmchain/include/mips/` and stages modified copies of the `tb/` sources
under `sim/build/mmchain/src/` without touching the originals.

- `--all` builds 48 targets: the 47 bare-metal tests (the 40 from `mkall.bat`
  plus 7 extras) plus the `bram2` bootloader image, all cleanly.
- Pure assembly `t1`–`tb` and `techo` rebuild **byte-identically** to the
  precompiled golden `.bin` files (compared before those files were removed;
  see the cleanup section below).  `tint` has only GNU-as pseudo-instruction
  encoding differences at the same size.  `bram2.hex` is byte-identical to
  the original boot ROM contents; evidence from its disassembly also corrected
  the reconstructed `ml40x.h` constants (`PMCPC_USART`/`SW1_BOOT_FROM_FLASH`
  are bit 0, and the SRAM/FLASH base/size register offsets are
  `0x0000`/`0x0004`).
- Rebuilt images executed in the Phase B `MIPSPL_ECP5` top under Verilator:
  `tdiv`, `tprintf`, `neg1`, and `mmldiv64_test2` (with `EXT=mmldiv64`)
  all report `TEST PASSED SUCCESSFULLY`; `mmldiv64_test2` reports
  `Errors = 00000000`.
- Compatibility fixes in the build driver: POSIX normalization of
  `<mips\\ml40x.h>` includes, numeric CP0 register operands, `-gstabs` ->
  `-gdwarf-2`, `elf32-bigmips` -> `elf32-tradbigmips`, relaxed legacy C
  pointer diagnostics, and a staged `print.s` stack reservation of 4096 B
  (needed because GCC 14 `-O0` frames exceed the old 512 B area).
- Remaining limitations: the reconstructed legacy peripheral header fields
  (System ACE/watchdog/flash details) are compile-compatible approximations
  unless the original SDK header is recovered; Windows-only `win_*.c` sources
  and MMLite RTOS image compilation remain outside this bare-metal rebuild.

## Modernized PR-flow scripts (`scripts/`)

The 16 Windows ISE 8.2i `.bat` files originally shipped in
`eMIPS_Sources/Scripts/` were replaced by the cross-platform
`scripts/emips_pr.py` at the repository root (stdlib-only Python 3; see
`scripts/README.md`), and the legacy `eMIPS_Sources/Scripts/` directory was
removed from the working tree (the original scripts remain available in the
initial git commit):

- `list`, `top`, `base`, `ext <name>|all`, `merge <name>|all` cover all 16
  originals (`eMIPS_PR_Top.bat`, `eMIPS_PR_TISA.bat`, seven
  `eMIPS_PR_Extension0_<name>.bat` builds and their `_merge.bat` scripts).
- Preserves the original `ngdbuild`/`map`/`par`/`PR_VERIFYDESIGN`/
  `PR_ASSEMBLE` argument order and artifact names (`MIPSPL_FPGA3_BASE_ROUTED.ncd`,
  `MIPSPL_FPGA3_EXT0_<TAG>_ROUTED.ncd`), but resolves paths from the repo root
  or CLI options, validates inputs and tools before running, writes only under
  `--work-dir` (default `build/pr/`, gitignored), and supports `--dry-run`.
- The legacy ISE synthesis tree (`Synthesis/`), PR bus-macro NMC dir and base
  `static.used` are not distributed; the current open-source board flow is the
  static ECP5 flow (`sim/run_ecp5.sh`, `EXT=noext|mmldiv64|generated`), which
  has no runtime partial reconfiguration.
- `tests/scripts/test_emips_pr.py` covers the extension inventory, dry-run
  plans, error handling and execution with fake ISE tools.

## Microsoft-binary removal (final cleanup)

The repository no longer contains or depends on any Microsoft binaries.  All
173 binary files were archived outside the repo at
`~/emips-ms-archive/emips-ms-binaries-20261220.tar.gz` (with a `SHA256SUMS.txt`
manifest) and then deleted:

- `bbtools/` — the closed Win32 `bbfind`/`m2v` executables and `bbs.dll`/
  `bbw.dll` (superseded by `bbtools-ng`/`m2v-ng`).
- `eMIPS_Configurations/` — prebuilt ML401 bitstreams and SystemACE images.
- `eMIPS_Sources/Simulation/*.dll` — Win32 VPI DLLs.
- `tb/` — prebuilt `.bin`/`.rel.bin`/extensionless ELF test images,
  `Ml.bin`, `Mlfs.flp`, `tzk.cob`, Win32 host utilities and `bram2.coe`.
  `tb/` is now source-only (C/asm sources, scripts, docs and
  `tb/bbtools/patts.bbw`).

In addition, the legacy `eMIPS_Sources/Scripts/` batch directory was removed
once `scripts/emips_pr.py` replaced it (see the previous section; the original
`.bat` files remain available in the initial git commit).  The
`Microsoft eMIPS.pdf` manual was moved out of the repository to
`~/emips-ms-archive/Microsoft eMIPS.pdf`.

Before deletion, the original tools were exercised under Wine and compared
with the Python replacements; findings (including a partial decode of the
original `.bbs` format and the fundamentally different `bbfind -m` insertion
semantics) are recorded in `docs/wine_oracle_report.md`, reproducible with
`tests/bbtools/run_wine_oracle.sh` against the archive.

Reproducibility after cleanup:

- Nothing is committed that mmchain cannot rebuild: `sim/ensure_test_bin.sh`
  auto-builds missing/stale test images and `sim/ensure_boot_hex.sh`
  regenerates `sim/models/bram2.hex`; both are wired into every simulation
  script and into `host_uart_boot.py`.
- From a clean tree (no `sim/build/`, no `bram2.hex`):
  `python3 -m pytest -q tests/bbtools tests/m2v tests/integration tests/mmchain tests/scripts`
  -> **74 passed, 1 skipped**, and
  `FAST_DELAY=1 bash sim/run_ecp5_sim.sh tdiv 60` auto-builds its image and
  prints `TEST PASSED SUCCESSFULLY`.
- `tests/mmchain` includes a reproducibility test: two independent builds of
  the same targets are byte-identical.

## Remaining limitations

- Original `.bbs` byte compatibility is deliberately not implemented (the
  format is now partially decoded in `docs/wine_oracle_report.md` should it
  ever be wanted), and original `-c` canonicalization/instruction-sort flags
  (`bbfind -c[n]`, `-C`, `-z`, `-P`) remain no-op metadata behavior.
- `bbtools-ng` matching covers structural register renaming, low-16-bit value
  substitution, affine/relational preconditions, and dynamic encoding, but not
  the original opaque MD5 layered hash scheme.  `bbfind -T` shifts image base,
  sections and symbols consistently but does not relocate branch/jump
  instructions themselves.
- `m2v-ng` does not model overflow traps, coprocessor/syscall/unaligned
  load-store instructions, pipeline `REMA`/`REWB` re-entry, peripheral
  interrupts, or globally shared HI/LO state; `HI/LO` are per-block locals.
- The original `mmldiv64` static wrapper/bitstream paths are untouched and
  still pass; no claim is made that `patts.bbw`'s one-loop-iteration
  `__ull_div` pattern implements the full hand-written `mmldiv64` extension.
