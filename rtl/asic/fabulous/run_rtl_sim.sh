#!/usr/bin/env bash
# Compile the checked-in seq4_counter user design for the small 4x4 FABulous
# fabric and run its bitstream-upload RTL simulation.
#
# Prerequisites on PATH:
#   - FABulous 2.3.1 (or set FABULOUS=/path/to/FABulous)
#   - go-task `task` and `bit_gen` (the console scripts shipped with FABulous)
#   - Yosys, nextpnr-generic and iverilog (OSS CAD Suite is fine)
#
# The checked-in Fabric/, Tile/, yosys/ and .FABulous/ files are sufficient;
# pass --regen-fabric to regenerate them first with FABulous `run_fab`.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FAB="${FABULOUS:-FABulous}"
REGEN=0
if [[ "${1:-}" == "--regen-fabric" ]]; then
    REGEN=1
elif [[ $# -gt 0 ]]; then
    echo "usage: $0 [--regen-fabric]" >&2
    exit 2
fi

if ! command -v "$FAB" >/dev/null 2>&1 && [[ ! -x "$FAB" ]]; then
    echo "error: FABulous CLI '$FAB' not found; install FABulous-FPGA 2.3.1 or set FABULOUS=..." >&2
    exit 2
fi
for tool in task bit_gen yosys nextpnr-generic iverilog vvp; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "error: required tool '$tool' not found on PATH (task/bit_gen ship with FABulous)" >&2
        exit 2
    fi
done

# RTL flow does not need a PDK; avoid triggering CIEL PDK lookups/downloads.
unset FAB_PDK FAB_PDK_ROOT FAB_PDK_HASH || true

if [[ $REGEN -eq 1 ]]; then
    "$FAB" -p "$HERE" run "run_fab"
fi

"$FAB" -p "$HERE" run "compile_design ./user_design/seq4_counter.v"
"$FAB" -p "$HERE" run "run_simulation fst ./user_design/seq4_counter.bin"

# Also smoke-test the BlockRAM_1KB port adapter + behavioural SRAM model.
mkdir -p "$HERE/Test/build"
iverilog -g2012 -o "$HERE/Test/build/blockram_1kb_tb.vvp" \
    "$HERE/Fabric/BlockRAM_1KB.v" \
    "$HERE/wrappers/sram_macro_behav.v" \
    "$HERE/Test/blockram_1kb_tb.v"
vvp "$HERE/Test/build/blockram_1kb_tb.vvp"
