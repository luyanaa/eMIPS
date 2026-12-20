# eMIPS + FABulous eFPGA: interface mapping and M3 integration design

Status: design memo / pass-2 planning + sky130A bring-up results (2026-12-21).
This captures the interface facts and architecture decisions for turning the
FABulous bring-up project in `rtl/asic/fabulous/` into a complete eMIPS ASIC
prototype with a runtime-reconfigurable extension slot.

## 1. Current bring-up baseline

- `rtl/asic/fabulous/` is a full FABulous 2.3.1 project for a 4x4 grid:
  4 `LUT4AB` tiles = 32 LUT4 + 32 FF, 2 `RAM_IO` tiles feeding one
  `BlockRAM_1KB`, 4 external user IO bits (`I_top/O_top/T_top[3:0]`), and a
  real generated `Fabric/eFPGA.v` (not a blackbox).
- `run_rtl_sim.sh` compiles `seq4_counter.v` through Yosys `synth_fabulous`,
  `nextpnr-generic --uarch fabulous` and `bit_gen`, then uploads the real
  bitstream via `SelfWriteStrobe/SelfWriteData` in Icarus Verilog and checks
  100 cycles against a golden model (PASS).  Repeated runs are byte-identical.
  Gate-level simulation of the hardened tile/fabric netlists also passes
  (`PASS` for 100 cycles; 50.6 s) after including the generated
  `force_block.vh` X-init in `Test/seq4_counter_tb.v` under `GL_SIM`
  (2,164 net deposits + 124 flop Q deposits; the test used the temporary
  FABulous project sandbox with `sram_macro_behav.v`).
- `run_synth.py` synthesizes `eFPGA_top` (with `eFPGA` abstracted by
  `eFPGA_bb.v`) and the SRAM macro wrapper on sky130A, ihp-sg13g2,
  ihp-sg13cmos5l and gf180mcuD (all four pass LibreLane `Yosys.Synthesis`).
- sky130A tile hardening (all 7 used tile types) and `gen_macro stitch`
  (4x4 `eFPGA` macro 987.16 x 984.64 um) completed with DRC/LVS/XOR = 0.
  `run_asic_top.py` completed `eFPGA_top` through `Magic.StreamOut`: die
  1660 x 1050 um, 8,679 standard cells (30,593.1 um^2) + 2 macros, route DRC
  0, antenna 0, setup/hold violations 0 (mid-PnR STA +18.1065 ns / +0.108927
  ns), 13 max-slew violations; final GDS 38,925,602 B.  Bring-up caveats:
  RCX/SPEF/IRDrop and `STAPostPNR` are disabled locally, the fabric has no
  liberty model, and PSM still reports 470,835 unconnected SRAM macro power
  shapes (waived via `ERROR_ON_PDN_VIOLATIONS=False`; see the research report
  §3.6 for details and the required tapeout fix).

## 2. Why the stock fabric boundary cannot carry extension0 directly

The eMIPS extension0 slot (`rtl/ecp5/ext/extension0_noext.v`) exposes about
**558 signal bits**:

| Group | Bits | Examples |
|---|---:|---|
| Clock/reset/control | ~32 | `CLK`, `PCLK`, `RESET`, `EN`, `ENEXT`, `GR`, `LDEXT`, `EXTCLK_EN`, `RI`, `ACK`, `PCNEXT`, `REMA`, `REWB`, `EXCEXT`, ... |
| Instruction/PC/exception | 112 | `INSTR[31:0]`, `PC[31:0]`, `EXTADD[31:0]`, exception/re-entry controls |
| Register file 4R2W + monitor | 293 | `RDREG1..4DATA[31:0]`, `RDREG1..4[4:0]`, `WRDATA1/2[31:0]`, `WRREG1/2_RG[4:0]`, `REGWRITE1/2`, `REGRDY/REGEMPTY/REGFULL` |
| Memory/peripheral | 136 | `MADDR_IN/OUT`, `MDATA_IN/OUT`, `MDATA_VLD_IN`, `OE/WE/MOE/MWE`, `BYTES`, ... |

Stock FABulous 2.3.1 tiles have no `CPU_IF`/`CPU_IRQ`/`WARMBOOT` tile in the
wheel/template.  Their only user-facing boundary resources are:

