#!/usr/bin/env bash
# Run gate-level simulation of the 8x8 sky130A hardened fabric for the
# seq4_counter user design.
#
# Prerequisites:
#   - hardened fabric and tile netlists under Fabric/macro/final_views and
#     Tile/*/macro/final_views (produced by run_gds.sh stitch/all);
#   - user_design/seq4_counter.bin (produced by compile_design; this script
#     runs it if missing);
#   - Icarus Verilog/vvp, Python 3 and the sky130A sky130_fd_sc_hd Verilog
#     simulation models (under FAB_PDK_ROOT or ~/.ciel).
#
# The script generates force_block.vh with Test/gen_gl_xinit.py, compiles the
# behavioural config wrapper + hardened fabric netlist + tile netlists + PDK
# cell models, and runs Test/seq4_counter_tb.v with -DGL_SIM.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FAB="${FABULOUS:-FABulous}"
PDK="${FAB_PDK:-sky130A}"

if [[ "$PDK" != "sky130A" ]]; then
    echo "error: run_gl_sim.sh currently supports sky130A only (got '$PDK')" >&2
    exit 2
fi
if ! command -v "$FAB" >/dev/null 2>&1 && [[ ! -x "$FAB" ]]; then
    echo "error: FABulous CLI '$FAB' not found; install FABulous-FPGA 2.3.1 or set FABULOUS=..." >&2
    exit 2
fi
for tool in iverilog vvp python3; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "error: required tool '$tool' not found on PATH" >&2
        exit 2
    fi
done

FINAL_VIEWS="$HERE/Fabric/macro/final_views"
if [[ ! -f "$FINAL_VIEWS/nl/eFPGA.nl.v" ]]; then
    echo "error: hardened fabric netlist not found: $FINAL_VIEWS/nl/eFPGA.nl.v" >&2
    echo "       run rtl/asic/fabulous/run_gds.sh stitch first" >&2
    exit 2
fi
if ! compgen -G "$HERE/Tile/*/macro/final_views/nl/*.nl.v" >/dev/null; then
    echo "error: no hardened tile netlists under Tile/*/macro/final_views/nl/" >&2
    exit 2
fi

PDK_ROOT="${FAB_PDK_ROOT:-$HOME/.ciel}"
SDK_V="$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/verilog"
CELL_V="$SDK_V/sky130_fd_sc_hd.v"
PRIM_V="$SDK_V/primitives.v"
for f in "$CELL_V" "$PRIM_V"; do
    if [[ ! -f "$f" ]]; then
        echo "error: sky130 sim model not found: $f" >&2
        echo "       set FAB_PDK_ROOT to a CIEL-style PDK root" >&2
        exit 2
    fi
done

# RTL flow does not need a PDK lookup, but GL sim needs the PDK cell models.
if [[ ! -s "$HERE/user_design/seq4_counter.bin" ]]; then
    "$FAB" -p "$HERE" run "compile_design ./user_design/seq4_counter.v"
fi

BUILD="$HERE/Test/build"
mkdir -p "$BUILD"
python3 "$HERE/Test/makehex.py" \
    "$HERE/user_design/seq4_counter.bin" 16384 "$BUILD/seq4_counter.hex"
python3 "$HERE/Test/gen_gl_xinit.py" \
    --efpga "$FINAL_VIEWS/nl/eFPGA.nl.v" \
    --tile-dir "$HERE/Tile" \
    --pdk "$PDK" \
    --top-inst top_i.eFPGA_inst \
    --trigger config_done \
    --out "$BUILD/force_block.vh"

# Behavioural wrappers (everything except the behavioural fabric core eFPGA.v)
# plus the repo-local SRAM port-adapter model, the hardened fabric netlist and
# tile netlists, and the PDK cell simulation models.
GL_SOURCES=()
while IFS= read -r f; do
    GL_SOURCES+=("$f")
done < <(find "$HERE/Fabric" -maxdepth 1 -name '*.v' ! -name 'eFPGA.v' -print | sort)
GL_SOURCES+=("$HERE/wrappers/sram_macro_behav.v")
GL_SOURCES+=("$FINAL_VIEWS/nl/eFPGA.nl.v")
while IFS= read -r f; do
    GL_SOURCES+=("$f")
done < <(find "$HERE/Tile" -path '*/macro/final_views/nl/*.nl.v' -print | sort)
GL_SOURCES+=("$CELL_V" "$PRIM_V")

echo '+timescale+1ns/1ps' > "$BUILD/gl_timescale.f"
iverilog -g2012 -gspecify -DGL_SIM \
    -f "$BUILD/gl_timescale.f" \
    -I "$BUILD" \
    -s seq4_counter_tb \
    -o "$BUILD/seq4_counter_gl.vvp" \
    "${GL_SOURCES[@]}" \
    "$HERE/user_design/seq4_counter.v" \
    "$HERE/Test/seq4_counter_tb.v"
vvp "$BUILD/seq4_counter_gl.vvp" \
    +bitstream_hex="$BUILD/seq4_counter.hex"
