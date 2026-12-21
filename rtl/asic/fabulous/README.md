# FABulous eFPGA project + SRAM/PDK/M3 flow (8x8 bring-up fabric)

This directory is a self-contained **FABulous 2.3.1** project (8x8 bring-up
fabric) plus the ASIC top/SRAM experiment, the EXT_CONFIG MMIO loader, the
extension0 CFU bridge prototype and repo-level drivers.  The real generated
fabric RTL (`Fabric/eFPGA.v`), tile RTL, bitstream specification and matching
user designs/testbenches are checked in.

The fabric seed is `fabric.csv` (8 grid rows x 8 columns):

```text
row 0 (N):    NULL  N_term_single x6    N_term_RAM_IO
rows 1..6:    W_IO  LUT4AB x6           RAM_IO
row 7 (S):    NULL  S_term_single x6    S_term_RAM_IO
```

That gives **36 `LUT4AB` tiles (288 LUT4 + 288 FF)**, **6 `W_IO` rows (12
external user IO bits)**, **6 `RAM_IO` tiles feeding 3 `BlockRAM_1KB`
instances**, and 64 tile positions total (the same 7 hardened tile types as the
earlier 4x4 seed).  The external W_IO ports are `I_top/O_top/T_top[11:0]`,
`A_config_C/B_config_C/Config_accessC[23:0]`; the configuration stream is
**160 frames x 6 rows** (4,504-byte `.bin` = 1,126 words: 4 metadata words,
sync, 160 x (frame address + 6 row words), desync).  The full details of the
larger-fabric trade-offs and eMIPS interface constraints are in
`docs/eMIPS_new_board_asic_implementation_research.md` and
`docs/eMIPS_fabulous_efpga_design.md`.

## Directory layout

| Path | Contents |
|---|---|
| `fabric.csv` | FABulous fabric definition (same seed as the previous experiment). |
| `Fabric/` | Generated full `eFPGA.v` (8x8 tiles/switch matrices/config memories), generated `eFPGA_top.v` (three `BlockRAM_1KB` instances), `eFPGA_top_bridge.v` (same config/IO wrapper but re-exposes the raw `RAM2FAB_D_I`/`FAB2RAM_*` RAM_IO buses instead of the three BlockRAMs, for the M3 bridge demo), configuration logic (`eFPGA_Config.v`, `ConfigFSM.v`, `config_UART.v`, `bitbang.v`, `Frame_*`), `models_pack.v`, and `BlockRAM_1KB.v` redirected from the embedded sky130 blackbox to the generic `fabulous_sram_macro` port adapter. `gds_config.yaml` / `std_cell_library.yaml` are the FABulous template back-end configs. |
| `Tile/` | FABulous tile definitions (`*.csv`, `*_switch_matrix.list`), template primitive RTL, generated tile RTL/switch-matrix/ConfigMem for used tiles, tile `gds_config.yaml` files, and `include/gf180mcuD_latchmap.v`. |
| `yosys/` | Packaged `synth_fabulous` library used with Yosys 0.70 (`prims.v`, techmaps, ram_regfile memlib). |
| `.FABulous/` | Generated bitstream spec (`bitStreamSpec.bin`), nextpnr model (`pips.txt`, `bel.v3.txt`, ...), `template.pcf`, and project `.env` (kept free of a fixed `FAB_PDK` so RTL work does not trigger CIEL PDK lookups). |
| `Test/` | Compile/simulation Taskfiles (`copy-files` clears its build dir and excludes `*/macro/*` hardened views), `seq4_counter_tb.v`, `blockram_1kb_tb.v`, and `gen_gl_xinit.py`. `Taskfile.yml` compiles `wrappers/sram_macro_behav.v` for RTL simulation. |
| `user_design/` | `seq4_counter.v` (4-bit counter, uses lower four of the 12 IO bits), `efpga_cfu_alu.v` (4-op 32-bit CFU ALU for the M3 bridge demo), `top_wrapper.v` containing both `top_wrapper` (seq4_counter to W_IO) and `coproc_wrapper` (efpga_cfu_alu to RAM_IO InPass/OutPass BELs; generated mapping), and `custom_prims.v`. |
| `wrappers/` | PDK SRAM macro adapters (`fabulous_sram_macro` for sky130A, IHP SG13G2/CMOS5L, GF180MCU) plus `sram_macro_behav.v` for RTL simulation. `eFPGA_bb.v` (in this directory root, regenerated for the 8x8 `eFPGA` port list) is the blackbox port declaration used only by the top-level four-PDK ASIC synthesis experiment. |
| `run_rtl_sim.sh` | Full RTL flow: compile `seq4_counter.v` (Yosys `synth_fabulous` + nextpnr-generic + `bit_gen`) and run the bitstream-upload simulation with Icarus Verilog. `--regen-fabric` runs `run_fab` first. |
| `run_m3_sim.sh` | Compile both user designs (`seq4_counter`, `efpga_cfu_alu -top coproc_wrapper`) and run the EXT_CONFIG loader tests (legacy eMIPS, AXI4-Lite, Wishbone wrappers around `efpga_config_core.v`) plus `efpga_bridge_tb`. |
| `run_synth.py` | Four-PDK LibreLane `Yosys.Synthesis` experiment for `eFPGA_top` with `eFPGA_bb.v` and per-PDK SRAM macro wrapper. |
| `FABulous.tcl` | Equivalent FABulous TCL script (`load_fabric`, `run_fab`, `compile_design`, `run_simulation`). |

