# m2v-ng

Clean-room Python replacement for the original `m2v.exe` (BBW pattern -> synthesizable
eMIPS extension).  Standard library only; optional external tools are used only by tests
(`verilator`, `yosys`, `iverilog`).

## Usage

```sh
# zero-install wrapper
tools/m2v/m2v [-v] input.bbw [-o output.v] [options]

# or as a package module
PYTHONPATH=tools python -m m2v [-v] input.bbw [-o output.v] [options]
```

Compatibility positional form is also accepted: `python -m m2v input.bbw [output.v]`
(default output `a.v`).

Useful options:

* `-o/--output-file PATH` – Verilog output path (default `a.v`).
* `--module NAME` – core module name (default `ext_id`).
* `--wrapper-name NAME` – extension0-compatible wrapper name (default `extension0`).
* `--no-wrapper` – emit only the core module.
* `--scheduler NAME` – micro-op scheduler (default `sequential`; see `sched.py`).
* `--manifest PATH` – JSON manifest/report path (default `<output>.manifest.json`).
* `--no-manifest` – do not write the manifest.
* `--skip-unsupported` – compile supported patterns and report skipped ones instead of failing.

A failed run returns non-zero and prints a readable error naming the pattern, instruction
offset and unsupported mnemonic.  The manifest always records declared output ports,
per-pattern support status, decoded instructions, register read/write groups and the
scheduled micro-op cycles.

## Generated hardware

The emitted file contains:

1. Core module (`ext_id` by default) with the exact canonical extension interface from
   `eMIPS_Sources/Extensions/black_box/extension0_black_box.v` (4 read ports
   `RDREG1..4`/`RDREG1DATA..4DATA`, 2 direct write ports with `REGWRITE1/2`, `WRDATA1/2`,
   write register numbers multiplexed on `RDREG1/2`, memory request bus, handshake).
2. An `extension0` wrapper instantiating the core with the same port names.

Handshake implementation (matches the reference mmldiv/load_return interface behavior):

* `RI` is active-low recognition (`0` = recognized), driven from the registered decode of
  `INSTR` independently of `EN`, default `1` in reset/idle.
* `EN` is treated as a level: the idle FSM accepts a recognized instruction once, lowers
  `DNE_OUT`, raises `ACK`, then waits for `GR` before staging read addresses.
* The four read ports are held stable until the conservative read wait expires after
  `GR` (`REG_READ_WAIT_STATES = 6` count increments) before samples are latched.
* Architectural writes are staged with one-cycle `REGWRITE1/2` strobes only when
  `GR && REGRDY && ~REGFULL`; write register numbers are presented on `RDREG1/2` during
  the strobe.  Completion waits for `GR && REGEMPTY && EXTNOP_MA`.
* `ACK` is lowered on the `PCLK` rising-edge phase (`pclkcnt == 2'b01`) after `DNE_OUT`
  goes high; the FSM re-arms after `EN` drops.
* `EXCEXT` aborts the FSM to idle and deasserts write/PCNEXT strobes.
* `REMA = REWB = 0`: all results use direct register writes.  `PI = 0`, `fspecial = 0`.
* `EXTADD` supplies `PC + block_bytes` (`JMPADD`) while `en_r` is high and the branch target
  when `PCNEXT` is active.  Straight-line blocks leave `PCNEXT = 0`; conditional/indirect
  branch exits to outside the block pulse `PCNEXT` using the same `PCLK` falling/rising
  edge protocol as the reference extensions.  Internal branch targets are executed by
  looping the FSM inside the block (this is how `R_DrawColumnLoop_c` runs).

## Supported MIPS-I subset

* R-type ALU: `addu/subu/add/sub/and/or/xor/nor/slt/sltu`, `sll/srl/sra`,
  `sllv/srlv/srav`, `jr/jalr`, `mfhi/mflo/mthi/mtlo`, `mult/multu/div/divu`.
* I-type ALU: `addiu/addi/slti/sltiu/andi/ori/xori/lui`.
* Memory: `lw/lb/lbu/lh/lhu`, `sw/sb/sh` (big-endian byte lanes).
* Control flow: `beq/bne/blez/bgtz`, regimm `bltz/bgez/bltzal/bgezal`,
  `j/jal`, plus MIPS branch delay slots.  Static branch targets inside the block become
  internal FSM loops; targets outside the block use `PCNEXT` with an absolute target.
* No-op (`nop` / `sll r0,r0,0`).

