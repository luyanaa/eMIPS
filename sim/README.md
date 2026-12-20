# Open-source bring-up proof-of-concept for eMIPS v1.1

This directory contains the simulation/synthesis shims and Phase A testbench
used to verify that the raw v1.1 RTL can be brought up with open-source tools.

## Contents

- `models/blockram_br.v` — behavioral model of the missing CoreGen `blockram_br`
  (128×32), initialized from `models/bram2.hex`.  The hex is generated on
  demand from `tb/Software/BramLoader/bram2.s` by mmchain (`bram2` target;
  byte-identical to the original prebuilt boot ROM) via `ensure_boot_hex.sh`;
  it is not committed.
- `models/fifo_ICE_fixed.v` — replacement for `eMIPS_Sources/TISA/fifo_ICE.v`
  (module `fifo`, used by `registerfile4` for extension register-write buffering).
  Besides fixing the two out-of-range literals (`4'hff`, `5'hff` -> `4'hf`,
  `5'h1f`), it implements standard asymmetric 84->42 FIFO semantics expected by
  `registerfile4`: each write stores `din[83:42]` then `din[41:0]`, reads pop
  with a registered `dout`, and `empty/full` reflect occupancy.  The original
  `fifo_ICE.v` combinational `dout`/pointer logic returned the wrong word and
  skipped entries when the extension wrote through the write buffer.
- `models/pll_sim.v` — simulation-only `pll` stand-in for the ecppll-generated
  EHXPLLL wrapper; all derived clocks follow `clkin` and `locked=1` (the ECP5
  system testbench drives `clk25` at 100 MHz for fast RTL regression).
- `models/sram_bridge_wrap.v` — replaces the external ZBT SRAM path
  (`sram_bridge` + `sram_interface`) with either:
  - `rtl/mem/sram_macro_wrap.v` — ASIC SRAM macro wrapper + behavioral macro;
  - `rtl/mem/bram_wrap.v` — FPGA block-RAM wrapper (verified `DP16KD` inference
    on ECP5).
- `tb/tb_boot.v` — minimal bootloader smoke test (BRAM only).
- `tb/tb_mem_wrap.v` — self-checking unit test for both SRAM wrappers.
- `tb/tb_phase_a.v` — Phase A system test: bootloader → UART download protocol
  → SRAM → program runs and talks over USART.
- `tb/tb_prog_run.v` — runs a preloaded program with a 1-word UART bootstrap
  (bootloader initializes USART/PMT) and scans TX for
  `TEST PASSED SUCCESSFULLY`.
- `tb/tb_ecp5_prog.v` — same program runner against the Phase B
  `MIPSPL_ECP5` board top (ULX3S pin wrapper, flattened extension bus,
  64 KB BRAM SRAM window, 50/10 MHz PLL replaced by `pll_sim.v` in sim).
- `run_verilator.sh` — lint + bootloader smoke test.
- `run_phase_a.sh [TEST] [macro|bram]` — memory wrapper unit test + full UART
  boot/download/run test (default `techo`).
- `run_prog.sh <TEST> [macro|bram] [timeout_ms]` — preloaded program runner;
  set `EXT=mmldiv64` to compile the static mmldiv64 extension;
  `FAST_DELAY=1` / `FAST_REPEATS=1` / `FAST_TESTS=1` apply simulation-only
  delay/repeat-count/test-vector patches to the generated program image.
- `run_mem_synth.sh` — checks that `bram_wrap` infers `DP16KD` with Yosys
  `synth_ecp5`.
- `run_ecp5.sh` — Phase B board flow: `yosys synth_ecp5 -> nextpnr-ecp5
  (LFE5U-85F/CABGA381/speed6 + rtl/ecp5/top/ulx3s_85f.lpf) -> ecppack`,
  using `MIPSPL_ECP5`, the ECP5 clock/PLL, flattened extension bus and
  64 KB BRAM SRAM window. `EXT=noext|mmldiv64` selects the static extension;
  outputs are `sim/build/mips_ecp5_phaseb.bit` (noext) and
  `sim/build/mips_ecp5_phaseb_mmldiv64.bit` (static mmldiv64).
  `EXT=generated EXT_V=/path/to/m2v_output.v` inserts a Verilog file emitted
  by `m2v-ng`; `sim/run_ecp5_sim.sh` accepts the same option.
- `run_ecp5_sim.sh [TEST]` — Verilator regression against the Phase B RTL
  (same `FAST_DELAY`/`FAST_REPEATS`/`FAST_TESTS` patches as `run_prog.sh`).
  The test image is auto-built with mmchain when missing or stale
  (`ensure_test_bin.sh`); set `TEST_BIN=/abs/path/prog.bin` to run a specific
  prebuilt raw image instead.
