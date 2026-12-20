# FABulous eFPGA project + SRAM/PDK flow (4x4 bring-up fabric)

This directory is a self-contained **FABulous 2.3.1** project (tiny 4x4
bring-up fabric) plus the ASIC top/SRAM experiment and repo-level drivers.
It replaces the earlier blackbox-only `fabric_top/` snapshot: the real
generated fabric RTL (`Fabric/eFPGA.v`, 993 lines), tile RTL, bitstream
specification and a matching user design/testbench are now checked in.

The fabric seed is `fabric.csv` (4 grid rows x 4 columns):

```text
row 0 (N):    NULL  N_term_single  N_term_single  N_term_RAM_IO
row 1:        W_IO  LUT4AB         LUT4AB         RAM_IO
row 2:        W_IO  LUT4AB         LUT4AB         RAM_IO
row 3 (S):    NULL  S_term_single  S_term_single  S_term_RAM_IO
```

That gives **4 `LUT4AB` tiles (32 LUT4 + 32 FF)**, **2 `RAM_IO` tiles feeding
one `BlockRAM_1KB`**, and **4 external user IO bits** (`I_top/O_top/T_top
[3:0]`; `W_IO` contributes two bits per interior row).  The full details of
the larger-fabric trade-offs and eMIPS interface constraints are in
`docs/eMIPS_new_board_asic_implementation_research.md`.

## Directory layout

| Path | Contents |
|---|---|
| `fabric.csv` | FABulous fabric definition (same seed as the previous experiment). |
| `Fabric/` | Generated full `eFPGA.v` (all tiles/switch matrices/config memories), generated `eFPGA_top.v`, configuration logic (`eFPGA_Config.v`, `ConfigFSM.v`, `config_UART.v`, `bitbang.v`, `Frame_*`), `models_pack.v`, and `BlockRAM_1KB.v` redirected from the embedded sky130 blackbox to the generic `fabulous_sram_macro` port adapter. `gds_config.yaml` / `std_cell_library.yaml` are the FABulous template back-end configs. |
| `Tile/` | FABulous tile definitions (`*.csv`, `*_switch_matrix.list`), template primitive RTL, generated tile RTL/switch-matrix/ConfigMem for used tiles, tile `gds_config.yaml` files, and `include/gf180mcuD_latchmap.v`. |
| `yosys/` | Packaged `synth_fabulous` library used with Yosys 0.70 (`prims.v`, techmaps, ram_regfile memlib). |
| `.FABulous/` | Generated bitstream spec (`bitStreamSpec.bin`), nextpnr model (`pips.txt`, `bel.v3.txt`, ...), `template.pcf`, and project `.env` (kept free of a fixed `FAB_PDK` so RTL work does not trigger CIEL PDK lookups). |
| `Test/` | Compile/simulation Taskfiles and `seq4_counter_tb.v`. `Taskfile.yml` compiles `wrappers/sram_macro_behav.v` for RTL simulation. |
| `user_design/` | `seq4_counter.v` (4-bit counter, 4-bit IO, golden checked in `seq4_counter_tb.v`), generated `top_wrapper.v` with manual IO wiring, and `custom_prims.v`. |
| `wrappers/` | PDK SRAM macro adapters (`fabulous_sram_macro` for sky130A, IHP SG13G2/CMOS5L, GF180MCU) plus `sram_macro_behav.v` for RTL simulation. `eFPGA_bb.v` (in this directory root) is the blackbox port declaration used only by the top-level four-PDK ASIC synthesis experiment. |
| `run_rtl_sim.sh` | Full RTL flow: compile `seq4_counter.v` (Yosys `synth_fabulous` + nextpnr-generic + `bit_gen`) and run the bitstream-upload simulation with Icarus Verilog. `--regen-fabric` runs `run_fab` first. |
| `run_synth.py` | Four-PDK LibreLane `Yosys.Synthesis` experiment for `eFPGA_top` with `eFPGA_bb.v` and per-PDK SRAM macro wrapper. |
| `FABulous.tcl` | Equivalent FABulous TCL script (`load_fabric`, `run_fab`, `compile_design`, `run_simulation`). |

RTL simulation uses the real fabric RTL + generated bitstream upload through
`SelfWriteData`/`SelfWriteStrobe`; the SRAM macro inside `BlockRAM_1KB` is
replaced by `wrappers/sram_macro_behav.v` for RTL simulation only.  The
blackbox interface `eFPGA_bb.v` is never used by the RTL flow.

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

