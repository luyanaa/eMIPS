# Memory wrappers (`rtl/mem/`)

Two interchangeable single-port synchronous SRAM wrappers share the same
logical interface:

```verilog
module <wrap> #(
    parameter integer ADDR_WIDTH = 22,
    parameter integer DATA_WIDTH = 32,
    parameter integer BYTE_WIDTH = DATA_WIDTH / 8,
    parameter         INIT_FILE  = ""   // optional $readmemh image
)(
    input  wire                    clk,
    input  wire                    ce,     // chip enable, active high
    input  wire                    we,     // write enable, active high
    input  wire [BYTE_WIDTH-1:0]   bwe,    // byte write enables, active high
    input  wire [ADDR_WIDTH-1:0]   addr,
    input  wire [DATA_WIDTH-1:0]   din,
    output     [DATA_WIDTH-1:0]    dout   // 1-cycle read latency
);
```

- `sram_macro_wrap.v` — **ASIC SRAM macro wrapper**.
  Adapts the active-high logical interface to the usual macro pin polarity
  (`CEN`, `WEN`, `BWEN` active-low, `A`, `D`, `Q`) and instantiates
  `sram_macro_model`, a behavioral single-port synchronous SRAM macro model
  with byte write enables and optional `$readmemh` initialization.  In an ASIC
  implementation replace the `sram_macro_model` instance with the chosen PDK
  macro (e.g. sky130_sram_macros / OpenRAM / IHP SG13G2) with matching geometry
  and pin polarity.
- `bram_wrap.v` — **FPGA block RAM wrapper**.
  Same interface; the array is written with `(* ram_style = "block" *)` and a
  single synchronous read/write port with per-byte write enables.  Verified to
  infer `DP16KD` on ECP5 with Yosys `synth_ecp5` (e.g. 256×32 → 1 DP16KD).

In simulation, `sim/models/sram_bridge_wrap.v` replaces the external ZBT SRAM
path (`sram_bridge` + `sram_interface`) and instantiates one of these wrappers:

- default → `sram_macro_wrap` (ASIC macro behavioral model)
- `+define+SRAM_USE_BRAM` → `bram_wrap` (FPGA block RAM)
- `+define+SRAM_PRELOAD` → initialize from `sim/build/prog_preload.hex`
