#!/usr/bin/env bash
# Verilator lint + bootloader smoke test for the eMIPS v1.1 RTL.
# Run from anywhere; paths are resolved relative to the repo root.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD="$ROOT/sim/build"
TISA="$ROOT/eMIPS_Sources/TISA"
mkdir -p "$BUILD"

if [ -f /opt/oss-cad-suite/environment ]; then
    # Prefer the known-good OSS CAD Suite Verilator when available.
    # shellcheck disable=SC1091
    source /opt/oss-cad-suite/environment >/dev/null 2>&1 || true
fi
command -v verilator >/dev/null || { echo "verilator not found" >&2; exit 1; }
"$ROOT/sim/ensure_boot_hex.sh"

files=()
for f in "$TISA"/*.v; do
    case "$(basename "$f")" in
        TISA_black_box.v|fifo.v|registerblock.v|fifo_ICE.v|sram_bridge.v|sram_interface.v|giano_controller.v)
            continue ;;
    esac
    files+=("$f")
done
files+=(
    "$ROOT/sim/models/fifo_ICE_fixed.v"
    "$ROOT/sim/models/blockram_br.v"
    "$ROOT/sim/models/sram_bridge_wrap.v"
    "$ROOT/rtl/mem/sram_macro_wrap.v"
    "$ROOT/rtl/mem/bram_wrap.v"
    "$ROOT/eMIPS_Sources/Top/MIPSPL_FPGA3.v"
    "$ROOT/eMIPS_Sources/Top/bus_macros_nonpr.v"
    "$ROOT/eMIPS_Sources/Top/top_dcm_ice.v"
    "$ROOT/eMIPS_Sources/Top/iobuf4_ice.v"
    "$ROOT/eMIPS_Sources/Top/iobuf16_ice.v"
    "$ROOT/eMIPS_Sources/Top/iobuf32_ice.v"
    "$ROOT/eMIPS_Sources/Extensions/noext/extension0_noext.v"
)

common_flags=(
    --timing
    -Wno-fatal
    -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC -Wno-UNOPTFLAT -Wno-CASEINCOMPLETE
    -Wno-LATCH -Wno-MULTIDRIVEN -Wno-BLKANDNBLK -Wno-COMBDLY
    -Wno-INITIALDLY -Wno-TIMESCALEMOD -Wno-DECLFILENAME -Wno-SYNCASYNCNET
    -Wno-MODDUP -Wno-PINMISSING -Wno-CMPCONST
)

echo "[1/3] Verilator lint (TISA + MIPSPL_FPGA3, noext extension)"
verilator --lint-only "${common_flags[@]}" \
    --top-module MIPSPL_FPGA3 -I"$TISA" "${files[@]}" \
    > "$BUILD/verilator_lint.log" 2>&1
echo "      lint log: $BUILD/verilator_lint.log"
grep -E '^%Error' "$BUILD/verilator_lint.log" && exit 1 || true
grep -E '^%Warning' "$BUILD/verilator_lint.log" | sed 's/:.*//' | sort | uniq -c || true

echo "[2/3] Verilator build (tb_boot)"
verilator --binary "${common_flags[@]}" \
    --top-module tb_boot -I"$TISA" "${files[@]}" "$ROOT/sim/tb/tb_boot.v" \
    --Mdir "$BUILD/obj_dir" -o sim_boot \
    > "$BUILD/verilator_build.log" 2>&1
echo "      build log: $BUILD/verilator_build.log"

echo "[3/3] Run bootloader smoke test"
cd "$ROOT"
"$BUILD/obj_dir/sim_boot"
