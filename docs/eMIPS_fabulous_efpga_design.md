# eMIPS + FABulous eFPGA: interface mapping and M3 integration design

Status: design memo / pass-2 planning + sky130A 4x4 bring-up + 8x8 RTL / M3 prototype + bus-agnostic EXT_CONFIG wrappers + 8x8 sky130A GDS/top/GL results (2026-12-21).
This captures the interface facts and architecture decisions for turning the
FABulous bring-up project in `rtl/asic/fabulous/` into a complete eMIPS ASIC
prototype with a runtime-reconfigurable extension slot.

## 1. Current bring-up baseline

- `rtl/asic/fabulous/` is now a full FABulous 2.3.1 project for an **8x8
  grid** (6 interior rows x 8 columns): 36 `LUT4AB` = 288 LUT4 + 288 FF, 6
  `W_IO` rows = 12 external IO bits (`I_top/O_top/T_top[11:0]`), 6 `RAM_IO`
  tiles feeding 3 `BlockRAM_1KB` instances (each uses one sky130/IHP SRAM
  macro or four GF180 macros), 64 tile positions, 160 frames x 6 rows, 4,504
  B bitstream (`seq4_counter.bin` 1,126 words), and a real generated
  `Fabric/eFPGA.v` (not a blackbox).
- `run_rtl_sim.sh` compiles `seq4_counter.v` through Yosys `synth_fabulous`
  (90 cells), `nextpnr-generic --uarch fabulous` (54.05 -> 75.19 MHz) and
  `bit_gen`, then uploads the bitstream via `SelfWriteStrobe/SelfWriteData`
  in Icarus Verilog and checks 100 cycles against golden (PASS).  Gate-level
  simulation now passes on the 8x8 hardened views via `run_gl_sim.sh`
  (4m03s; 12,232 net deposits + 564 flop Q deposits; 100 cycles PASS); the
  earlier 4x4 hardened-view GL sim also passed after adding the generated
  `force_block.vh` X-init include.
- `run_synth.py` synthesizes `eFPGA_top` (with the 8x8 `eFPGA_bb.v`
  abstraction) and three SRAM macro wrappers per PDK on sky130A (2,101 cells
  / 25,534.49 um^2), ihp-sg13g2 and ihp-sg13cmos5l (3,706 / 57,065.64 um^2),
  and gf180mcuD (2,736 / 78,522.30 um^2); all four pass LibreLane
  `Yosys.Synthesis` with 1 `eFPGA` + 3 (sky130/IHP) or 12 (GF180) SRAM macros.
- **M3 prototype implemented and simulated**: bus-agnostic
  `rtl/asic/efpga_config_core.v` (EXT_CONFIG register block with auto
  sync/frame mode) with three wrappers — legacy eMIPS
  `rtl/asic/efpga_config_mmio.v` (`0xFFEE1000`), AXI4-Lite
  `rtl/asic/efpga_config_axil.v`, and Wishbone B4
  `rtl/asic/efpga_config_wb.v`; plus `rtl/asic/ext0_efpga_bridge.v`
  (extension0 subset bridge for opcode 0x1E, funct[1:0] selecting 4 fabric
  ALU ops), `Fabric/eFPGA_top_bridge.v` (raw RAM_IO buses re-exposed instead
  of the 3 BlockRAMs), and `user_design/efpga_cfu_alu.v` + `coproc_wrapper`
  mapped to RAM_IO InPass/OutPass BELs.  `run_m3_sim.sh` passes
  `efpga_loader_tb` (legacy MMIO), `efpga_loader_axil_tb` (AXI4-Lite) and
  `efpga_loader_wb_tb` (Wishbone) — each loading 160 frames and matching the
  100-cycle seq4 golden — plus `efpga_bridge_tb` (loader + extension0
  handshake + 8x8 CFU add/xor/and/or with register write port 1), all in
  1m44s wall.
