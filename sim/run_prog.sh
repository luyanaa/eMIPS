#!/usr/bin/env bash
# Run tb/<test> (rebuilt automatically via mmchain) with SRAM preloaded and the bootloader
# initializing USART via a 1-word UART handshake.
#
# Usage:
#   bash sim/run_prog.sh <test> [macro|bram] [timeout_ms]
# Example:
#   bash sim/run_prog.sh tprintf macro 1500
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD="$ROOT/sim/build"
TISA="$ROOT/eMIPS_Sources/TISA"
TEST="${1:?usage: run_prog.sh <test> [macro|bram] [timeout_ms]}"
BACKEND="${2:-macro}"
TIMEOUT_MS="${3:-1000}"
EXT="${EXT:-noext}"   # noext or mmldiv64
mkdir -p "$BUILD"

if [ -f /opt/oss-cad-suite/environment ]; then
    # shellcheck disable=SC1091
    source /opt/oss-cad-suite/environment >/dev/null 2>&1 || true
fi
command -v verilator >/dev/null || { echo "verilator not found" >&2; exit 1; }

BIN="$("$ROOT/sim/ensure_test_bin.sh" "$TEST")"
[ -f "$BIN" ] || { echo "test binary not found: $BIN" >&2; exit 1; }
"$ROOT/sim/ensure_boot_hex.sh"

# prog.hex: CPU-order (big-endian) words for the bootloader bootstrap.
# prog_preload.hex: byte-swapped words stored in SRAM (what the bus stores
# after a CPU big-endian word goes through endianflip32).
python3 - "$BIN" "$BUILD/prog.hex" "$BUILD/prog_preload.hex" <<'PY'
import os, sys
data = open(sys.argv[1], 'rb').read()
if len(data) % 4:
    data += b'\x00' * (4 - len(data) % 4)

def patch_word(word, old, new, label):
    if word == old:
        print(f"  note: simulation-only patch {label} (0x{old:08x} -> 0x{new:08x})")
        return new
    return word

patch_delay = os.environ.get('FAST_DELAY', '') == '1'
patch_repeats = os.environ.get('FAST_REPEATS', '') == '1'
fast_tests = os.environ.get('FAST_TESTS', '') == '1'
with open(sys.argv[2], 'w') as f_be, open(sys.argv[3], 'w') as f_store:
    for i in range(0, len(data), 4):
        word = int.from_bytes(data[i:i+4], 'big')
        if patch_delay:
            word = patch_word(word, 0x3c040014, 0x3c040000, "Delay(0x140000)->Delay(0)")
        if patch_repeats:
            word = patch_word(word, 0x28420014, 0x28420001, "NREPEATS 20->1")
        if fast_tests:
            word = patch_word(word, 0x2c4201f9, 0x2c420004, "NTESTS 506->4")
        f_be.write('%08x\n' % word)
        f_store.write('%08x\n' % int.from_bytes(word.to_bytes(4, 'big'), 'little'))
PY
PROG_WORDS=$(wc -l < "$BUILD/prog.hex")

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
)

ext_includes=()
if [ "$EXT" = "noext" ]; then
    files+=("$ROOT/eMIPS_Sources/Extensions/noext/extension0_noext.v")
elif [ "$EXT" = "mmldiv64" ]; then
    files+=(
        "$ROOT/eMIPS_Sources/Extensions/mmldiv64/extension0_mmlite_div64.v"
        "$ROOT/eMIPS_Sources/Extensions/mmldiv64/mmlite_div64.v"
    )
    ext_includes+=(-I"$ROOT/eMIPS_Sources/Extensions/mmldiv64")
else
    echo "unknown EXT '$EXT' (use noext or mmldiv64)" >&2
    exit 1
fi
echo "      extension: $EXT"

defines=(
    -DPROG_WORDS="$PROG_WORDS"
    -DSRAM_PRELOAD
    -DSIM_TIMEOUT_NS="$((TIMEOUT_MS * 1000000))"
)
backend_label="ASIC SRAM macro wrapper"
if [ "$BACKEND" = "bram" ]; then
    defines+=(-DSRAM_USE_BRAM)
    backend_label="FPGA block RAM wrapper"
elif [ "$BACKEND" != "macro" ]; then
    echo "unknown BACKEND '$BACKEND' (use macro or bram)" >&2
    exit 1
fi

echo "Building preload runner: $TEST ($PROG_WORDS words), $backend_label, extension=$EXT, timeout=${TIMEOUT_MS}ms"
verilator --binary --timing -Wno-fatal \
    -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC -Wno-UNOPTFLAT -Wno-CASEINCOMPLETE \
    -Wno-LATCH -Wno-MULTIDRIVEN -Wno-BLKANDNBLK -Wno-COMBDLY \
    -Wno-INITIALDLY -Wno-TIMESCALEMOD -Wno-DECLFILENAME -Wno-SYNCASYNCNET \
    -Wno-MODDUP -Wno-PINMISSING -Wno-CMPCONST \
    "${defines[@]}" --top-module tb_prog_run \
    -I"$TISA" "${ext_includes[@]}" "${files[@]}" "$ROOT/sim/tb/tb_prog_run.v" \
    --Mdir "$BUILD/prog_obj" -o tb_prog_run \
    > "$BUILD/prog_build.log" 2>&1

cd "$ROOT"
"$BUILD/prog_obj/tb_prog_run"