What was verified (Lane A rehearsal and the checked-in project, second
deterministic run):

- `synth_fabulous` uses the packaged `yosys/` library; stats: 38 cells
  (`4 IO_1_bidirectional_frame_config_pass`, `8 InPass4_frame_config_mux`,
  `14 OutPass4_frame_config_mux`, `4 LUT3`, `2 LUT4`, `4 LUTFF`).
- `nextpnr-generic --uarch fabulous` finishes normally (54.05 -> 59.52 MHz on
  the 12 MHz clock constraint); `bit_gen` produces a 984-byte bitstream
  (`seq4_counter.bin`, 984 B) → 16,384-line `seq4_counter.hex`.
- The testbench uploads the bitstream via `SelfWriteStrobe`/`SelfWriteData`
  and checks 100 cycles against the golden counter:
  `PASS: fabric matched golden model for 100 cycles`.
- Repeated `run_fab` / `compile_design` runs produced byte-identical fabric
  RTL, bitstream spec, routing model and `seq4_counter.{fasm,bin,json,...}`.
- `user_design/seq4_counter.{json,fasm,bin,vh,vhd,csv,_npnr_log.txt}` and
  `Test/build/` are generated and gitignored; run the script to recreate.

The 4x4 seed only has 4 user IO bits, so the repo's `seq4_counter` design and
testbench replace FABulous' stock 28-bit `sequential_16bit_en` demo for this
tiny fabric.  The script also runs `Test/blockram_1kb_tb.v` against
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

- `sky130A`: `sram_1rw1r_32_256_8_sky130` ×1 (native 256x32 1RW1R).
- `ihp-sg13g2` / `ihp-sg13cmos5l`: `RM_IHPSG13_2P_256x32_c2_bm_bist` ×1
  (256x32 true 2-port; port A write / port B read; `A/B_DLY=1`, BIST tied low).
- `gf180mcuD`: `gf180mcu_fd_ip_sram__sram256x8m8wm1` ×4 (256x8 1RW fallback,
  write-priority; **not a true simultaneous 1RW1R** — firmware/fabric must not
  require a write and independent read through the same port pair on GF180).
- `wrappers/sram_macro_behav.v`: behavioural model for RTL simulation only.

## FABulous GDS hardening (sky130A bring-up, in progress)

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
  `N_term_RAM_IO` / `S_term_RAM_IO` 1,983.15.  `gen_macro stitch` then
  assembles the 4x4 fabric macro from these tile views.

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

## Status / next steps toward a complete ASIC eFPGA

Verified in this pass:

1. Real FABulous fabric RTL + configuration logic + SRAM macro wrapper are
   checked in and RTL simulation passes with bitstream upload.
2. Four-PDK top/SRAM synthesis via LibreLane passes (see the research report
   §3.6 for the current cell/area/macro table).

Still open (next passes):

1. **Fabric physical hardening**: run FABulous `gen_macro tile` for all used
   tile types and `gen_macro stitch` on the target PDK(s), then integrate the
   hardened `eFPGA` macro (with SRAM macro LEF/LIB/GDS views) into the
   top-level floorplan/PDN/route/STA/DRC/LVS flow.  The current `run_synth.py`
   intentionally blackboxes `eFPGA` for top-level wrapper synthesis only.
2. **Scale the fabric and integration**: the 4x4 seed is a bring-up vehicle
   (32 LUT4, 4 IO bits).  eMIPS' extension0 interface is 558 bits and cannot
   map directly onto stock `W_IO`/`RAM_IO`; the concrete M3 path is a hard
   `ext0_efpga_bridge` adapter + MMIO `EXT_CONFIG` loader around a medium
   (8x8 / 14x10-class) fabric, with `RAM_IO` pass-throughs re-exposed in a
   custom top wrapper.  Runtime PR/bitstream loader and full eMIPS core ASIC
   integration are not complete yet.
3. Decide GF180 BlockRAM strategy (single-port redesign vs. multi-bank) and
   add real macro liberty/LEF/GDS abstracts before full PnR/DRC/LVS.

FABulous 2.3.1 generated the checked-in project sources from its Apache-2.0
project template; the FABulous Python package itself is not vendored here.
The eMIPS repository license remains the Microsoft Shared Source License 1.0
for eMIPS-derived sources.
