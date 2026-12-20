# ASIC target notes (`rtl/asic/`)

This directory is a starting point for the open-source ASIC port of eMIPS.
It is **research / planning only right now** — the existing working targets
are the ECP5 board port in `rtl/ecp5/` and the simulation/test setup in `sim/`
(see `docs/eMIPS_phaseB_port_report.md` and
`docs/eMIPS_new_board_asic_implementation_research.md`).

## FABulous eFPGA project (`rtl/asic/fabulous/`)

`rtl/asic/fabulous/` is now a self-contained FABulous 2.3.1 project on the
tiny 4x4 bring-up fabric (4 LUT4AB = 32 LUT4 + 32 FF, 1x BlockRAM_1KB via
`fabulous_sram_macro`, 4 user IO bits).  Full generated fabric RTL, tile RTL,
configuration logic, bitstream spec, a matching `seq4_counter` user design
and testbench are checked in.  `rtl/asic/fabulous/run_rtl_sim.sh` compiles the
design to a real bitstream and runs the SelfWrite upload RTL simulation
(PASS).  `rtl/asic/fabulous/run_synth.py` keeps the four-PDK LibreLane top
synthesis experiment using the `eFPGA_bb.v` macro blackbox and per-PDK SRAM
wrappers (`sky130A`, `ihp-sg13g2`, `ihp-sg13cmos5l`, `gf180mcuD`).  See
`rtl/asic/fabulous/README.md`.  Tile/fabric GDS hardening, scale-up and
eMIPS extension-slot integration remain next steps.

## Planned direction

- **Flow/PDK**: LibreLane 3.0.14 (or ORFS) with `sky130A` (mature
  IO/padring/Caravel ecosystem) or `ihp-sg13g2` (much denser SRAM macros).
  The local CIEL installs live under `~/.ciel`; run LibreLane with
  `--manual-pdk --pdk-root ~/.ciel -p sky130A` (the default Ciel path tries
  to reach GitHub through the host proxy).
- **RTL base**: reuse the tri-state-free TISA copies in `rtl/ecp5/tisa/`, the
  noext extension (`rtl/ecp5/ext/extension0_noext.v`), the FIFO/regfile
  models, and replace board-specific pieces:
  - drop `EHXPLLL` / `top_dcm_ecp5.v`; use one external core clock port `clk`
    (50 MHz target; start STA at 25 MHz / 40 ns period);
  - `timer_controller` is already single-clock in the Phase B copy: the legacy
    10 MHz `TMRCLK` domain was replaced by a 5-cycle `tmr_tick` clock enable
    derived from `CLK`, with nonblocking assignments throughout
    (`rtl/ecp5/tisa/timer_controller.v`).  The `TMRCLK` port remains only for
    interface compatibility and is unused;
  - add the reset synchronizer / 2-FF UART-RX and switch synchronizers already
    added to `rtl/ecp5/top/MIPSPL_ECP5.v` (see §2.3 of the research report);
  - replace all `initial` blocks with explicit reset logic (there are ~59 in
    the Phase B noext source set).  In particular, turn the 128×32 boot ROM
    (`rtl/ecp5/mem/blockram_br.v`, initialized from `sim/models/bram2.hex`)
    into a synthesizable ROM `case`; do not rely on `$readmemh` initialization;
  - parameterize the SRAM window in `rtl/ecp5/mem/sram_bridge.v` and connect
    it through `rtl/mem/sram_macro_wrap.v`.  ECP5 uses a 64 KB window (16K×32,
    32 `DP16KD`); for ASIC start with 32 KB (enough for `mmldiv64_test2` at
    19.9 KB) or 8 KB for a smoke run using the PDK macro capacities listed in
    the research report (IHP `2048x32` = 8 KB; sky130 `32x512` = 2 KB);
  - keep the 32×32 register file (`registerblock_ICE.v`, 1024 FF + monitor
    ports) and small FIFO in flip-flops for the first cut.  Avoid trying to
    map the multi-read/monitor register file to a single-port SRAM macro.
- **Top-level ports (planned core wrapper)**: `clk`, `reset_n`, `uart_rx`,
  `uart_tx`, `gpio_in[3:0]` (boot switches) and `gpio_out[7:0]` (LEDs), with
  the same bootloader/UART protocol as the board target.  For a chip-level
  tapeout add a padring (`sky130_fd_io`/`sg13g2_io` via LibreLane `chip` flow
  or a Caravel/ChipIgnite user wrapper).

## Constraints

`constraints/eMIPS_core.sdc` is a template for the single-clock core.  It
assumes the 2-FF synchronizers for asynchronous board inputs and leaves the
LibreLane base SDC to add driving cells/loads/IO delays (override
`CLOCK_PERIOD` to 40 ns first, then 20 ns).  If a generated 10 MHz timer clock
is kept instead of a CE, add a `create_generated_clock` and asynchronous clock
group there and audit CDC before running STA.

## Known local LibreLane/PDK quirk

The CIEL `libs.tech/librelane/config.tcl` files use `CELL_LIBS`, whereas
LibreLane 3.0.14 expects `LIB_SYNTH`/`LIB_SLOWEST`/`LIB_FASTEST`; without an
override the synthesis step fails in Yosys with
`Missing '-liberty liberty_file' option`.  Add a config fragment with the
`LIB` corner→liberty map and `DEFAULT_CORNER: nom_tt_025C_1v80`; see §3.1 of
`docs/eMIPS_new_board_asic_implementation_research.md` for the exact snippet
and the validation status.