RTL simulation uses the real fabric RTL + generated bitstream upload through
`SelfWriteData`/`SelfWriteStrobe`; the SRAM macro inside `BlockRAM_1KB` is
replaced by `wrappers/sram_macro_behav.v` for RTL simulation only.  The
blackbox interface `eFPGA_bb.v` is never used by the RTL flow.  `Test/Taskfile.yml`
`copy-files` clears its build directory and excludes generated GDS views under
`*/macro/*` (for example `Fabric/macro/final_views/nl/eFPGA.nl.v` and
`Tile/*/macro/`), so hardened netlists from the GDS flow are not compiled
alongside the RTL fabric modules.

## RTL compile + simulation (real fabric, bitstream upload)

Prerequisites (on `PATH`): FABulous 2.3.1 CLI (or set `FABULOUS=/path/to/FABulous`),
`task` (go-task), `bit_gen`, Yosys (0.70+), `nextpnr-generic`, Icarus Verilog
and `vvp`.  `run_rtl_sim.sh` checks for them and unsets PDK variables so no
network/CIEL lookup occurs.  On this machine the FABulous 2.3.1 wheel is
launched through `/tmp/opencode/fabrun` and helper `task`/`bit_gen` wrappers
are placed on `PATH`; a normal FABulous installation exposes them directly.

```sh
# from repo root, with FABulous + OSS CAD Suite on PATH:
./rtl/asic/fabulous/run_rtl_sim.sh
# or with an explicit CLI/wrapper:
FABULOUS=/tmp/opencode/fabrun ./rtl/asic/fabulous/run_rtl_sim.sh
# optional: regenerate the fabric RTL first with FABulous run_fab
./rtl/asic/fabulous/run_rtl_sim.sh --regen-fabric
```

What was verified on the 8x8 project in this pass:

- `synth_fabulous` uses the packaged `yosys/` library; stats: **90 cells**
  (12 W_IO/IO BELs + 6 RAM_IO rows of InPass/OutPass BELs + user logic:
  `4 LUT3`, `2 LUT4`, `4 LUTFF`).
- `nextpnr-generic --uarch fabulous` finishes normally (**54.05 -> 75.19 MHz**
  on the 12 MHz clock constraint); `bit_gen` produces a **4,504-byte**
  bitstream (`seq4_counter.bin`) -> 16,384-line `seq4_counter.hex`.
- The testbench uploads the bitstream via `SelfWriteStrobe`/`SelfWriteData`
  and checks 100 cycles against the golden counter:
  `PASS: fabric matched golden model for 100 cycles` (40.5 s wall including
  compile/PnR/bitgen).
