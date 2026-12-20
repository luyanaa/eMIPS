#!/usr/bin/env bash
# End-to-end smoke test for the clean-room toolchain inside the Phase B ECP5 top:
#   bbtools-ng patches a raw MIPS image -> m2v-ng emits an extension0 -> the
#   generated extension executes inside MIPSPL_ECP5 under Verilator.
#
# The fixture programs are tiny raw MIPS-I images built from the accompanying
# prog.s sources (assembled/linked with clang/lld, loaded at 0x80000000).
# They print "TEST PASSED SUCCESSFULLY" over the bootloader-initialized USART.
#
# Usage:
#   bash tests/integration/run_m2v_ecp5_smoke.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/m2v-ecp5-smoke.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT

if [ -f /opt/oss-cad-suite/environment ]; then
    # shellcheck disable=SC1091
    source /opt/oss-cad-suite/environment >/dev/null 2>&1 || true
fi
command -v verilator >/dev/null || { echo "verilator not found" >&2; exit 1; }
command -v yosys >/dev/null || { echo "yosys not found" >&2; exit 1; }

run_case() {
    local name="$1" dir="$2" bbw="$3"
    local ext="$TMP/${name}.v" bin="$TMP/${name}.bin" log="$TMP/${name}.log"
    echo "=== $name: m2v-ng ==="
    PYTHONPATH="$ROOT/tools" python3 -m m2v "$bbw" \
        -o "$ext" --manifest "$TMP/${name}.manifest.json"
    verilator --lint-only "$ext"
    yosys -q -p "read_verilog $ext; hierarchy -check; proc; check"

    echo "=== $name: bbtools-ng patch ==="
    "$ROOT/tools/bbtools/bbfind" -m "$bbw" -T 80000000 -v 1 \
        "$dir/prog.bin" "$bin"

    echo "=== $name: Phase B ECP5 Verilator run ==="
    (cd "$ROOT" && EXT=generated EXT_V="$ext" TEST_BIN="$bin" \
        bash sim/run_ecp5_sim.sh "$name" 30) > "$log" 2>&1 || true
    tail -40 "$log"
    if grep -q 'FAIL: program reported TEST FAILED' "$log" ||
       grep -q 'FAIL: global simulation timeout' "$log"; then
        echo "FAIL: $name reported test failure/timeout" >&2
        exit 1
    fi
    if ! grep -q 'PASS: found TEST PASSED SUCCESSFULLY' "$log"; then
        echo "FAIL: $name did not report PASS" >&2
        exit 1
    fi
    echo "PASS: $name"
}

run_case branch "$ROOT/tests/integration/m2v_ecp5/branch" \
    "$ROOT/tests/integration/m2v_ecp5/branch/add_test.bbw"
run_case mem_fall "$ROOT/tests/integration/m2v_ecp5/mem_fall" \
    "$ROOT/tests/integration/m2v_ecp5/mem_fall/block.bbw"

echo "All m2v-ng ECP5 integration smoke cases passed."