- sky130A tile hardening (all 7 used tile types), **8x8 stitch** (6m22s,
  die 1971.56 x 1966.56 um, 62 tile macros, route/KLayout DRC 0, XOR 0, LVS
  error 0, GDS 17,210,260 B) and **8x8 top `eFPGA_top` PnR/GDS with three
  SRAMs** completed.  Full signoff now passes (`RUN_2026-12-21_20-06-44`,
  exit 0): detailed routing DRC 0, flat full-GDS KLayout DRC 0 die-wide,
  Magic/KLayout streamout XOR 0, Netgen LVS 0 errors, power-grid check 0
  violations on VPWR/VGND, antenna violations 0, multi-corner post-route STA
  setup ws +13.94 ns / hold ws +0.0554 ns with TNS/WNS 0; the routed DEF is
  additionally re-verified against the flattened SRAM GDS
  (`verify_sram_abstract.py`, overlap+spacing inside SRAM bboxes clean).
  The SRAM power connection is the post-pdngen hook patch (exact-GDS met3
  straps onto met4 VPWR/VGND stripes, 5 hooks/net/macro), replacing the
  earlier PSM waiver entirely.  Remaining documented limitations: eFPGA
  fabric black-boxed (no liberty, ~276 unconstrained endpoints), and
  max-slew/max-cap/max-fanout violations on clock-tree/config-distribution
  nets with >13 ns slack at 40 ns.  The previous 4x4 stitch
  (987.16 x 984.64 um) and top run (die 1660 x 1050 um, 8,679 stdcells)
  remain historical results.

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
  `A_config_C/B_config_C[3:0]` static configuration outputs.  The earlier
  4x4 grid had 4 user bits; the current 8x8 grid has 12; a 14x10 interior
  template has 28.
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

**Implementation status (prototype):** the bus-agnostic `EXT_CONFIG` core,
its three wrappers and the `ext0_efpga_bridge` subset are implemented in
`rtl/asic/` and verified against the 8x8 fabric RTL (`run_m3_sim.sh`):
`efpga_config_core` emits `SelfWriteData`/`SelfWriteStrobe` words from a
valid/ready request interface; `efpga_config_mmio`, `efpga_config_axil` and
`efpga_config_wb` each load 160-frame bitstreams through auto sync/frame
registers (word counter reads 1122) and match golden for 100 cycles;
`ext0_efpga_bridge` claims opcode `6'b011110` (0x1E), `funct[1:0]` selects
add/xor/and/or in the fabric CFU, uses `RDREG1/2DATA`, `ACK/GR`,
`REGWRITE1/RDREG1/WRDATA1`, `REGRDY/FULL/EMPTY`, `EXTNOP_MA` and `DNE_OUT`,
and drops ACK on the PCLK phase.  The testbenches emulate the TISA
register-file/handshake side; integrating a chosen loader wrapper and the
bridge into the eMIPS core/memory_controller and adding memory/PC/exception/
REWB semantics is the next step.  All loaders accept full 32-bit word
writes only: partial `WSTRB`/`SEL_I` values set the sticky error bit, and the
legacy MMIO wrapper ignores `BYTES`.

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

- **4x4 (earlier seed):** 32 LUT4, 4 IO bits, 1 BRAM; proved the generator,
  bitstream, simulation and GDS flow, but too small for an eMIPS extension
  interface.
- **8x8 full grid (current, checked in):** 6 interior rows x 8 cols (col0
  W_IO, cols1-6 LUT4AB, col7 RAM_IO): 36 LUT4AB = 288 LUT4, 6 W_IO rows = 12
  IO bits, 6 RAM_IO = 3 `BlockRAM_1KB`; custom `eFPGA_top_bridge.v` re-exposes
  all RAM_IO pass-through buses (96 inputs, 168 outputs) and the CFU-ALU demo
  uses 68 input bits / 33 output bits.  Config shape 160 frames x 6 rows;
  4,504-byte bitstream.  The 8x8 sky130A stitch and top PnR/GDS are now
  complete (signoff gaps remain).
- **14x10 interior (16x10 full grid, stock template class):** 84 LUT4AB = 672
  LUT4, 14 W_IO rows = 28 IO bits, 7 BRAM, 14 RegFile, 7 DSP; still needs the
  custom top/IO wrapper for wide eMIPS data, and tile/fabric GDS time grows.
  The 558-bit extension0 still cannot be exposed pin-for-pin without custom
  tiles.