- `run_ecp5_boot.sh [TEST]` — Phase B full UART download test (no preload):
  bootloader loads all words into the 64 KB BRAM SRAM window; default `techo`
  checks bootloader `'l'`, count/image echo, and `techo` I/O.
- `ensure_test_bin.sh <TEST>` / `ensure_boot_hex.sh` — helpers shared by all
  scripts: the first builds `sim/build/mmchain/obj/<TEST>.bin` with mmchain
  if missing or older than the `tb/` sources, the second regenerates
  `sim/models/bram2.hex` from the mmchain `bram2` target.  The repository
  contains no committed binaries: everything under `sim/build/` and
  `sim/models/bram2.hex` is reproducible output.
- `host_uart_boot.py <port> <test>` — Linux host loader for the ULX3S
  bootloader UART protocol (default 18600 baud for the 50 MHz Phase B USART
  clock); waits for `'l'`, sends count+image with echo checking, then prints
  program output until `TEST PASSED SUCCESSFULLY`.
- `../tools/mmchain/mmchain` — modern `mips-linux-gnu-gcc-14` rebuild driver
  for the bare-metal `tb/` tests (outputs in `sim/build/mmchain/obj/`); see
  `tools/mmchain/README.md`.

Run from the repository root (run one simulation at a time: the testbenches
share `sim/build/prog*.hex`):

```bash
bash sim/run_verilator.sh
bash sim/run_phase_a.sh techo macro
bash sim/run_phase_a.sh techo bram
bash sim/run_prog.sh tprintf macro 1200
EXT=mmldiv64 bash sim/run_prog.sh mmldiv64_test2 macro 5000
bash sim/run_ecp5.sh                 # Phase B noext bitstream
EXT=mmldiv64 bash sim/run_ecp5.sh    # static mmldiv64 bitstream
FAST_DELAY=1 bash sim/run_ecp5_sim.sh tprintf 300
EXT=mmldiv64 FAST_DELAY=1 FAST_REPEATS=1 FAST_TESTS=1 \
    bash sim/run_ecp5_sim.sh mmldiv64_test2 500
bash sim/run_ecp5_boot.sh techo 500
bash tests/integration/run_m2v_ecp5_smoke.sh  # bbtools->m2v generated ext in ECP5
# hardware (after flashing bitstream): all DIP switches off = UART boot
python3 sim/host_uart_boot.py /dev/ttyUSB0 tprintf
```

Notes:

- `run_ecp5.sh` uses `/opt/oss-cad-suite` when present (Yosys 0.70,
  nextpnr-ecp5 0.11.1, ecppack); otherwise it expects `yosys`,
  `nextpnr-ecp5` and `ecppack` on `PATH`.
- `sim/build/` is generated (ignored by git).  `prog.hex` holds CPU-order
  words; `prog_preload.hex` holds the byte-swapped words as stored in SRAM
  behind `endianflip32`.
- The Phase A `run_phase_a.sh`/`run_prog.sh` tests still use the original
  `MIPSPL_FPGA3` + `top_dcm_ice.v`/`iobuf*_ice.v` simulation shells (external
  SRAM path replaced by `sram_bridge_wrap.v`) and exclude `giano_controller.v`
  (its Giano `$PassMemHandle` task is not understood by Yosys).
- Phase B (`rtl/ecp5/`) keeps `eMIPS_Sources/` read-only and adds explicit
  tri-state→mux copies of the TISA bus controllers, `tomem`, `tocp0`,
  `toif/toma/torg/towb`, flattened all 71 `busmacro_xc4v_*` instances in
  `MIPSPL_ECP5.v`, removes the board flash/SystemACE controllers, and replaces
  the external SRAM with two BRAM windows (`blockram_br` boot ROM + 64 KB
  `sram_bridge`). `rtl/ecp5/ext/extension0_noext.v` is a minimal copy of the
  noext placeholder that also ties its previously-undriven `fspecial` output.
- Simulation UART timing: the Phase A testbench bit period is 26,880 ns
  (USART CLK = 100 MHz, `CLKDIV_4`, baud `0x29`, 8N1 LSB-first). The Phase B
  hardware bitstream uses 50 MHz USARTCLK (same divisor), i.e. a 53,760 ns bit
  period (~18.6 kbaud); the `pll_sim.v` simulation model keeps all clocks at
  the testbench's 100 MHz so the same 26,880 ns BFM is reused for RTL tests.
