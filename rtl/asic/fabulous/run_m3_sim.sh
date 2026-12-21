#!/usr/bin/env bash
# Compile the two 8x8 FABulous user designs to bitstreams and run the M3 RTL
# tests:
#   1. efpga_loader_tb: legacy eMIPS SRT/OE/WE/DNE EXT_CONFIG loader wrapper
#      loads seq4_counter and checks the fabric output against golden;
#   2. efpga_loader_axil_tb: AXI4-Lite wrapper loads seq4_counter and checks
#      golden (AW-before-W split channel order, partial-WSTRB error);
#   3. efpga_loader_wb_tb: Wishbone B4 wrapper loads seq4_counter and checks
#      golden (partial-SEL error);
#   4. efpga_bridge_tb: EXT_CONFIG loads efpga_cfu_alu, then the extension0
#      bridge executes custom opcode 0x1E operations through re-exposed RAM_IO
#      channels and register write port 1.
# All wrappers share rtl/asic/efpga_config_core.v.
#
# Prerequisites on PATH:
#   - FABulous 2.3.1 (or set FABULOUS=/path/to/FABulous)
#   - go-task `task` and `bit_gen`
#   - Yosys (0.70+), nextpnr-generic and iverilog/vvp
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FAB="${FABULOUS:-FABulous}"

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

"$FAB" -p "$HERE" run "compile_design ./user_design/seq4_counter.v"
"$FAB" -p "$HERE" run "compile_design ./user_design/efpga_cfu_alu.v -top coproc_wrapper"

mkdir -p "$HERE/Test/build"
FABRIC_V=("$HERE"/Test/build/fabric_files/*.v)

# 1) EXT_CONFIG MMIO loader loading the counter bitstream.
SEQ_WORDS=$(( ($(stat -c%s "$HERE/user_design/seq4_counter.bin") + 3) / 4 ))
iverilog -g2012 -s efpga_loader_tb \
    -o "$HERE/Test/build/efpga_loader_tb.vvp" \
    "${FABRIC_V[@]}" \
    "$HERE/user_design/seq4_counter.v" \
    "$HERE/../efpga_config_core.v" \
    "$HERE/../efpga_config_mmio.v" \
    "$HERE/../tb/efpga_loader_tb.v"
vvp "$HERE/Test/build/efpga_loader_tb.vvp" \
    +bitstream_hex="$HERE/Test/build/seq4_counter.hex" \
    +bitstream_words="$SEQ_WORDS"

# 2) AXI4-Lite wrapper loading the same counter bitstream.
iverilog -g2012 -s efpga_loader_axil_tb \
    -o "$HERE/Test/build/efpga_loader_axil_tb.vvp" \
    "${FABRIC_V[@]}" \
    "$HERE/user_design/seq4_counter.v" \
    "$HERE/../efpga_config_core.v" \
    "$HERE/../efpga_config_axil.v" \
    "$HERE/../tb/efpga_loader_axil_tb.v"
vvp "$HERE/Test/build/efpga_loader_axil_tb.vvp" \
    +bitstream_hex="$HERE/Test/build/seq4_counter.hex" \
    +bitstream_words="$SEQ_WORDS"

# 3) Wishbone B4 wrapper loading the same counter bitstream.
iverilog -g2012 -s efpga_loader_wb_tb \
    -o "$HERE/Test/build/efpga_loader_wb_tb.vvp" \
    "${FABRIC_V[@]}" \
    "$HERE/user_design/seq4_counter.v" \
    "$HERE/../efpga_config_core.v" \
    "$HERE/../efpga_config_wb.v" \
    "$HERE/../tb/efpga_loader_wb_tb.v"
vvp "$HERE/Test/build/efpga_loader_wb_tb.vvp" \
    +bitstream_hex="$HERE/Test/build/seq4_counter.hex" \
    +bitstream_words="$SEQ_WORDS"

# 4) Extension0 bridge + RAM_IO + CFU-ALU fabric integration.
CFU_WORDS=$(( ($(stat -c%s "$HERE/user_design/efpga_cfu_alu.bin") + 3) / 4 ))
iverilog -g2012 -s efpga_bridge_tb \
    -o "$HERE/Test/build/efpga_bridge_tb.vvp" \
    "${FABRIC_V[@]}" \
    "$HERE/../efpga_config_core.v" \
    "$HERE/../efpga_config_mmio.v" \
    "$HERE/../ext0_efpga_bridge.v" \
    "$HERE/../tb/efpga_bridge_tb.v"
vvp "$HERE/Test/build/efpga_bridge_tb.vvp" \
    +bitstream_hex="$HERE/Test/build/efpga_cfu_alu.hex" \
    +bitstream_words="$CFU_WORDS"
