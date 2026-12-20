#!/usr/bin/env bash
# Phase B static ECP5 board flow for ULX3S-85F (LFE5U-85F-6BG381C):
#   Yosys synth_ecp5 -> nextpnr-ecp5 (board LPF) -> ecppack
#
# Usage:
#   bash sim/run_ecp5.sh                 # default extension = noext
#   EXT=mmldiv64 bash sim/run_ecp5.sh    # static mmldiv64 extension bitstream
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD="$ROOT/sim/build"
TISA="$ROOT/eMIPS_Sources/TISA"
EXT="${EXT:-noext}"
outbase="mips_ecp5_phaseb"
if [ "$EXT" != "noext" ]; then outbase="mips_ecp5_phaseb_${EXT}"; fi
mkdir -p "$BUILD"

if [ -f /opt/oss-cad-suite/environment ]; then
    # shellcheck disable=SC1091
    source /opt/oss-cad-suite/environment >/dev/null 2>&1 || true
fi
for tool in yosys nextpnr-ecp5 ecppack; do
    command -v "$tool" >/dev/null || { echo "$tool not found" >&2; exit 1; }
done
"$ROOT/sim/ensure_boot_hex.sh"

# Phase B replaces these read-only TISA files with explicit logic/mux copies
# in rtl/ecp5/tisa/ and uses ECP5-specific clock/memory/top files.
patched="blockram_controller extension_controller flash_controller gpio_controller interrupt_controller power_management_controller sram_controller sysace_controller timer_controller usart_controller memory_controller tomem tocp0 toif toma torg towb"
excluded="$patched TISA_black_box fifo registerblock fifo_ICE sram_bridge sram_interface giano_controller flash_controller flash_bridge flash_interface sysace_controller sysace_bridge sysace_interface"

files=()
for f in "$TISA"/*.v; do
    base="$(basename "$f" .v)"
    case " $excluded " in
        *" $base "*) continue ;;
    esac
    files+=("$f")
done
for f in "$ROOT/rtl/ecp5/tisa"/*.v; do
    files+=("$f")
done
files+=(
    "$ROOT/sim/models/fifo_ICE_fixed.v"
    "$ROOT/rtl/mem/bram_wrap.v"
    "$ROOT/rtl/ecp5/mem/blockram_br.v"
    "$ROOT/rtl/ecp5/mem/sram_bridge.v"
    "$ROOT/rtl/ecp5/top/pll_50_10.v"
    "$ROOT/rtl/ecp5/top/top_dcm_ecp5.v"
    "$ROOT/rtl/ecp5/top/MIPSPL_ECP5.v"
)

ext_includes=()
if [ "$EXT" = "noext" ]; then
    files+=("$ROOT/rtl/ecp5/ext/extension0_noext.v")
elif [ "$EXT" = "mmldiv64" ]; then
    files+=(
        "$ROOT/eMIPS_Sources/Extensions/mmldiv64/extension0_mmlite_div64.v"
        "$ROOT/eMIPS_Sources/Extensions/mmldiv64/mmlite_div64.v"
    )
    ext_includes+=(-I"$ROOT/eMIPS_Sources/Extensions/mmldiv64")
elif [ "$EXT" = "generated" ]; then
    EXT_V="${EXT_V:?EXT=generated requires EXT_V=/path/to/generated_extension0.v}"
    [ -f "$EXT_V" ] || { echo "generated extension file not found: $EXT_V" >&2; exit 1; }
    files+=("$EXT_V")
else
    echo "unknown EXT '$EXT' (use noext, mmldiv64, or generated with EXT_V=...)" >&2
    exit 1
fi

cd "$ROOT"
echo "[1/4] Yosys synth_ecp5 (top=MIPSPL_ECP5, extension=$EXT)"
yosys -p "read_verilog -I $TISA ${ext_includes[*]:-} ${files[*]}; synth_ecp5 -top MIPSPL_ECP5 -json $BUILD/${outbase}.json" \
    > "$BUILD/yosys_ecp5_phaseb_${EXT}.log" 2>&1 || { tail -40 "$BUILD/yosys_ecp5_phaseb_${EXT}.log" >&2; exit 1; }
grep -E 'Found and reported|DP16KD|EHXPLLL|Number of cells|LUT4|TRELLIS_FF' "$BUILD/yosys_ecp5_phaseb_${EXT}.log" | tail -12 || true
echo "      log: $BUILD/yosys_ecp5_phaseb_${EXT}.log"
ls -lh "$BUILD/${outbase}.json"

echo "[2/4] nextpnr-ecp5 (LFE5U-85F CABGA381 speed 6, ULX3S LPF)"
nextpnr-ecp5 --85k --package CABGA381 --speed 6 \
    --json "$BUILD/${outbase}.json" \
    --lpf "$ROOT/rtl/ecp5/top/ulx3s_85f.lpf" \
    --freq 50 \
    --textcfg "$BUILD/${outbase}.config" \
    --report "$BUILD/${outbase}_report.json" \
    > "$BUILD/nextpnr_ecp5_phaseb_${EXT}.log" 2>&1 || { tail -60 "$BUILD/nextpnr_ecp5_phaseb_${EXT}.log" >&2; exit 1; }
echo "      log: $BUILD/nextpnr_ecp5_phaseb_${EXT}.log"
grep -E 'Total LUT4s|Total DFFs|Total DP16KD|TRELLIS_IO|Max frequency|Program finished' "$BUILD/nextpnr_ecp5_phaseb_${EXT}.log" || true

echo "[3/4] ecppack"
ecppack "$BUILD/${outbase}.config" "$BUILD/${outbase}.bit"
ls -lh "$BUILD/${outbase}.bit"

echo "[4/4] done: $BUILD/${outbase}.bit"
echo "Program on ULX3S SRAM: openFPGALoader -b ulx3s $BUILD/${outbase}.bit"