- `W_IO`: **2 bidirectional user bits per interior row** (`A`, `B`), plus
  `A_config_C/B_config_C[3:0]` static configuration outputs.  4x4 grid has
  4 user bits; 8x8 grid has 12; 14x10 interior template has 28.
- `RAM_IO`: 16 pass-through input bits + 28 output bits per `RAM_IO` tile
  (4-bit nibble groups) and 4 config-access bits.  In stock `eFPGA_top` these
  are wired internally to `BlockRAM_1KB`, not exposed at the top ports.
- `LUT4AB`, `RegFile` (32x4, 2R1W, 4-bit wide), `DSP` (MULADD pair): no
  external user ports; reachable through the switch matrix.

Consequences:

1. A direct 4R2W / full-pipeline extension0 mapping is impossible without
   custom tiles (`EXT_IF`, `EXT_RF`, `EXT_STATE`) or a hard adapter.
2. `RAM_IO` pass-throughs can be re-exposed in a custom top wrapper (not a
   new tile) to give a clean 32-bit/56-bit fabric boundary; one `RAM_IO` pair
   is enough for a 32-bit operand path, while other pairs can stay connected
   to `BlockRAM_1KB`.
3. eFPGA configuration is a word-serial stream on
   `SelfWriteData[31:0]` + `SelfWriteStrobe`: sync header `32'hFAB0FAB1`,
   frame-address word (`[31:27]` column, `[19:0]` one-hot frame strobe, bit
   `20` desync on abort), then `NumberOfRows` row data words per frame.
   `ConfigWrite*`, `FrameAddressRegister`, `RowSelect` and `LongFrameStrobe`
   are internal `ConfigFSM` signals, not top-level ports.  The generated
   wrapper has no `done/busy/readback`.
4. UART and BitBang configuration have priority over the parallel port;
   keep `Rx=1` idle and `s_clk/s_data=0` while loading from CPU/MMIO.

## 3. Recommended M3 architecture (stock tiles + hard bridge)

```text
TISA / extension0 slot (558-bit protocol, LDEXT/EXTCLK_EN isolation)
        |
        v
ext0_efpga_bridge (hard RTL in rtl/asic/)
  - owns RI/EN/ACK/GR, PCLK-phase sequencing, DNE, register-write staging
  - maps CFU-style request/response subset to fabric pins:
      req_valid, req_op[?], rs1[31:0], rs2[31:0], rs3/imm,
      resp_done, rd_data[31:0], optional mem_req(we, addr, wdata, rdata),
      irq
  - serializes or exposes only the subset the fabric implements
        |
        v
FABulous fabric core (stock LUT4AB + W_IO + RAM_IO/RegFile/BlockRAM)
  - 8x8 bring-up fabric (288 LUT4, 12 W_IO bits, 3 BRAM, or custom top
    wrapper exposing one RAM_IO 32-bit in / 56-bit out pair)
  - optional larger 14x10-interior fabric (672 LUT4, 7 BRAM, 14 W_IO rows)
        ^
        |
EXT_CONFIG MMIO peripheral (hard RTL, e.g. 0xFFEE1000 region)
  - CFG_CTRL: fabric reset, loader enable/abort, mode, clear
  - CFG_STATUS: busy, frame_done, error, word/frame counter
  - CFG_FRAME_ADDR: column[4:0], frame[19:0], desync
  - CFG_DATA: 32-bit word with one-cycle SelfWriteStrobe; auto sync header
  - optional CFG_FRAME_DATA/ROW/COMMIT for a direct-frame wrapper
```

Why this shape:

- `ext0_efpga_bridge` absorbs the timing-sensitive eMIPS protocol (active-low
  `RI`, `EN/ACK/GR` handshake, `PCLK` sampled by `CLK`, `DNE_OUT`, writeback
  staging, optional `PCNEXT`/`REMA`/`REWB` handling) in ordinary standard-cell
  logic where timing and isolation are straightforward.  Fabric logic sees a
  clean synchronous request/response interface.
- Initially support the `mmldiv64`/CFU-like subset (operand read, register
  result write, optional memory request) and treat `load_return` as a later
  adapter extension (bridge returns an address and the core performs the
  branch), matching the pragmatic recommendation in
  `docs/eMIPS_open_flow_port_addendum.md` §3.5.
