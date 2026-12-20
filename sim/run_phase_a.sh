#!/usr/bin/env bash
# Phase A: memory wrapper unit test + bootloader/UART/SRAM system test.
#
# Usage:
#   bash sim/run_phase_a.sh [TEST] [BACKEND]
#     TEST    test name in tb/ (rebuilt automatically via mmchain; default: techo)
#     BACKEND macro (ASIC SRAM macro wrapper, default) or bram (FPGA block RAM wrapper)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD="$ROOT/sim/build"
TISA="$ROOT/eMIPS_Sources/TISA"
TEST="${1:-techo}"
BACKEND="${2:-macro}"
mkdir -p "$BUILD"

if [ -f /opt/oss-cad-suite/environment ]; then
    # shellcheck disable=SC1091
    source /opt/oss-cad-suite/environment >/dev/null 2>&1 || true
fi
command -v verilator >/dev/null || { echo "verilator not found" >&2; exit 1; }

# --- Phase A memory wrapper unit test -------------------------------------
echo "[1/3] Memory wrapper unit test (ASIC macro + FPGA BRAM)"
verilator --binary --timing -Wno-fatal \
    --top-module tb_mem_wrap \
    "$ROOT/rtl/mem/sram_macro_wrap.v" \
    "$ROOT/rtl/mem/bram_wrap.v" \
    "$ROOT/sim/tb/tb_mem_wrap.v" \
    --Mdir "$BUILD/mem_obj" -o tb_mem_wrap \
    > "$BUILD/mem_build.log" 2>&1
"$BUILD/mem_obj/tb_mem_wrap"

# --- Prepare program image ------------------------------------------------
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
print(len(data) // 4)
PY
PROG_WORDS=$(wc -l < "$BUILD/prog.hex")
echo "[2/3] Test image: $TEST ($PROG_WORDS words), backend: $BACKEND"

# --- Full system simulation ----------------------------------------------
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

defines=(-DPROG_WORDS="$PROG_WORDS")
backend_label="ASIC SRAM macro wrapper"
if [ "$BACKEND" = "bram" ]; then
    defines+=(-DSRAM_USE_BRAM)
    backend_label="FPGA block RAM wrapper"
elif [ "$BACKEND" != "macro" ]; then
    echo "unknown BACKEND '$BACKEND' (use macro or bram)" >&2
    exit 1
fi
echo "      memory wrapper: $backend_label"

verilator --binary --timing -Wno-fatal \
    -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC -Wno-UNOPTFLAT -Wno-CASEINCOMPLETE \
    -Wno-LATCH -Wno-MULTIDRIVEN -Wno-BLKANDNBLK -Wno-COMBDLY \
    -Wno-INITIALDLY -Wno-TIMESCALEMOD -Wno-DECLFILENAME -Wno-SYNCASYNCNET \
    -Wno-MODDUP -Wno-PINMISSING -Wno-CMPCONST \
    "${defines[@]}" --top-module tb_phase_a \
    -I"$TISA" "${files[@]}" "$ROOT/sim/tb/tb_phase_a.v" \
    --Mdir "$BUILD/phase_a_obj" -o tb_phase_a \
    > "$BUILD/phase_a_build.log" 2>&1

echo "[3/3] Run Phase A simulation ($TEST, $BACKEND)"
cd "$ROOT"
"$BUILD/phase_a_obj/tb_phase_a"
