#!/usr/bin/env bash
# Hardening driver for the FABulous eFPGA project (tile macros + stitched fabric).
#
# Usage:
#   FABULOUS=/path/to/FABulous FAB_PDK=sky130A FAB_PDK_ROOT=... \
#   FAB_PDK_HASH=... ./run_gds.sh all
#   ./run_gds.sh tiles     # only `gen_macro all_tile`
#   ./run_gds.sh stitch    # only `gen_macro stitch`
#   ./run_gds.sh all       # tiles then stitch
#
# The checked-in project is a FABulous 2.3.1 project.  `gen_macro` runs the
# FABulous LibreLane plugin flow; see README.md for the local tool/PDK
# environment requirements (LibreLane 3.1.0rc1, Nix OpenROAD/KLayout, a local
# Ciel PDK root with matching hash, and _LLN_OVERRIDE_YOSYS for pyosys steps).
#
# Generated tile/fabric views land under Tile/*/macro/ and Fabric/macro/
# (gitignored).  FAB_GDS_OVERRIDE can point at a different YAML override; the
# default for sky130A is gds_override_sky130.yaml, which disables RCX/IRDrop
# because the local OpenROAD 26Q3 build lacks set_extraction_rules_file.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FAB="${FABULOUS:-FABulous}"
MODE="${1:-all}"

case "$MODE" in
    tiles|stitch|all) ;;
    *) echo "usage: $0 [tiles|stitch|all]" >&2; exit 2 ;;
esac

if ! command -v "$FAB" >/dev/null 2>&1 && [[ ! -x "$FAB" ]]; then
    echo "error: FABulous CLI '$FAB' not found; install FABulous-FPGA 2.3.1 or set FABULOUS=..." >&2
    exit 2
fi
for var in FAB_PDK FAB_PDK_ROOT FAB_PDK_HASH; do
    if [[ -z "${!var:-}" ]]; then
        echo "error: $var must be set (e.g. FAB_PDK=sky130A, FAB_PDK_ROOT=..., FAB_PDK_HASH=...)" >&2
        exit 2
    fi
done

if [[ "$MODE" == "tiles" || "$MODE" == "all" ]]; then
    OVERRIDE="${FAB_GDS_OVERRIDE:-$HERE/gds_override_${FAB_PDK}.yaml}"
    if [[ ! -f "$OVERRIDE" ]]; then
        echo "error: GDS override file not found: $OVERRIDE (set FAB_GDS_OVERRIDE)" >&2
        exit 2
    fi
    "$FAB" -p "$HERE" run \
        "gen_macro all_tile --optimise no_opt --override $OVERRIDE --parallel"
fi

if [[ "$MODE" == "stitch" || "$MODE" == "all" ]]; then
    "$FAB" -p "$HERE" run "gen_macro stitch"
fi
