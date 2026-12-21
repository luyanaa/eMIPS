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
| `run_gl_sim.sh` | Run 8x8 sky130A gate-level simulation of `seq4_counter`: generates `force_block.vh` with `Test/gen_gl_xinit.py`, compiles `wrappers/sram_macro_behav.v` + behavioural config wrapper + hardened fabric/tile netlists + sky130 cell models, and checks 100 cycles against golden. |
| `sim/run_asic_efpga_sim.sh` (repo root) | End-to-end eMIPS+eFPGA regression: builds the patched ASIC eMIPS core (`rtl/asic/tisa/`, `rtl/asic/top/MIPSPL_ASIC.v`) with the extension0 CFU bridge in Verilator and runs a tb program. `tefpga_cfu` uploads the CFU bitstream through the EXT_CONFIG MMIO loader and checks add/xor/and/or writebacks - `TEST PASSED SUCCESSFULLY` (2026-12-22). Behavioural fabric model by default, `FAB_RTL=1` for real fabric RTL, `ASIC_EXT=mmldiv64` for the mmldiv64 isolation shim. |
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
- `run_gl_sim.sh` runs the 8x8 sky130A gate-level simulation against the
  hardened fabric and tile netlists in 4m03s: `gen_gl_xinit.py` emits 12,232
  net deposits + 564 flop Q deposits (48 flop tile instances), the bitstream
  upload configures the gate-level fabric, and the 100-cycle check reports
  `PASS: fabric matched golden model for 100 cycles`.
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

## FABulous GDS hardening (sky130A: 8x8 stitch and top PnR/GDS complete; signoff gaps remain)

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
- **8x8 stitch completed:** reusing the 7 hardened tile `final_views` (no new
  tile types are needed for 8x8), `gen_macro stitch` assembled the 8x8
  `fabric.csv` (36 LUT4AB + 6 W_IO + 6 RAM_IO + 12 N/S term tiles = 62 tile
  instances) in **6m22s wall**: die **1971.56 x 1966.56 um** (die area
  3,877,190 um^2; core area 3,812,820 um^2), 62 placed tile macros
  (3,745,580 um^2 macro area, 0.9824 utilization), 13,023 nets, 23,629 um
  routed wirelength, 8 vias; `route__drc_errors=0`, `klayout__drc_error__count=0`,
  `design__xor_difference__count=0`, all LVS error/difference counts 0,
  antenna violations 0, `flow__errors__count=0` (Magic DRC metric missing
  after KLayout DRC passed, RCX/SPEF/STA disabled as above).  `eFPGA.gds` is
  **17,210,260 B**, `eFPGA.lef` **336,024 B**, `eFPGA.nl.v` **1,126,332 B**;
  `Fabric/macro/final_views` (~63 MB) now holds these 8x8 views (gitignored;
  commit `RUN_2026-12-21_08-34-58` is the stitch run).  The same driver
  validates the top wrapper's `eFPGA` pin set against the LEF (for the 8x8
  LEF: 372 top pins present, 0 missing, 791 total LEF pins).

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

The **signoff 8x8** run completed on 2026-12-21 (run
`build/fabulous_asic_top_signoff2/runs/RUN_2026-12-21_20-06-44`, exit 0 /
`PASS`, full flow to `Misc.ReportManufacturability`) with layout
**2640 x 2030 um**: stitched `eFPGA` at `[150, 30] um` (1971.56 x 1966.56 um),
three sky130 SRAM macros at x=2221.56 um and y=30.0 / 497.14 / 964.28 um
(each 377.10 x 447.14 um per the corrected GDS-derived SIZE, 50 um vertical
gap).  Signoff metrics (final `metrics.json`):

- detailed routing DRC **0**; flat full-GDS KLayout DRC **0 violations**
  die-wide (feol+beol+offgrid+seal, 15 min); Magic/KLayout streamout XOR
  **0 differences**; Netgen LVS **0 errors** (no unmatched pins/nets/devices);
  power-grid check **0 violations** on both VPWR and VGND; antenna violations
  **0** after repair (margin 30, 6 DRT iterations);
- post-route multi-corner STA (nom_tt_025C_1v80 / max_ss_100C_1v60 /
  min_ff_n40C_1v95, 40 ns clock): setup worst slack **+13.94 ns**, hold worst
  slack **+0.0554 ns** (fast corner +0.264 ns), TNS/WNS 0 everywhere; total
  power ~9.0 mW;
- the routed DEF was independently re-verified against the flattened SRAM GDS
  with `verify_sram_abstract.py`: no foreign-metal overlap or same-layer
  spacing violation inside any SRAM bbox, including viarule-exact via
  enclosures (267/26092 wire segments pass through the bboxes, all legal pin
  accesses).

The earlier bring-up run `RUN_2026-12-21_08-47-26` (first-pass 8x8, 21m52.9s)
and the intermediate signoff candidate `RUN_2026-12-21_19-27-54` are
historical; the signoff run above supersedes them.  Its bring-up numbers were:

- 78,945 instances: **4 macros** (eFPGA + 3 SRAM) + 13,237 standard cells
  (47,282.8 um^2) + 65,704 fill cells; instance area 5,123,440 um^2,
  utilization 0.8421 (includes 10,330 tap cells, 616 sequential cells,
  1,437 combinational cells, 637 timing-repair buffers, 77 antenna cells);
