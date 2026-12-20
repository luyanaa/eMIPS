# FABulous eFPGA top + SRAM macro experiment (four PDKs)

This directory is the first ASIC-side experiment after the eMIPS timer
single-clock fix: build a small FABulous FPGA top wrapper with its fabric
instance and a memory instance, instantiate a PDK SRAM macro for it, and test
synthesis on four PDKs:

- `sky130A`
- `ihp-sg13g2`
- `ihp-sg13cmos5l`
- `gf180mcuD`

Runtime partial reconfiguration (tile GDS hardening, fabric stitching and
bitstream loader) is intentionally left for the next step; this experiment
uses an abstract blackbox for the hardened `eFPGA` fabric macro so that the
top-level integration and SRAM macro mapping can be validated first.

## What was constructed

`fabric.csv` is a minimal 4-column × 4-row FABulous fabric seed
(`W_IO | LUT4AB | LUT4AB | RAM_IO` interior rows with N/S terminations).  A
FABulous 2.3.1 project was generated from the standard project template and
`run_fab` was run on this seed, producing `eFPGA_top` and `eFPGA`:

- `fabric_top/eFPGA_top.v` — FABulous FPGA top wrapper (`NumberOfRows=2`,
  `NumberOfCols=4`, 4 external IO bits `I_top/O_top/T_top`, configuration
  ports `CLK/resetn/Rx/ComActive/ReceiveLED/s_clk/s_data/SelfWriteStrobe/
  SelfWriteData`, `A/B_config_C`, `Config_accessC`).  It instantiates:
  - `eFPGA eFPGA_inst (...)` — the fabric **instance**;
  - `eFPGA_Config`, `Frame_Data_Reg`, `Frame_Select` configuration logic;
  - one `BlockRAM_1KB Inst_BlockRAM_0` (for the two RAM_IO tiles).
- `fabric_top/eFPGA_bb.v` — blackbox interface of the generated `eFPGA` fabric
  (module header extracted from `Fabric/eFPGA.v`); the full fabric RTL is not
  synthesized here because it belongs to the tile/fabric hardening step.
- `fabric_top/` configuration modules (`eFPGA_Config.v`, `Frame_Data_Reg.v`,
  `Frame_Select.v`, `config_UART.v`, `bitbang.v`, `ConfigFSM.v`,
  `models_pack.v`), plus `BlockRAM_1KB.v` with its memory instance redirected
  from the embedded sky130 blackbox to the generic `fabulous_sram_macro` port
  adapter.
- `wrappers/sram_macro_*.v` — per-PDK `fabulous_sram_macro` implementations
  that instantiate the real PDK SRAM macro(s):
  - `sram_macro_sky130.v`: `sram_1rw1r_32_256_8_sky130` (native 1RW1R macro,
    port 0 write / port 1 read).
  - `sram_macro_ihp.v`: `RM_IHPSG13_2P_256x32_c2_bm_bist` (256×32 true 2-port
    macro; port A write — `A_MEN=~csb0`, `A_WEN=~web0`, `A_REN=0`, `A_BM` from
    byte masks — and port B read — `B_MEN=~csb1`, `B_REN=1`, `B_WEN=0`;
    `A/B_DLY=1`, BIST pins tied low).  The same macro name/interface is
    present in both `ihp-sg13g2` and `ihp-sg13cmos5l` SRAM libraries, so the
    same wrapper is used for both.
  - `sram_macro_gf180.v`: GF180MCU has no 1RW1R macro; this wrapper combines
    four `gf180mcu_fd_ip_sram__sram256x8m8wm1` (256×8 1RW) macros into a
    256×32 memory (1 KB).  Writes have priority; port-1 reads are served on
    cycles without a write.  **This is a single-port fallback, not a true
    1RW1R memory** — user logic must not require a simultaneous write and
    independent read through the FABulous BlockRAM block on GF180MCU.
- `run_synth.py` — stdlib-only driver that writes per-PDK LibreLane configs
  and runs the `Yosys.Synthesis` step for all four PDKs, reporting cell count,
  std-cell area and instantiated macro cells.

