# Phase B ECP5 port RTL

This directory holds the static ULX3S-85F ECP5 port of eMIPS.  The original
snapshot under `eMIPS_Sources/` is kept read-only; files here are either new
board/FPGA wrappers or modified copies (same Microsoft Shared Source 1.0
copyright headers) of TISA files whose internal tri-state buses had to be
converted to explicit mux/OR logic.

- `top/MIPSPL_ECP5.v` — ULX3S-85F top (clk25, btn_reset, uart_rx/tx, sw[3:0],
  led[7:0]); flattened all 71 `busmacro_xc4v_*` instances into direct assigns.
  Includes a reset synchronizer (async assert / sync release) and 2-FF
  synchronizers for the asynchronous `uart_rx` and `sw[3:0]` inputs.
- `top/top_dcm_ecp5.v` + `top/pll_50_10.v` — single EHXPLLL:
  25 MHz (`clk25`) -> 50 MHz core/memory/SRAM/USART + 10 MHz timer.
- `top/ulx3s_85f.lpf` — nextpnr-ecp5 pin/IO/frequency constraints for
  LFE5U-85F CABGA381 speed 6 (with `PULLMODE=UP` on `uart_rx`).  nextpnr's
  `--sdc` support is too limited to replace this file; see
  `docs/eMIPS_new_board_asic_implementation_research.md` for the constraint
  research and ASIC plan.
- `mem/blockram_br.v` — 128x32 boot/PMT BRAM (`bram_wrap` AW=7, `bram2.hex`).
- `mem/sram_bridge.v` — drop-in ZBT SRAM bridge replacement backed by a 64 KB
  BRAM window (`bram_wrap` AW=14, address bits [15:2]).
- `ext/extension0_noext.v` — noext placeholder copy with `fspecial` tied low.
- `tisa/*.v` — explicit mux/OR replacements for internal tri-states in the
  peripheral read bus (`memory_controller` + controllers), `tomem`, `tocp0`,
  and the pipeline/extension merge blocks (`toif`, `toma`, `torg`, `towb`).
  Flash and SystemACE board controllers are removed from this build.
  `tisa/timer_controller.v` is now a single-clock implementation: the 10 MHz
  `TMRCLK` domain is replaced by a 5-cycle `tmr_tick` enable (50→10 MHz) and
  all sequential state uses nonblocking assignments (the `TMRCLK` port is
  retained but unused).

Build and simulate from the repository root with `sim/run_ecp5.sh` and
`sim/run_ecp5_sim.sh`; see `docs/eMIPS_phaseB_port_report.md` for details and
results.
