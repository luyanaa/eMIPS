#!/usr/bin/env bash
# Resolve a test name to a rebuilt raw image under sim/build/mmchain/obj,
# building it on demand with tools/mmchain when missing or stale.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEST="${1:?usage: ensure_test_bin.sh <test>}"
OUT_DIR="${2:-$ROOT/sim/build/mmchain}"
BIN="$OUT_DIR/obj/${TEST}.bin"

need_build=0
if [ ! -f "$BIN" ]; then
    need_build=1
elif [ -n "$(find "$ROOT/tb" "$ROOT/tools/mmchain" -type f \
        \( -name '*.c' -o -name '*.h' -o -name '*.s' -o -name '*.py' \) \
        -newer "$BIN" -print -quit 2>/dev/null)" ]; then
    need_build=1
fi

if [ "$need_build" = 1 ]; then
    "$ROOT/tools/mmchain/mmchain" --out-dir "$OUT_DIR" "$TEST" >&2
fi
[ -f "$BIN" ] || { echo "ensure_test_bin: image not built: $BIN" >&2; exit 1; }
printf '%s\n' "$BIN"
