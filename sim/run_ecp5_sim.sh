#!/usr/bin/env bash
# Phase B Verilator regression using the real MIPSPL_ECP5 RTL with a
# simulation-only PLL model (all clocks follow clk25; testbench drives 100 MHz)
# and the 64 KB BRAM SRAM window preloaded from the test image.
#
# Usage:
#   bash sim/run_ecp5_sim.sh tprintf
#   EXT=mmldiv64 FAST_DELAY=1 FAST_REPEATS=1 FAST_TESTS=1 \
#       bash sim/run_ecp5_sim.sh mmldiv64_test2
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD="$ROOT/sim/build"
TISA="$ROOT/eMIPS_Sources/TISA"
TEST="${1:-tprintf}"
EXT="${EXT:-noext}"
TIMEOUT_MS="${2:-${TIMEOUT_MS:-500}}"
mkdir -p "$BUILD"

if [ -f /opt/oss-cad-suite/environment ]; then
    # shellcheck disable=SC1091
    source /opt/oss-cad-suite/environment >/dev/null 2>&1 || true
fi
command -v verilator >/dev/null || { echo "verilator not found" >&2; exit 1; }

if [ -n "${TEST_BIN:-}" ]; then
    BIN="$TEST_BIN"
else
    BIN="$("$ROOT/sim/ensure_test_bin.sh" "$TEST")"
fi
[ -f "$BIN" ] || { echo "test binary not found: $BIN" >&2; exit 1; }
"$ROOT/sim/ensure_boot_hex.sh"

# Build preload hex (same byte-order / FAST_* patches as sim/run_prog.sh).
python3 - "$BIN" "$BUILD/prog.hex" "$BUILD/prog_preload.hex" <<'PY'
import os, sys
data = open(sys.argv[1], 'rb').read()
if len(data) % 4:
    data += b'\x00' * (4 - len(data) % 4)
patch_delay = os.environ.get('FAST_DELAY', '') == '1'
patch_repeats = os.environ.get('FAST_REPEATS', '') == '1'
fast_tests = os.environ.get('FAST_TESTS', '') == '1'
with open(sys.argv[2], 'w') as f_be, open(sys.argv[3], 'w') as f_store:
    for i in range(0, len(data), 4):
        word = int.from_bytes(data[i:i+4], 'big')
        if patch_delay and word == 0x3c040014:
            word = 0x3c040000
        if patch_repeats and word == 0x28420014:
            word = 0x28420001
        if fast_tests and word == 0x2c4201f9:
            word = 0x2c420004
        f_be.write('%08x\n' % word)
        f_store.write('%08x\n' % int.from_bytes(word.to_bytes(4, 'big'), 'little'))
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
for f in "$ROOT/rtl/ecp5/tisa"/*.v; do
    files+=("$f")
done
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
elif [ "$EXT" = "generated" ]; then
    EXT_V="${EXT_V:?EXT=generated requires EXT_V=/path/to/generated_extension0.v}"
    [ -f "$EXT_V" ] || { echo "generated extension file not found: $EXT_V" >&2; exit 1; }
    files+=("$EXT_V")
else
    echo "unknown EXT '$EXT' (use noext, mmldiv64, or generated with EXT_V=...)" >&2
    exit 1
fi
echo "Building Phase B ECP5-sim runner: $TEST ($PROG_WORDS words), extension=$EXT, timeout=${TIMEOUT_MS}ms"
verilator --binary --timing -Wno-fatal \
    -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC -Wno-UNOPTFLAT -Wno-CASEINCOMPLETE \
    -Wno-LATCH -Wno-MULTIDRIVEN -Wno-BLKANDNBLK -Wno-COMBDLY \
    -Wno-INITIALDLY -Wno-TIMESCALEMOD -Wno-DECLFILENAME -Wno-SYNCASYNCNET \
    -Wno-MODDUP -Wno-PINMISSING -Wno-CMPCONST \
    -DPROG_WORDS="$PROG_WORDS" -DSRAM_PRELOAD -DSIM_TIMEOUT_NS="$((TIMEOUT_MS * 1000000))" \
    --top-module tb_ecp5_prog \
    -I"$TISA" "${ext_includes[@]}" "${files[@]}" "$ROOT/sim/tb/tb_ecp5_prog.v" \
    --Mdir "$BUILD/ecp5_prog_obj" -o tb_ecp5_prog \
    > "$BUILD/ecp5_prog_build.log" 2>&1 || { tail -60 "$BUILD/ecp5_prog_build.log" >&2; exit 1; }

cd "$ROOT"
"$BUILD/ecp5_prog_obj/tb_ecp5_prog"