- `run_m3_sim.sh` compiles the `efpga_cfu_alu -top coproc_wrapper` bitstream
  and runs all four M3 Icarus tests (1m44s wall, see the M3 section below): the legacy eMIPS
  MMIO, AXI4-Lite, and Wishbone wrappers each load the 160-frame counter image
  through `efpga_config_core` and match golden for 100 cycles;
  `efpga_bridge_tb` loads the CFU image and executes four extension0-interface
  operations through the 8x8 fabric.
- `user_design/seq4_counter.{json,fasm,bin,vh,vhd,csv,_npnr_log.txt}`,
  `user_design/efpga_cfu_alu.{json,fasm,bin,vh,vhd,csv,_npnr_log.txt}` and
  `Test/build/` are generated and gitignored; run the scripts to recreate.

The 8x8 seed has 12 external W_IO bits; the repo's `seq4_counter` design uses
the lowest four (`I_top/O_top/T_top[3:0]`), leaving the upper eight tied off
in `top_wrapper.v`.  The script also runs `Test/blockram_1kb_tb.v` against
`Fabric/BlockRAM_1KB.v` + `wrappers/sram_macro_behav.v`, checking a full
32-bit write/read and a byte-masked write (`BLOCKRAM_1KB SIM PASS`).

## Four-PDK ASIC top/SRAM synthesis experiment

`run_synth.py` keeps the previous experiment working against the full project
layout: `eFPGA_top` instantiates the `eFPGA eFPGA_inst` blackbox (hardened
fabric macro abstraction) and `BlockRAM_1KB` → `fabulous_sram_macro` → PDK
SRAM macro wrapper.  It runs LibreLane `Yosys.Synthesis` (`CLOCK_PORT=CLK`,
`CLOCK_PERIOD=20 ns`, `SYNTH_CHECKS_ALLOW_TRISTATE=True`,
`ERROR_ON_SYNTH_CHECKS=False`) for `sky130A`, `ihp-sg13g2`,
`ihp-sg13cmos5l` and `gf180mcuD` and prints cell counts, standard-cell area
and macro instances.  Generated runs go under `build/fabulous_pdk/<pdk>/`
(gitignored).

```sh
export PATH="/nix/store/...-openroad-.../bin:/nix/store/...-klayout-.../bin:$PATH"
./rtl/asic/fabulous/run_synth.py
# or: ./rtl/asic/fabulous/run_synth.py --pdk sky130A
```

The macro adapters are:

- `sky130A`: `sram_1rw1r_32_256_8_sky130` x3 (one per BlockRAM; native 256x32 1RW1R).
- `ihp-sg13g2` / `ihp-sg13cmos5l`: `RM_IHPSG13_2P_256x32_c2_bm_bist` x3
  (256x32 true 2-port; port A write / port B read; `A/B_DLY=1`, BIST tied low).
- `gf180mcuD`: `gf180mcu_fd_ip_sram__sram256x8m8wm1` x12 (four 256x8 1RW
  macros per BlockRAM; write-priority; **not a true simultaneous 1RW1R** —
  firmware/fabric must not require a write and independent read through the
  same port pair on GF180).
- `wrappers/sram_macro_behav.v`: behavioural model for RTL simulation only.

8x8 `run_synth.py` results (see `docs/eMIPS_new_board_asic_implementation_research.md`
§3.6 for the table):

| PDK | cells | standard-cell area (um^2) | macros |
|---|---:|---:|---|
| `sky130A` | 2,101 | 25,534.49 | 1 `eFPGA`, 3 `sram_1rw1r_32_256_8_sky130` |
| `ihp-sg13g2` | 3,706 | 57,065.64 | 1 `eFPGA`, 3 `RM_IHPSG13_2P_256x32_c2_bm_bist` |
| `ihp-sg13cmos5l` | 3,706 | 57,065.64 | same IHP 2-port macro x3 |
| `gf180mcuD` | 2,736 | 78,522.30 | 1 `eFPGA`, 12 `gf180mcu_fd_ip_sram__sram256x8m8wm1` |

