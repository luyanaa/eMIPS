#!/usr/bin/env bash
# Phase B full-UART download test against MIPSPL_ECP5 (no SRAM preload):
# bootloader 'l' -> word count + program image echoed over UART -> 64 KB BRAM
# SRAM window -> program runs and talks over UART.  Default test: techo.bin.
#
# Usage:
#   bash sim/run_ecp5_boot.sh [TEST] [timeout_ms]
#   EXT=mmldiv64 bash sim/run_ecp5_boot.sh techo 500
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD="$ROOT/sim/build"
TISA="$ROOT/eMIPS_Sources/TISA"
TEST="${1:-techo}"
EXT="${EXT:-noext}"
TIMEOUT_MS="${2:-500}"
mkdir -p "$BUILD"

if [ -f /opt/oss-cad-suite/environment ]; then
    # shellcheck disable=SC1091
    source /opt/oss-cad-suite/environment >/dev/null 2>&1 || true
fi
command -v verilator >/dev/null || { echo "verilator not found" >&2; exit 1; }
BIN="$("$ROOT/sim/ensure_test_bin.sh" "$TEST")"
[ -f "$BIN" ] || { echo "test binary not found: $BIN" >&2; exit 1; }
"$ROOT/sim/ensure_boot_hex.sh"

python3 - "$BIN" "$BUILD/prog.hex" <<'PY'
import sys
data = open(sys.argv[1], 'rb').read()
if len(data) % 4:
    data += b'\x00' * (4 - len(data) % 4)
with open(sys.argv[2], 'w') as f:
    for i in range(0, len(data), 4):
        f.write('%08x\n' % int.from_bytes(data[i:i+4], 'big'))
PY
PROG_WORDS=$(wc -l < "$BUILD/prog.hex")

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
for f in "$ROOT/rtl/ecp5/tisa"/*.v; do files+=("$f"); done
files+=(
    "$ROOT/sim/models/fifo_ICE_fixed.v"
    "$ROOT/rtl/mem/bram_wrap.v"
    "$ROOT/rtl/ecp5/mem/blockram_br.v"
    "$ROOT/rtl/ecp5/mem/sram_bridge.v"
    "$ROOT/sim/models/pll_sim.v"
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
else
    echo "unknown EXT '$EXT'" >&2; exit 1
fi
echo "Building Phase B full-UART boot runner: $TEST ($PROG_WORDS words), extension=$EXT"
verilator --binary --timing -Wno-fatal \
    -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC -Wno-UNOPTFLAT -Wno-CASEINCOMPLETE \
    -Wno-LATCH -Wno-MULTIDRIVEN -Wno-BLKANDNBLK -Wno-COMBDLY \
    -Wno-INITIALDLY -Wno-TIMESCALEMOD -Wno-DECLFILENAME -Wno-SYNCASYNCNET \
    -Wno-MODDUP -Wno-PINMISSING -Wno-CMPCONST \
    -DPROG_WORDS="$PROG_WORDS" -DSIM_TIMEOUT_NS="$((TIMEOUT_MS * 1000000))" \
    --top-module tb_ecp5_phase_a \
    -I"$TISA" "${ext_includes[@]}" "${files[@]}" "$ROOT/sim/tb/tb_ecp5_phase_a.v" \
    --Mdir "$BUILD/ecp5_boot_obj" -o tb_ecp5_phase_a \
    > "$BUILD/ecp5_boot_build.log" 2>&1 || { tail -60 "$BUILD/ecp5_boot_build.log" >&2; exit 1; }
cd "$ROOT"
"$BUILD/ecp5_boot_obj/tb_ecp5_phase_a"