- `route__drc_errors = 0` (111 -> 19 -> 3 -> 0 repair iterations),
  `antenna__violating__nets/pins = 0`, 31 antenna diodes, 468,994 um routed
  wirelength, 23,298 vias;
- mid-PnR STA at `nom_tt_025C_1v80` (40 ns clock, propagated): setup worst
  slack **+17.8486 ns**, hold worst slack **+0.0773741 ns**, setup/hold TNS 0
  and 0 violations; clock skew worst setup +0.604812 ns / hold -0.983037 ns;
  62 max-slew, 28 max-cap and 1 max-fanout violations;
- power estimate 7.67547 mW total (6.93234 mW internal, 0.714568 mW switching,
  28.5656 uW leakage); final `eFPGA_top.gds` is **44,585,482 B** and the
  complete `final/` view directory is ~186 MB.

The previous **4x4** bring-up run (historical baseline, run
`build/fabulous_asic_top/runs/RUN_2026-12-21_06-00-45`) used layout
**1660 x 1050 um**: 50,538 instances (2 macros + 8,679 stdcells + 41,857
fill), route DRC 0, antenna 0, 157,164 um wirelength, 14,875 vias, 8 antenna
diodes; setup slack +18.1065 ns, hold slack +0.108927 ns, 13 max-slew
violations; 3.1074 mW power; GDS 38,925,602 B; 8m54.9s wall.

Signoff flow notes and accepted limitations (all recorded in
`run_asic_top.py`; see the research report for details):

- The CIEL `sram_1rw1r_32_256_8_sky130` LEF is unusable as shipped (legacy
  layer names, wrong SIZE, and a detailed OBS with zero met4 shapes plus
  incomplete edge coverage — the router wired straight through macro
  interiors).  The driver therefore regenerates a **GDS-derived abstract**
  per work dir: corrected SIZE 377.100 x 447.140 from the flattened GDS
  bbox, exact pin pads and power hook stripes, solid met1/met2 blockages,
  met3 (35 rects) / met4 (75 rects) complement blockages with pin-access
  pockets.  `verify_sram_abstract.py` statically proves SIZE/pads/corridors
  against the flattened GDS and re-checks any routed DEF for foreign-metal
  overlap or spacing violations inside the SRAM bboxes.
- SRAM power connectivity is established by the post-pdngen hook patch
  (`sram_pdn_patch.tcl`): up to 5 met3 hook straps per net per macro extend
  the macro's real (GDS-exact) vdd/gnd stripes 1 um into the 100 um gap onto
  the matching full-height met4 VPWR/VGND stripes with a fixed M3M4_PR via3.
  The 30 Magic "obsm3/metal3 illegal overlap" reports are exactly these
  intentional strap overlaps under the necessarily solid OBS — false
  positives by construction, waived with `ERROR_ON_ILLEGAL_OVERLAPS=False`;
  flat KLayout DRC on the real merged GDS (which contains the true macro
  internals) is clean and Netgen LVS passes.
- Magic's own DRC step is disabled (`RUN_MAGIC_DRC=False`): a full-GDS flat
  Magic DRC of a design this size hangs for hours, and a maglef-only run only
  checks LEF OBS shapes, which bear no relation to real macro internals
  (it reported 15k+ spurious violations in an experiment while missing real
  ones).  Flat KLayout DRC + Netgen LVS are the authoritative checks.
- The `eFPGA` fabric macro still has no liberty timing model and is
  black-boxed: ~276 unconstrained endpoints exist across its boundary, all on
  the configuration/data paths with large slack at the 40 ns clock period.
  Deriving or writing a fabric liberty model remains open.
- Residual STA design-rule violations are documented, not cleaned: max-slew
  780 / max-cap 63 / max-fanout 14 at the worst corner, concentrated on
  clock-tree input pins, high-fanout config-frame distribution nets and SRAM
  data output pins — all paths carry >13 ns setup slack at the 40 ns target.
  `DRT-0418`/`DRT-0419` warnings note that some SRAM data pins have no
  on-grid routing tracks (they are routed with flush ends inside the pin
  pockets instead).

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
4. The 8x8 sky130A stitch completed (6m22s: 62 tile macros, die 1971.56 x
   1966.56 um, route/KLayout DRC = 0, XOR = 0, LVS error = 0, GDS
   17,210,260 B), and the 8x8 top `eFPGA_top` PnR/GDS with three SRAM macros
   completed (21m52.9s, die 2640 x 2030 um, route DRC 0, antenna 0,
   setup/hold violations 0, GDS 44,585,482 B; PSM 1,426,445 violations waived
   with RCX/STA/DRC/LVS top-level caveats above).  The earlier 4x4 stitch and
   top run remain historical results.
5. 8x8 sky130A gate-level simulation passed with `run_gl_sim.sh` (4m03s,
   12,232 net deposits + 564 flop Q deposits, 100-cycle golden match) against
   the hardened fabric/tile netlists.

Still open (next passes):

1. **sky130A residual hardening** (post-signoff): fabric macro liberty /
   timing model for the black-boxed endpoints, slew/cap/fanout cleanup of the
   clock-tree and config-distribution networks, RCX/SPEF signoff extraction
   correlation (MCSTA currently runs on post-route parasitic estimates), and
   optional IHP/GF180 full GDS/top flows.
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