## M3 EXT_CONFIG loader + extension0 CFU bridge prototype

New hard-RTL blocks outside the FABulous project:

- `rtl/asic/efpga_config_core.v`: bus-agnostic loader core (32-bit word
  accesses, active-low synchronous reset) using a simple valid/ready request
  interface (`req_valid/req_ready/req_we/req_addr[4:0]/req_wdata/req_wstrb` ->
  `resp_rdata/resp_valid`).  It converts accepted writes into `eFPGA_Config`
  `SelfWriteData`/`SelfWriteStrobe` words.  Writes require a full word
  (`req_wstrb == 4'hF`); partial strobes set the sticky error bit without
  modifying state or emitting a config strobe.  Upper address decode belongs
  to the wrapper/interconnect.  Register map at offsets from the wrapper/SoC
  base:
  - `CFG_CTRL` (`+0x00`): bit0 loader enable, bit1 abort/W1P, bit2
    `fabric_resetn` output, bit3 `auto_sync`;
  - `CFG_STATUS` (`+0x04`): busy, sync_sent, frame_done, commit_done, error,
    row_count[15:8], word_count[31:16];
  - `CFG_FRAME_ADDR` (`+0x08`): `[31:27]` column, `[20]` desync, `[19:0]`
    frame mask; in auto-sync mode automatically emits `0xFAB0FAB1` before the
    first frame address;
  - `CFG_DATA` (`+0x0c`) row/stream word, `CFG_COMMIT` (`+0x10`) emits
    `0x00100000` desync, `CFG_SYNC` (`+0x14`) emits sync explicitly.
  Word count saturates at 0xFFFF; a 160-frame x 6-row stream emits 1,122
  config words after the 16-byte/4-word FABulous metadata header.
- Three wrappers around that same core:
  - `rtl/asic/efpga_config_mmio.v`: legacy eMIPS TISA-style loader at
    `0xFFEE1000` (`ADDR_IN[31:5]` select, active-low reset, `SRT/OE/WE/DNE`,
    full-word accesses; `BYTES` ignored).
  - `rtl/asic/efpga_config_axil.v`: AXI4-Lite slave (`ACLK/ARESETn`, 32-bit
    address/data, independent AW/W channels accepted in either order,
    single-outstanding, B/R responses always OKAY, `AWPROT`/`ARPROT` ignored,
    partial `WSTRB` sets the core error bit).
  - `rtl/asic/efpga_config_wb.v`: Wishbone B4 classic slave (`CLK/RST_I`
    active-high reset, `CYC_I/STB_I/WE_I/SEL_I/ADR_I/DAT_I` ->
    `DAT_O/ACK_O/ERR_O`; registered single-cycle ACK, `ERR_O` tied low,
    partial `SEL_I` sets the core error bit).
- `rtl/asic/ext0_efpga_bridge.v`: extension0-interface subset bridge.  It
  claims opcode `6'b011110` (0x1E), `funct[1:0]` selects the fabric op, reads
  two source registers through `RDREG1/2` + `RDREG1/2DATA` after the
  ACK/GR handshake, sends a one-cycle CFU request through the fabric, waits
  for `resp_done`, writes port 1 (`REGWRITE1`, `RDREG1`, `WRDATA1`) when
  `REGRDY && !REGFULL`, and completes `DNE_OUT` after `REGEMPTY`/`EXTNOP_MA`
  then drops ACK on the PCLK phase.  Unused memory/PC/exception/REWB outputs
  are tied 0; this first cut implements a single-write CFU subset.
- `Fabric/eFPGA_top_bridge.v` (derived from generated `eFPGA_top.v`): same
  config/UART/bitbang path and eFPGA instance, but the three `BlockRAM_1KB`
  wrappers are removed and the raw 96-bit `RAM2FAB_D_I`, 96-bit
  `FAB2RAM_D_O`, 48-bit `FAB2RAM_A_O`, 24-bit `FAB2RAM_C_O` RAM_IO buses are
  top-level ports.