These four PDKs are the GDS PDK set supported by the FABulous template's
`gds_config.yaml`.  Local `freepdk45` is not a FABulous GDS target and only
provides `fakeram45` macros, so it is outside this experiment.

The macro blackbox port lists in `wrappers/` match the corresponding PDK
Verilog headers (`sram_1rw1r_32_256_8_sky130`, `RM_IHPSG13_2P_256x32_c2_bm_bist`
and `gf180mcu_fd_ip_sram__sram256x8m8wm1`).

FABulous 2.3.1 generated the RTL from its Apache-2.0 project template; the
FABulous package itself is not vendored here (only the small generated top /
configuration subset and the blackbox header are stored).

## Synthesis experiment results

Command (needs local `~/.ciel` PDKs and `librelane`; the local Nix LibreLane
3.0.14 command was used):

```sh
rtl/asic/fabulous/run_synth.py
# or: rtl/asic/fabulous/run_synth.py --pdk sky130A
```

Each PDK run uses the LibreLane `Classic` flow up to `Yosys.Synthesis`
(`CLOCK_PORT=CLK`, `CLOCK_PERIOD=20 ns`, `SYNTH_CHECKS_ALLOW_TRISTATE=True`,
`ERROR_ON_SYNTH_CHECKS=False`).  The driver supplies the `LIB` corner map
because some local CIEL PDK `config.tcl` files define `CELL_LIBS` only (for
`gf180mcuD` it also supplies the FABulous `gf180mcuD_latchmap.v`).  All four
PDKs complete with exit code 0 (generated RTL produces lint warnings but no
lint errors):

| PDK | Yosys cells (total, incl. macro boxes) | Std-cell area (µm², Yosys stat) | Instantiated macro cells | Status |
|---|---|---|---|---|
| `sky130A` | 1,604 | 17,768.29 | `eFPGA` ×1 (blackbox), `sram_1rw1r_32_256_8_sky130` ×1 | PASS |
| `ihp-sg13g2` | 2,174 | 36,309.09 | `eFPGA` ×1 (blackbox), `RM_IHPSG13_2P_256x32_c2_bm_bist` ×1 | PASS |
| `ihp-sg13cmos5l` | 2,174 | 36,309.09 | `eFPGA` ×1 (blackbox), `RM_IHPSG13_2P_256x32_c2_bm_bist` ×1 | PASS |
| `gf180mcuD` | 1,855 | 54,162.17 | `eFPGA` ×1 (blackbox), `gf180mcu_fd_ip_sram__sram256x8m8wm1` ×4 | PASS (single-port SRAM note above) |

Notes:
- The Yosys `cells` total includes the `eFPGA` and SRAM macro blackbox
  instances; pure standard-cell counts are 1,602 (`sky130A`), 2,172
  (`ihp-sg13g2`), 2,172 (`ihp-sg13cmos5l`) and 1,850 (`gf180mcuD`).
- `eFPGA` and the SRAM macro areas are unknown in these Yosys stats (they are
  macro blackboxes without loaded macro liberty views); the area numbers are
  standard-cell logic only.
- The macro counts confirm that the generated top wrapper's `eFPGA_inst`
  instance and `BlockRAM_1KB` → `fabulous_sram_macro` → PDK SRAM macro
  instance chain survives synthesis on all four PDKs.
- Generated reports are under `build/fabulous_pdk/<pdk>/runs/RUN_*/06-yosys-synthesis/reports/stat.rpt`
  (ignored by git; run the script to regenerate).

## Next steps

1. Harden the FABulous tiles and stitch the real `eFPGA` fabric macro with
   FABulous `gen_macro` on each PDK (the current experiment blackboxes it).
2. Add macro LEF/LIB/GDS views and fabric-macro abstracts, then run the full
   LibreLane floorplan/PDN/route/STA/DRC/LVS flow with macro placement.
3. For GF180MCU decide between a single-port `BlockRAM_1KB` redesign (change
   the FABulous RAM tile/BEL interface to 1RW) or a multi-bank scheme; the
   current wrapper is only a synthesis/instantiation fallback.
4. Keep runtime partial reconfiguration/eFPGA configuration loaders as the
   following step.
