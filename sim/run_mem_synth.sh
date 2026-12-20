#!/usr/bin/env bash
# Verify that bram_wrap infers ECP5 block RAM (DP16KD) rather than LUT/FF logic.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD="$ROOT/sim/build"
mkdir -p "$BUILD"

if [ -f /opt/oss-cad-suite/environment ]; then
    # shellcheck disable=SC1091
    source /opt/oss-cad-suite/environment >/dev/null 2>&1 || true
fi
command -v yosys >/dev/null || { echo "yosys not found" >&2; exit 1; }

yosys -p "read_verilog $ROOT/rtl/mem/bram_wrap.v; \
chparam -set ADDR_WIDTH 8 -set DATA_WIDTH 32 bram_wrap; \
synth_ecp5 -top bram_wrap; stat" \
    > "$BUILD/bram_wrap_synth.log" 2>&1
grep -E '[0-9]+ +DP16KD' "$BUILD/bram_wrap_synth.log" | tail -5
if ! grep -qE '[1-9][0-9]* +DP16KD' "$BUILD/bram_wrap_synth.log"; then
    echo "FAIL: bram_wrap did not infer DP16KD" >&2
    exit 1
fi
echo "PASS: bram_wrap inferred DP16KD"