- `user_design/efpga_cfu_alu.v` + `coproc_wrapper` in
  `user_design/top_wrapper.v`: 4-op 32-bit CFU (0 add, 1 xor, 2 and, 3 or),
  mapped to RAM_IO `InPass4_frame_config_mux`/`OutPass4_frame_config_mux` BEL
  wires via a generated logical-bus mapping (`fab_in_bus[0]` req_valid,
  `[2:1]` op, `[3]` rst_n, `[35:4]` rs1, `[67:36]` rs2; `fab_out_d_bus[31:0]`
  result, `[32]` resp_done).  It compiles in the 8x8 fabric to a 4,504-byte
  bitstream (85.47 MHz nextpnr estimate).

Verification via `rtl/asic/fabulous/run_m3_sim.sh` (1m44s wall for all four tests):

- `rtl/asic/tb/efpga_loader_tb.v`: legacy eMIPS wrapper loads the real 8x8
  `seq4_counter` bitstream (160 frames / 1,126 `.bin` words) through
  `CFG_FRAME_ADDR`/`CFG_DATA`/`CFG_COMMIT`, checks status/counters, and
  matches golden for 100 cycles (`PASS`).
- `rtl/asic/tb/efpga_loader_axil_tb.v`: AXI4-Lite wrapper loads the same
  bitstream using split AW-then-W channel transactions, checks CTRL/STATUS
  readback, partial-`WSTRB` error handling, 1,122 config words, and 100-cycle
  golden match (`PASS`).
- `rtl/asic/tb/efpga_loader_wb_tb.v`: Wishbone B4 wrapper loads the same
  bitstream, checks partial-`SEL_I` error handling, status/counters, and
  100-cycle golden match (`PASS`).
- `rtl/asic/tb/efpga_bridge_tb.v`: loads the CFU bitstream the same way,
  releases the fabric via `LDEXT`/`fab_rst_n`, then runs four extension0
  handshake transactions: add (`0x12345678 + 0x9ABCDEF0 = 0xACF13568`),
  chained xor (`0xBEC56310`), and (`0x88B01460`), or (`0x9ABCDEF8`), checking
  register write port 1 and results (`PASS: efpga_bridge_tb loader + extension
  bridge + 8x8 CFU fabric verified`).

The testbench models the TISA register-file/handshake side of extension0; a
full eMIPS core integration (instantiating the bridge as `extension0`, adding
`efpga_config_mmio` to `memory_controller`'s peripheral bus/DNE gating, and
mapping `EXT_CONFIG` at `0xFFEE1000`) plus memory/PC/exception/REWB semantics
is the next integration pass.

## FABulous GDS hardening (sky130A: tile types complete; 4x4 stitch/top complete; 8x8 re-stitch pending)

FABulous 2.3.1's tile/fabric GDS flow uses its LibreLane plugin
(`librelane_plugin_fabulous`) with the checked-in `Fabric/gds_config.yaml`,
`Tile/*/gds_config.yaml`, `Fabric/std_cell_library.yaml` and the tile/CSV files.
`run_gds.sh` drives `gen_macro all_tile` and `gen_macro stitch`.

Local environment quirk summary (discovered while bringing this up; full
rationale in `gds_override_sky130.yaml` and `prepare_pdk_root.py`):

- FABulous 2.3.1 needs LibreLane's plugin API (the local working Python path
  resolves LibreLane 3.1.0rc1); set `_LLN_OVERRIDE_YOSYS` to a Yosys built with
  `-y`/pyosys (Nix Yosys 0.70) so `Yosys.JsonHeader`/`Yosys.Synthesis` work
  with miniforge Python.
- FABulous's CIEL hook expects `<FAB_PDK_ROOT>/ciel/<family>/versions/<hash>`.
  Use `prepare_pdk_root.py` to create an offline symlink alias from a locally
  installed CIEL version (no PDK download).