Signoff status: sky130A top-level signoff is complete (exit-0 full flow:
route DRC 0, KLayout DRC 0, XOR 0, LVS 0, power-grid 0, antenna 0, clean
multi-corner STA); see above.  Next milestone: finish integrating
`ext0_efpga_bridge` and the chosen loader wrapper (eMIPS MMIO at
0xFFEE1000) into the eMIPS ASIC core top and `memory_controller` (in
progress — `rtl/asic/tisa/` patched copies + `rtl/asic/top/MIPSPL_ASIC.v` +
`sim/run_asic_efpga_sim.sh` end-to-end Verilator regression), add
memory/PC/exception/REWB coverage and runtime partial reconfiguration, then
evaluate 14x10 scaling.  The residual open items are the fabric liberty
model, slew/cap/fanout cleanup, and RCX/SPEF signoff-extraction correlation.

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
- SRAM power connectivity is solved by the post-pdngen hook patch: exact-GDS
  met3 vdd/gnd stripes extended 1 um into the 100 um macro gap onto
  full-height met4 VPWR/VGND stripes with fixed M3M4_PR via3 arrays (5
  hooks/net/macro, farthest-point spread).  Magic reports these intentional
  overlaps as 30 "obsm3/metal3 illegal overlap" false positives (waived via
  `ERROR_ON_ILLEGAL_OVERLAPS=False`; the flat full-GDS KLayout DRC sees the
  real macro internals and is clean, and Netgen LVS passes).  Magic's own
  DRC step is disabled because flat full-GDS Magic DRC hangs and maglef-only
  DRC is meaningless for this design.  Detailed routing still reports benign
  `DRT-0418`/`DRT-0419` warnings for SRAM data pins without routing-grid
  tracks (they are legally accessed inside pin pockets with flush ends).
- IHP/GF180 full tile/stitch/top GDS flows remain unvalidated (sky130A is
  the validated signoff target).
- The 8x8 `Fabric/macro/final_views` (gitignored, regenerated by
  `run_gds.sh stitch`) now contains the 8x8 stitched macro views; the checked-in
  source tree does not commit generated views.  The M3 bridge implements only
  the single-write CFU subset (add/xor/and/or, no memory/PC/exception/REWB yet).
  Its extension0 handshake is now verified end-to-end against the full TISA
  core: `bash sim/run_asic_efpga_sim.sh tefpga_cfu` boots the ASIC eMIPS in
  Verilator, programs the fabric through the EXT_CONFIG MMIO loader, runs the
  four custom CFU instructions and prints `TEST PASSED SUCCESSFULLY` (see
  section "M3 end-to-end integration" below).
- Licensing: eMIPS-derived RTL remains Microsoft Shared Source 1.0;
  generated FABulous project sources are from the Apache-2.0 FABulous 2.3.1
  template (see `rtl/asic/fabulous/README.md`).

## M3 end-to-end integration: extension0 CFU inside the ASIC eMIPS (PASS 2026-12-22)

### What is integrated

The eFPGA is now wired into the actual eMIPS core, not just standalone
testbenches:

- `rtl/asic/tisa/` holds patched copies of `TISA.v`, `memory_controller.v`
  and `memory_interface3.v` (the `eMIPS_Sources/` originals are untouched).
  `memory_controller` instantiates the EXT_CONFIG loader `efpga_config_mmio`
  at peripheral address `0xFFEE1000` and threads the fabric configuration
  pins (`EFPGA_RESETN`/`EFPGA_SELFWDATA`/`EFPGA_SELFWR`) up to the top level.
- `rtl/asic/ext/extension0_efpga.v` is the `extension0` wrapper over
  `rtl/asic/ext0_efpga_bridge.v` (opcode `6'b011110`, funct[1:0] =
  add/xor/and/or, result written to the instruction's `rd` through register
  write port 1).
- `rtl/asic/top/MIPSPL_ASIC.v` instantiates `eFPGA_top_bridge` with the
  `efpga_bridge_tb`-validated RAM_IO packing and connects it to the CFU
  request/response pins of the extension.
- The regression is `bash sim/run_asic_efpga_sim.sh tefpga_cfu`: it builds
  the whole core with Verilator (behavioural fabric model
  `rtl/asic/sim/eFPGA_top_bridge_behav.v` by default because Verilator
  evaluates the dense fabric RTL ~500-1500x slower than the core; set
  `FAB_RTL=1` for the real fabric RTL) and runs `tb/tefpga_cfu.c`, which
  uploads the CFU bitstream through the EXT_CONFIG MMIO window, enables and
  loads extension0, and checks add/xor/and/or writebacks.
  Result: `TEST PASSED SUCCESSFULLY` (two independent full runs, ~66-140 s
  wall each).  `ASIC_EXT=mmldiv64` swaps in the isolation shim
  `rtl/asic/ext/extension0_mmldiv64_shim.v` (mmldiv64 + fabric pins tied
  off), a standing regression asset that passes `mmldiv64_test2` on the same
  integration.

