#!/usr/bin/env bash
# Ensure the BRAM bootloader image (sim/models/bram2.hex) exists, rebuilding
# it from tb/Software/BramLoader/bram2.s with tools/mmchain when missing/stale.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="$ROOT/sim/build/mmchain"
HEX_OUT="$OUT_DIR/bram2.hex"
SRC="$ROOT/tb/Software/BramLoader/bram2.s"
DST="$ROOT/sim/models/bram2.hex"

mkdir -p "$OUT_DIR"
if [ ! -f "$HEX_OUT" ] || [ "$SRC" -nt "$HEX_OUT" ] || \
        [ "$ROOT/tools/mmchain/mmchain.py" -nt "$HEX_OUT" ]; then
    "$ROOT/tools/mmchain/mmchain" --out-dir "$OUT_DIR" bram2 >/dev/null
fi
mkdir -p "$(dirname "$DST")"
if [ ! -f "$DST" ] || ! cmp -s "$HEX_OUT" "$DST"; then
    cp -f "$HEX_OUT" "$DST"
fi