- The local Nix OpenROAD 26Q3 build lacks `set_extraction_rules_file` used by
  LibreLane's `rcx.tcl`; `gds_override_sky130.yaml` disables
  `RUN_SPEF_EXTRACTION`/`RUN_IRDROP_REPORT` and trims `STA_CORNERS`/pad lists
  for this local-only run.  Re-enable RCX/SPEF once tool versions are aligned.
- sky130A `gen_macro all_tile --optimise no_opt --parallel` completed all 7
  used tile types (`LUT4AB`, `W_IO`, `RAM_IO`, `N_term_single`, `S_term_single`,
  `N_term_RAM_IO`, `S_term_RAM_IO`) in **16m38s wall** (793 min aggregate CPU).
  Every tile has die 246.1 x 245.48 um, KLayout DRC = 0, routing DRC = 0,
  XOR difference = 0 and LVS error = 0.  Standard-cell areas (um^2):
  `LUT4AB` 22,754.3, `RAM_IO` 15,557.4, `W_IO` 6,388.63,
  `N_term_single` 2,143.31, `S_term_single` 2,149.56,
  `N_term_RAM_IO` / `S_term_RAM_IO` 1,983.15.
- `gen_macro stitch` on the earlier 4x4 seed assembled that fabric macro in
  **3m30s wall**: die 987.16 x 984.64 um, 14 placed tile macros (845,777 um^2
  macro area), GDS `eFPGA.gds` 16,985,332 B, LEF `eFPGA.lef` 122,941 B,
  route DRC = 0, KLayout DRC = 0, XOR difference = 0, LVS error = 0, flow
  errors = 0.  The stitched `eFPGA` macro views (LEF/GDS/nl/vh/def/metrics)
  are written under `Fabric/macro/final_views/` (gitignored; used by
  `run_asic_top.py`).
- **8x8 note:** the checked-in `Fabric/macro/final_views` currently still
  holds that 4x4 macro.  With the 8x8 `fabric.csv` (36 LUT4AB + 6 W_IO + 6
  RAM_IO + 12 N/S term tiles = 62 tile instances) `run_gds.sh stitch` (or
  `all`) must be rerun to regenerate `Fabric/macro/final_views` before
  `run_asic_top.py`; the driver now compares the top wrapper's `eFPGA` pin
  list against the LEF and fails early on a stale 4x4 macro instead of using
  mismatched views.  No new tile types are needed for 8x8, so the 7 hardened
  tile views can be reused.

```sh
# example local setup (run from repo root)
rtl/asic/fabulous/prepare_pdk_root.py --pdk sky130A \
  --hash 2fdf40d5736413bb321c31418462aefc17b919b8 \
  --work-dir /tmp/opencode/fab_pdkroot
export FAB_PDK_ROOT=/tmp/opencode/fab_pdkroot FAB_PDK=sky130A \
       FAB_PDK_HASH=2fdf40d5736413bb321c31418462aefc17b919b8
export FABULOUS=/path/to/FABulous
export _LLN_OVERRIDE_YOSYS=/path/to/nix-yosys-0.70/bin/yosys
# add Nix openroad/klayout, magic/netgen, oss-cad-suite and task/bit_gen to PATH
./rtl/asic/fabulous/run_gds.sh all
```

The generated macro/fabric views land under `Tile/*/macro/` and
`Fabric/macro/` (gitignored); `gen_macro stitch` writes the stitched `eFPGA`
macro final views there for the top-level `eFPGA_top` ASIC flow.

### Top-level `eFPGA_top` ASIC flow (`run_asic_top.py`)

`run_asic_top.py` runs sky130A LibreLane Classic on `eFPGA_top` with explicit
`MACROS` entries for the stitched `eFPGA` macro (`Fabric/macro/final_views`)
and the sky130 1KB SRAM macro, manual macro placement, and the configuration
logic standard cells.  It stops at `Magic.StreamOut` by default.  On the 8x8
project the driver auto-discovers the three `BlockRAM_1KB` instances from
`Fabric/eFPGA_top.v`, creates three matching SRAM macro entries, and stacks
them to the right of `eFPGA` (20 um gap); `PDN_MACRO_CONNECTIONS` now matches
`Inst_BlockRAM_.*u_macro`.  The 8x8 stitched macro must be regenerated first
(see above).

