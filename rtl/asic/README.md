# ASIC target notes (`rtl/asic/`)

This directory holds the eMIPS open-source ASIC port bring-up.  The working
board target is still the ECP5 port in `rtl/ecp5/` (simulation/test setup in
`sim/`; see `docs/eMIPS_phaseB_port_report.md`), while the FABulous eFPGA
project, EXT_CONFIG MMIO loader and extension0 CFU bridge prototype live here.
The broader plan is in `docs/eMIPS_new_board_asic_implementation_research.md`
and `docs/eMIPS_fabulous_efpga_design.md`.

## FABulous eFPGA project (`rtl/asic/fabulous/`)

`rtl/asic/fabulous/` is now a self-contained FABulous 2.3.1 project on the
**8x8 bring-up fabric** (36 LUT4AB = 288 LUT4 + 288 FF, 6 RAM_IO = 3
`BlockRAM_1KB` via `fabulous_sram_macro`, 6 W_IO rows = 12 user IO bits,
160 frames x 6 rows, 4,504-byte `seq4_counter` bitstream).  Full generated
fabric RTL, tile RTL, configuration logic, bitstream spec, `seq4_counter`
and `efpga_cfu_alu` user designs, RTL testbenches, and the sky130A GDS
driver are checked in.  `run_rtl_sim.sh` compiles/upload-checks
`seq4_counter` (PASS), `run_synth.py` keeps the four-PDK LibreLane top
synthesis experiment using the 8x8 `eFPGA_bb.v` blackbox and per-PDK SRAM
wrappers (sky130A, ihp-sg13g2, ihp-sg13cmos5l, gf180mcuD; all PASS with 3
BRAM wrappers), and `run_gl_sim.sh` passes 8x8 sky130A gate-level simulation
(4m03s, 100-cycle golden match).  The sky130A 8x8 stitch (62 tile macros,
die 1971.56 x 1966.56 um, DRC/XOR/LVS 0) and 8x8 `eFPGA_top` PnR/GDS with
three SRAM macros (die 2640 x 2030 um, route DRC 0, antenna 0, GDS 44,585,482
B) are complete; top-level PSM/RCX/DRC/LVS signoff gaps remain.  See
`rtl/asic/fabulous/README.md`.

M3 prototype modules added in this pass:

- `efpga_config_core.v`: bus-agnostic EXT_CONFIG loader core (valid/ready
  request/response, CTRL/STATUS/FRAME_ADDR/DATA/COMMIT/SYNC register map,
  auto sync/frame mode, sticky partial-write error).
- `efpga_config_mmio.v`: legacy eMIPS TISA-style wrapper at `0xFFEE1000`
  (`SRT/OE/WE/DNE`).
- `efpga_config_axil.v`: AXI4-Lite slave wrapper (independent AW/W capture,
  single-outstanding, OKAY responses).
- `efpga_config_wb.v`: Wishbone B4 classic single-cycle ACK wrapper
  (active-high `RST_I`).
- `ext0_efpga_bridge.v`: extension0 subset bridge for opcode 0x1E
  (`funct[1:0]` selects add/xor/and/or in the fabric CFU; ACK/GR/PCLK and
  register write port 1 handshake; memory/PC/exception/REWB tied off).
- `tb/efpga_loader_tb.v`, `tb/efpga_loader_axil_tb.v`,
  `tb/efpga_loader_wb_tb.v`, `tb/efpga_bridge_tb.v`: Icarus tests run by
  `rtl/asic/fabulous/run_m3_sim.sh` (legacy, AXI4-Lite and Wishbone loaders
  around `efpga_config_core` + bridge + re-exposed RAM_IO + 8x8 CFU fabric).
- `fabulous/Fabric/eFPGA_top_bridge.v` and `user_design/efpga_cfu_alu.v`:
  custom wrapper exposing 96-bit RAM2FAB_D_I / 96-bit FAB2RAM_D_O / 48-bit
  FAB2RAM_A_O / 24-bit FAB2RAM_C_O and the fabric ALU user design.
- `fabulous/run_gl_sim.sh`: reproducible 8x8 sky130A gate-level simulation
  of `seq4_counter` using hardened fabric/tile netlists, generated
  `force_block.vh` X-init and sky130 cell simulation models.

Next steps: close top-level sky130A signoff (verified SRAM power hook/LVS,
fabric timing model, RCX/SPEF/`STAPostPNR`, top-level DRC/XOR/LVS), and
integrate the loader + bridge (or an AXI4-Lite/Wishbone wrapper) into the
eMIPS core/memory_controller with wider CFU/memory/`load_return` semantics
and runtime partial reconfiguration.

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