## BBW encoding handling

`[code]` words are byte-swapped for `MIPSBE` as documented by BBTools.  `[registers N]`
maps canonical block register indices `r0..rN-1` to physical MIPS register numbers.
`[values N]` entries `{offset,type,address}` map a byte offset in the block to a value
index; `address` is parsed as hexadecimal (`{%d,%d,%x}` in BBW).  `[valuess N]` is accepted
as a compatibility alias for `[values N]`.

Encoding fields `bPOS.WIDTH:(c|r|v)VALUE` are decoded from the extension instruction word
(`INSTR` sampled when enabled), and affine preconditions (`rA=rB+K`, `vA=vB+K`) derive
unencoded variables from encoded fields.  Variables with no encoded anchor use the concrete
pattern value from `[registers]`/`[values]` as a constant.  Relational preconditions
(`<`, `>`, `!`) are recorded as match-time constraints; `values.type` is reported in the
manifest but does not alter instruction semantics.

## Unsupported instructions / limitations

The compiler fails cleanly (readable `CompileError`, non-zero CLI exit) for unsupported
instructions rather than emitting incorrect hardware.  Unsupported MIPS-I/MIPS-II+
constructs include: `lwl/lwr/swl/swr`, `ll/sc` and other atomic/coprocessor opcodes,
`syscall/break`, `beql/bnel` and other branch-likely/branch-and-link `jalx` forms,
`mfc0/mtc0` and coprocessor moves, `clz/clo` (SPECIAL2), and compound FPU/DSP opcodes.
Additional documented limitations:

* `add/addi/sub` overflow exceptions/traps are not modeled (results wrap modulo 2^32);
  `addu/addiu/subu` semantics are exact.
* Division by zero returns 0 for both HI and LO (no trap side effects).  `HI/LO` are local
  to one block execution and start at 0 (they are not read from or written to the main
  pipeline's HI/LO storage).
* Memory transactions are big-endian aligned-word reads on `MDATA_IN` and lane-positioned
  words on `MDATA_OUT` with `BLS_OUT`/`HLS_OUT`; unaligned `lwl/lwr/swl/swr` are not
  supported.  Peripheral/interrupt/lock/MA-stage re-entry (`REMA`/`REWB`) are not modeled.
* Patterns with identical fixed encoding bits are selected by priority (first pattern);
  there is no runtime matching of relational preconditions.
* The sequential scheduler is conservative (one micro-op per cycle, all register reads
  staged before execution and all writes after execution).  A different scheduler can be
  registered in `sched.py` without changing the emitter.

## Tests

```sh
PYTHONPATH=tools python3 -m unittest discover -s tests/m2v -v
```

The suite covers BBW parsing (including `patts.bbw` and the `[valuess]` spelling), symbolic
encoding/precondition resolution, golden MIPS execution for all three `patts.bbw` blocks and
a small arithmetic/load/store pattern, clean unsupported-instruction errors, CLI options and
manifest output, `verilator --lint-only` / `yosys` checks when installed, and an
`iverilog` differential smoke test of the generated Verilog against the Python golden model.

An end-to-end Phase B integration smoke test (bbtools patch -> m2v extension ->
MIPSPL_ECP5 Verilator program run) is maintained under `tests/integration/`:

```sh
python3 -m pytest -q tests/integration
bash tests/integration/run_m2v_ecp5_smoke.sh
```

The smoke covers a register-only block with an external `jr` (`PCNEXT`) exit and a
load/add/store block with fall-through, both patched into raw MIPS images by
`bbtools-ng` and executed on the real Phase B top in Verilator.

## Modern MIPS GCC rebuild helper (`tools/mmchain`)

`tools/mmchain/mmchain --all` rebuilds the bare-metal `tb/` images with
`mips-linux-gnu-gcc-14` (tested with GCC 14.2 + binutils 2.44) into
`sim/build/mmchain/obj/`. It stages normalized sources, supplies clean-room
`mips_asm.h`/`ml40x.h` headers, and adapts CP0 aliases, `-gstabs`, the linker
script format name and the small stack reservation for modern `-O0` frames.
All 48 targets (47 tests + the `bram2` boot image) compile/link; rebuilt
`tdiv`, `tprintf`, `neg1` and `mmldiv64_test2` were run in the Phase B top
under Verilator and passed.  The repository ships no prebuilt images; the
simulation scripts auto-build them with mmchain on demand.