The completed **4x4** bring-up run (previous pass; latest top GDS on disk until
the 8x8 stitch/top is rerun) used layout **1660 x 1050 um** (die 1,743,000 um^2, core
10.12/10.88..1649.56/1039.04 um): stitched `eFPGA` is placed at
`[150, 30] um` (987.16 x 984.64 um), sky130 SRAM at `[1237.16, 30] um`
(376.48 x 446.24 um), with a 150 um left strip for the configuration flops
(plus 100 um macro gap and 30 um vertical margin).  The complete run from
synthesis through detailed routing and `Magic.StreamOut` takes about
**8-9 minutes** (8m54.9s wall, exit code 0,
`PASS`) and produced (run
`build/fabulous_asic_top/runs/RUN_2026-12-21_06-00-45`) the final views under
that run's `final/`:

- 50,538 instances: 2 macros + 8,679 standard cells (30,593.1 um^2;
  0.056 stdcell utilization) + 41,857 fill cells; total instance area
  1,626,030 um^2 (0.694 utilization);
- `route__drc_errors = 0` (after 26 -> 2 -> 1 -> 0 repair iterations; a second
  antenna-repair pass also closed to 0), 0 antenna-violating nets/pins,
  157,164 um routed wirelength, 14,875 vias, 8 antenna diodes;
- mid-PnR STA at `nom_tt_025C_1v80` (clock period 40 ns, propagated): setup
  worst slack **+18.1065 ns**, hold worst slack **+0.108927 ns**, setup/hold
  TNS 0 and 0 violations; clock skew worst setup +0.566823 ns / hold
  -0.574421 ns; 13 max-slew violations, 0 max-cap and 0 max-fanout violations;
- power estimate 3.1074 mW total (2.72457 mW internal, 0.373298 mW switching,
  9.52862 uW leakage); final `eFPGA_top.gds` is 38,925,602 B and the complete
  `final/` view directory is ~145 MB.

Local flow caveats / waivers (all recorded in `run_asic_top.py` and the
research report):

- Local Nix OpenROAD 26Q3 lacks `set_extraction_rules_file`, so RCX/SPEF and
  IRDrop are disabled (`RUN_SPEF_EXTRACTION=False`, `RUN_IRDROP_REPORT=False`)
  and `RUN_MCSTA=False` skips `STAPostPNR` (which requires a SPEF).  Timing
  numbers above therefore come from step 43 `OpenROAD.STAMidPNR` post-route
  STA, not signoff extraction.
- The `eFPGA` macro has no liberty model yet and is black-boxed for timing.
- OpenROAD PSM reports **470,835 power-grid violations** (VPWR 244,506 /
  VGND 226,329), concentrated in the sky130 SRAM macro's dense 0.38-um-wide
  met3/met4 power ports: the default met4-met5 macro connection cannot fit a
  via4 (0.8 um) on those stripes.  `PDN_CONNECT_MACROS_TO_GRID` and
  `PDN_MACRO_CONNECTIONS` (`Inst_BlockRAM_.*u_macro VPWR VGND vdd gnd`) hook
  the logical nets, and `ERROR_ON_PDN_VIOLATIONS=False` records a bring-up
  waiver so `Magic.StreamOut` completes; `PDN-0110` warnings (1001 reported,
  capped) remain.  A verified SRAM power hook / LEF-port cleanup and LVS are
  still required before tapeout.  (Trying wide met4 macro stripes to force
  physical connectivity is unsafe: the SRAM's dense alternating vdd/gnd met4
  stripes would short VPWR to VGND.)
- `eFPGA_top` is only taken to `Magic.StreamOut`; KLayout/Magic DRC, XOR and
  Netgen LVS are not run/validated in this local setup, and `--to full` has
  not been attempted.  The driver also sanitizes the CIEL
  `sram_1rw1r_32_256_8_sky130` LEF's legacy `m1`..`m4` layer names to
  `met1`..`met4` in a work-dir copy (otherwise OpenROAD drops the SRAM pins
  with `GRT-0029`); the installed PDK is untouched.  Magic also logs
  legacy-layer warnings while reading/copying the embedded SRAM GDS cells;
  `Magic.StreamOut` completes, but the merged SRAM geometry still needs
  verification in a full DRC/LVS flow.