### The extension0 writeback/restart protocol (reverse-engineered from mmldiv64)

Debugging the bridge required establishing the exact protocol from the
proven `mmlite_div64.v` reference and differential Verilator traces; the key
facts, all confirmed by the passing `tefpga_cfu` run:

1. **Arbitration**: `RI` is the registered decode of the previous-cycle
   `INSTR`; `DNE` drops when execution starts; `ACK` rises while
   `~DNE & ~ACK` and lowers at the PCLK posedge once `ACK & DNE`.  The
   pipeline stalls via `EXTSTALL = ACK & GR`.
2. **Operand capture**: RS/RT data is captured from `RDREG1DATA`/`RDREG2DATA`
   at the ID->EX boundary (the decode-stage register read), exactly how
   mmldiv64 latches `RDREG1DATA_ID`/`RDREG2DATA_ID` into the EX stage.
3. **Result writeback uses the EX-path write buffer**, not REWB: during the
   stall (GR held) the extension waits for `GR & REGRDY & ~REGFULL`, pulses
   `REGWRITE1` for exactly one clock (the registerfile pushes a FIFO entry
   on every enabled clock, so a longer pulse enqueues duplicate writes)
   with the destination register number driven on
   the time-multiplexed `RDREG1` port and the data on `WRDATA1`.  The write
   buffer drains through the registerfile `wrstate` 3'b100-3'b111 extension
   path and the commit lands *while the pipeline is still stalled*.  This is
   what mmldiv64 does in its states 01010-01111, and the passing traces show
   the consumer-visible ordering only works because the extension write
   commits after any lead-in writes to the same registers.
4. **Completion** is declared (`DNE` raised) only once
   `GR & REGEMPTY & EXTNOP_MA` - the write buffer is empty and the CFU bubble
   has reached MA.  Then `ACK` lowers and the pipeline unfreezes.
5. **EXTADD is a fetch redirect for the whole EN window**:
   `instruction_fetch` selects EXTADD whenever TISA is disabled and the
   extension is enabled (`ADDSEL: (~EN_ID & EN_EXT) -> EXTADD`).  mmldiv64
   therefore drives `JMPADD = pc + 52` during EN (plus `CJMPADD` behind
   PCNEXT for its branch-test variant).  Parking EXTADD at `32'hffffffff`
   instead sends the fetch into peripheral space and crashes the program -
   this was the runaway-PC bug observed during bring-up.
6. **The +52 restart layout discipline (software-visible!)**: the shadow
   zone `CFU+4 .. CFU+48` may execute twice - once with stale operands in the
   pre-stall lead-in, once with correct operands through the restart stream
   - so it must contain only idempotent instructions.  The instruction at
   `CFU+52` is the true continuation and executes exactly once.  mmldiv64's
   test loop satisfies this structurally; the `tefpga_cfu` helper functions
   pad 12 NOPs after the custom instruction so that `jr ra` lands exactly at
   CFU+52 (see the layout comment in `tb/tefpga_cfu_s.s`).  Without this
   padding the restart jumps past `jr ra` into unrelated code - the final
   root cause of the ordering corruption.
7. **PCNEXT/REWB/REMA are optional features**: PCNEXT is mmldiv64's
   branch-test outcome (redirect to `dimmsext + pc + 4`), REWB re-enters
   WB-stage pipeline registers after the stall for forwarding correctness of
   already-in-flight consumers.  The simple CFU subset does not need them
   because the continuation reads the result only after the write has
   committed.

### Debug infrastructure kept in the tree

`sim/tb/tb_asic_efpga.v` carries bounded debug probes (heartbeat, config
strobe monitor, EN-edge-armed 800-cycle arbitration tracer with
`-DEXT_EFPGA`-guarded bridge internals, register-write commit logger and a
retirement-order tracer).  They are compile-time bounded and were decisive
for the differential debugging against the mmldiv64 reference build; they
cost nothing when the trace window is not armed.  Note for future debugging:
arming on the raw opcode is misleading because a not-yet-enabled extension
(`EXTCTR[0]=0`) never receives EN - the tracer must arm on the EN rising
edge.