- Fabric configuration can be loaded from CPU/SRAM/UART through
  `EXT_CONFIG`; frame-level partial reconfiguration works because frames are
  independently addressable.  Keep the slot isolated (`resetn=0`, `LDEXT=0`,
  `EXTCLK_EN=0`) while writing frames and release after the load completes.
- Reset contract: active-low reset synchronized to core `CLK`; hold fabric
  in reset/blank state during configuration; do not rely on uninitialized
  configuration latches.  `RegFile_32x4` is 4-bit wide with an `initial`
  block and no reset, so use it only for small state after clearing, or keep
  state in `BlockRAM_1KB`/LUT FF.

## 4. Fabric scale decision

- **4x4 (current, committed):** 32 LUT4, 4 IO bits, 1 BRAM; ideal for proving
  the generator, bitstream, simulation and GDS flow, unusable for an eMIPS
  extension interface on its own.
- **8x8 full grid (6 interior rows x 8 cols, W_IO + LUT4AB columns + RAM_IO):**
  36 LUT4AB = 288 LUT4, 6 W_IO rows = 12 IO bits, 3 `BlockRAM_1KB`; good next
  bring-up target if the custom top wrapper re-exposes one RAM_IO pair for
  32-bit data.  Config shape 160 frames x 6 rows; full stream ~4.5 KB.
- **14x10 interior (16x10 full grid, stock template class):** 84 LUT4AB = 672
  LUT4, 14 W_IO rows = 28 IO bits, 7 BRAM, 14 RegFile, 7 DSP; still needs the
  custom top/IO wrapper for wide eMIPS data, and tile/fabric GDS time grows.
  The 558-bit extension0 still cannot be exposed pin-for-pin without custom
  tiles.

Recommended next milestone: scale the checked-in project to 8x8 (or 8x4 first if
GDS run time is limiting), add the RAM_IO re-exposal and bridge/MMIO blocks,
and run full-fabric Verilator tests (bitstream load, counter/mmldiv-like
extension, unload/reload a second frame/bitstream).  In parallel, close the
sky130A top-level signoff gaps (verified SRAM power hook, fabric timing model,
RCX/SPEF STA, DRC/XOR/LVS) rather than treating the 4x4 `Magic.StreamOut` GDS
as a tapeout result.

## 5. Known risks / deferred work

- Custom `EXT_IF/EXT_RF/EXT_STATE` tiles + full 4R2W/PC-reentry fidelity are
  deferred research work; do not block the bridge-based M3 path on them.
- No stock `WARMBOOT`/CPU_IRQ tile; whole-fabric warm boot/SPI multi-slot
  loading is deferred; first loader is MMIO `SelfWrite` (or UART).
- GF180 BlockRAM wrapper is a 4-macro single-port fallback (write priority);
  a true 1RW1R replacement or RAM_IO redesign is needed if GF180 is a primary
  tapeout target.
- Local OpenROAD 26Q3 lacks `set_extraction_rules_file`; sky130 tile/stitch
  runs have RCX/SPEF and IRDrop disabled (`gds_override_sky130.yaml`), and the
  top-level flow additionally skips `STAPostPNR` via `RUN_MCSTA=False`.  Align
  the Nix LibreLane/OpenROAD versions or add an RCX-capable tool for signoff.
- Fabric macro timing views from FABulous tile flows are not a full liberty
  model; the top-level `eFPGA` macro is black-boxed during PnR/STA, and SRAM
  macro timing is only included through its CIEL liberty view.
- Top-level sky130A `run_asic_top.py` currently reaches `Magic.StreamOut` only.
  OpenROAD PSM reports 470,835 unconnected power-grid shapes in the SRAM
  macro's dense 0.38-um met3/met4 ports; the flow uses
  `ERROR_ON_PDN_VIOLATIONS=False` as an explicit bring-up waiver.  A verified
  macro power hook / LEF port cleanup and LVS are required before tapeout;
  adding wide met4 stripes over the SRAM macro shorts alternating vdd/gnd
  stripes and must not be used.
- KLayout/Magic DRC, XOR, Netgen LVS, `--to full`, and IHP/GF180 full
  tile/stitch/top GDS flows have not been validated locally.
- Licensing: eMIPS-derived RTL remains Microsoft Shared Source 1.0;
  generated FABulous project sources are from the Apache-2.0 FABulous 2.3.1
  template (see `rtl/asic/fabulous/README.md`).