- `Quality of results` is a bring-up PnR/GDS result, not signoff: SRAM `vdd`/
  `gnd` power-grid connectivity, macro timing and DRC/LVS signoff remain open.

## Status / next steps toward a complete ASIC eFPGA

Verified on the 8x8 project in this pass:

1. The checked-in project is now an **8x8 FABulous fabric** (36 LUT4AB = 288
   LUT4 + 288 FF, 6 W_IO = 12 IO bits, 6 RAM_IO = 3 BlockRAMs, 160 x 6 frame
   shape).  `run_rtl_sim.sh` passes the bitstream-upload `seq4_counter`
   simulation and the BlockRAM simulation.
2. `run_synth.py` passes LibreLane `Yosys.Synthesis` on all four PDKs with
   three BlockRAM SRAM instances per design (see table above and research
   report §3.6).
3. `rtl/asic/efpga_config_core.v` (bus-agnostic loader) plus its eMIPS
   MMIO (`efpga_config_mmio.v`), AXI4-Lite (`efpga_config_axil.v`) and
   Wishbone (`efpga_config_wb.v`) wrappers, `rtl/asic/ext0_efpga_bridge.v`,
   `Fabric/eFPGA_top_bridge.v` and `user_design/efpga_cfu_alu.v` are
   implemented and verified together in Icarus via `run_m3_sim.sh`
   (`efpga_loader_tb`, `efpga_loader_axil_tb`, `efpga_loader_wb_tb` and
   `efpga_bridge_tb`).
4. The sky130A tile hardening (all 7 tile types), previous 4x4 stitch and
   previous 4x4 top PnR/GDS to `Magic.StreamOut` remain valid historical
   results (DRC/LVS/XOR = 0 for stitch; top GDS 38,925,602 B, route DRC 0,
   antenna 0, setup/hold violations 0, with the PSM/RCX/STA caveats above).
   The 8x8 stitch and top PnR/GDS have **not** been rerun yet; `run_asic_top.py`
   is updated for three SRAMs and for pin-set validation.
5. Gate-level simulation against the hardened netlists passed on the 4x4
   hardened views after fixing the `GL_SIM` `force_block.vh` include in
   `Test/seq4_counter_tb.v`; rerunning it on 8x8 hardened views is pending the
   8x8 stitch/top.

Still open (next passes):

1. **8x8 sky130A GDS + signoff**: copy/reuse hardened tile views, run
   `run_gds.sh stitch` for the 8x8 fabric, rerun `run_asic_top.py` (3 SRAMs),
   then close the signoff gaps: verified SRAM power hook/LEF cleanup and LVS,
   fabric macro liberty/timing model, RCX/SPEF + `STAPostPNR`, Magic/KLayout
   DRC, XOR and Netgen LVS; IHP/GF180 full GDS/top flows remain optional.
2. **eMIPS M3 integration**: replace `extension0` with `ext0_efpga_bridge` in
   the ASIC eMIPS core top, connect the chosen loader wrapper
   (`efpga_config_mmio` for TISA MMIO or `efpga_config_wb`/`efpga_config_axil`
   for a standard interconnect) to `memory_controller`/MMIO decode and DNE
   chain, support wider CFU ops/memory/exception/`REWB` and `load_return`
   semantics, then scale toward 14x10 and add runtime partial reconfiguration /
   bitstream slots.
3. Decide GF180 BlockRAM strategy (single-port redesign vs. multi-bank) and
   add real macro liberty/LEF/GDS abstracts before full PnR/DRC/LVS.

FABulous 2.3.1 generated the checked-in project sources from its Apache-2.0
project template; the FABulous Python package itself is not vendored here.
The eMIPS repository license remains the Microsoft Shared Source License 1.0
for eMIPS-derived sources.
