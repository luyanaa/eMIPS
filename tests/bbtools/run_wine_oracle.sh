#!/usr/bin/env bash
# Reproduce the Wine-oracle comparison of original Win32 bbtools vs bbtools-ng.
# All scratch outputs go under /tmp/opencode/oracle (override with ORACLE_OUT).
# Read-only w.r.t. tb/ sources.
#
# NOTE: the original Win32 binaries were removed from this repository and are
# archived outside it.  To re-run this comparison, extract the archive into a
# scratch tree and point ORACLE_MS_ROOT at it, e.g.:
#   mkdir /tmp/opencode/ms && tar xzf ~/emips-ms-archive/emips-ms-binaries-*.tar.gz -C /tmp/opencode/ms
#   ORACLE_MS_ROOT=/tmp/opencode/ms bash tests/bbtools/run_wine_oracle.sh
# (the original report in docs/wine_oracle_report.md was produced while the
# binaries were still checked in at bbtools/*.exe).
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
MS="${ORACLE_MS_ROOT:-$ROOT}"
OUT="${ORACLE_OUT:-/tmp/opencode/oracle}"
NG="$ROOT/tools/bbtools"
PATTS="$ROOT/tb/bbtools/patts.bbw"
WINEPREFIX="${WINEPREFIX:-/tmp/opencode/wine-bbtools}"
export WINEDEBUG="${WINEDEBUG:--all}"
export WINEPREFIX
mkdir -p "$OUT" "$WINEPREFIX"

if ! command -v wine >/dev/null 2>&1 || [ ! -x /usr/bin/wine ]; then
  echo "SKIP: wine not found (need /usr/bin/wine); no oracle comparisons run."
  exit 0
fi
for exe in bbfind bbdump bbmatch bbrewrite m2v; do
  if [ ! -f "$MS/bbtools/$exe.exe" ]; then
    echo "SKIP: missing $MS/bbtools/$exe.exe (extract ~/emips-ms-archive and set ORACLE_MS_ROOT); no oracle comparisons run."
    exit 0
  fi
done
if [ ! -f "$PATTS" ]; then
  echo "SKIP: missing $PATTS"
  exit 0
fi

echo "Oracle output directory: $OUT"
echo "Wine prefix: $WINEPREFIX"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
orig() { wine "$MS/bbtools/$1.exe" "${@:2}"; }
ng()   { "$NG/$1" "${@:2}"; }

# Zero .rel.pdr section-header types in a clang MIPS object.
# The original bbfind mis-applies clang's .rel.pdr R_MIPS_32 entries to .text;
# see docs/wine_oracle_report.md section 0.
patch_rel_pdr() {
  python3 - "$1" "$2" <<'PY'
import struct, sys
src, dst = sys.argv[1], sys.argv[2]
d = bytearray(open(src, 'rb').read())
e_shoff = struct.unpack('>I', d[32:36])[0]
e_shentsize, e_shnum, e_shstrndx = struct.unpack('>HHH', d[46:52])
sh = e_shoff + e_shstrndx * e_shentsize
str_off, str_size = struct.unpack('>II', d[sh+16:sh+24])
shstr = d[str_off:str_off+str_size]
for i in range(e_shnum):
    off = e_shoff + i * e_shentsize
    nmoff = struct.unpack('>I', d[off:off+4])[0]
    nm = shstr[nmoff:shstr.find(b'\0', nmoff)].decode()
    if nm == '.rel.pdr':
        d[off+4:off+8] = struct.pack('>I', 0)  # SHT_NULL
open(dst, 'wb').write(d)
PY
}

# ---------------------------------------------------------------------------
# 1. Usage / CLI capture
# ---------------------------------------------------------------------------
{
  for t in bbfind bbdump bbmatch bbrewrite bbcat bbmerge bbselect bbsort bbuniq m2v; do
    echo "=== $t ==="
    orig "$t" 2>&1 || true
  done
} > "$OUT/orig_usage.txt"
echo "wrote $OUT/orig_usage.txt"

# ---------------------------------------------------------------------------
# 2. Generate reproducible MIPS ELF relocatable inputs (needs clang)
# ---------------------------------------------------------------------------
HAVE_OBJ=0
if command -v clang >/dev/null 2>&1; then
  cat > "$OUT/test.c" <<'EOF'
int loop(int a, int n) {
  int s = 0;
  for (int i = 0; i < n; i++) {
    if (a & 1) s += i;
    else s -= i;
  }
  return s;
}
int g(int x) { return x > 3 ? x + 1 : x - 1; }
EOF
  cat > "$OUT/patt2.s" <<'EOF'
.text
.globl patt
.ent patt
patt:
.set noreorder
lw $2, 10($1)
jr $2
addiu $1, $1, 18
.set reorder
.end patt
.globl other
.ent other
other:
.set noreorder
j patt
nop
.set reorder
.end other
EOF
  if clang --target=mips-unknown-elf -march=mips2 -O0 -c "$OUT/test.c" -o "$OUT/test_raw.o" >"$OUT/clang_test.log" 2>&1 &&
     clang --target=mips-unknown-elf -march=mips2 -c "$OUT/patt2.s" -o "$OUT/patt2_raw.o" >>"$OUT/clang_test.log" 2>&1; then
    patch_rel_pdr "$OUT/test_raw.o" "$OUT/test.o"
    patch_rel_pdr "$OUT/patt2_raw.o" "$OUT/patt2.o"
    HAVE_OBJ=1
  else
    echo "SKIP: clang could not build MIPS test objects; see $OUT/clang_test.log"
  fi
else
  echo "SKIP: clang not found; skipping object-based comparisons"
fi

if [ "$HAVE_OBJ" -eq 1 ]; then
  # --- original bbfind / bbdump / bbmatch on test.o ---
  orig bbfind -p -b "$OUT/orig_test.bbs" -s "$OUT/orig_test.sym" "$OUT/test.o" \
    > "$OUT/orig_bbfind_test.stdout" 2>"$OUT/orig_bbfind_test.stderr" || true
  orig bbfind -d "$OUT/test.o" > "$OUT/orig_disasm_test.txt" 2>&1 || true
  orig bbdump "$OUT/orig_test.bbs" > "$OUT/orig_bbdump_test.txt" 2>&1 || true
  orig bbmatch -v "$PATTS" "$OUT/orig_test.bbs" > "$OUT/orig_bbmatch_test.txt" 2>&1 || true
  orig bbmatch -c "$PATTS" "$OUT/orig_test.bbs" > "$OUT/orig_bbmatch_c_test.txt" 2>&1 || true
  orig bbfind -T 0x80000000 -d "$OUT/test.o" > "$OUT/orig_T8_d_test.txt" 2>&1 || true
  orig bbfind -b "$OUT/orig_test_nop.bbs" "$OUT/test.o" >/dev/null 2>&1 || true

  # --- ng equivalents on test.o ---
  ng bbfind -p -b "$OUT/ng_test.bbs" -s "$OUT/ng_test.sym" "$OUT/test.o" \
    > "$OUT/ng_bbfind_test.stdout" 2>"$OUT/ng_bbfind_test.stderr" || true
  ng bbfind -d "$OUT/test.o" > "$OUT/ng_disasm_test.txt" 2>&1 || true
  ng bbdump "$OUT/ng_test.bbs" > "$OUT/ng_bbdump_test.txt" 2>&1 || true
  ng bbmatch -v "$PATTS" "$OUT/ng_test.bbs" > "$OUT/ng_bbmatch_test.txt" 2>&1 || true
  ng bbmatch -c "$OUT/ng_test.bbs" > "$OUT/ng_bbmatch_c_test.txt" 2>&1 || true
  ng bbfind -T 0x4000 -p -b "$OUT/ng_test_T4000.bbs" "$OUT/patt2.o" >/dev/null 2>&1 || true
  ng bbdump "$OUT/ng_test_T4000.bbs" > "$OUT/ng_T4000_bbdump.txt" 2>&1 || true

  # --- original vs ng on patt2.o (has a block matching patts.bbw pattern return) ---
  orig bbfind -p -b "$OUT/orig_patt2.bbs" "$OUT/patt2.o" > "$OUT/orig_bbfind_patt2.txt" 2>&1 || true
  orig bbdump "$OUT/orig_patt2.bbs" > "$OUT/orig_bbdump_patt2.txt" 2>&1 || true
  orig bbmatch -v "$PATTS" "$OUT/orig_patt2.bbs" > "$OUT/orig_bbmatch_patt2_v.txt" 2>&1 || true
  orig bbmatch "$PATTS" "$OUT/orig_patt2.bbs" > "$OUT/orig_bbmatch_patt2.txt" 2>&1 || true
  orig bbmatch -c "$PATTS" "$OUT/orig_patt2.bbs" > "$OUT/orig_bbmatch_c_patt2.txt" 2>&1 || true
  orig bbfind -d "$OUT/patt2.o" > "$OUT/orig_disasm_patt2.txt" 2>&1 || true

  ng bbfind -p -b "$OUT/ng_patt2.bbs" "$OUT/patt2.o" > "$OUT/ng_bbfind_patt2.txt" 2>&1 || true
  ng bbdump "$OUT/ng_patt2.bbs" > "$OUT/ng_bbdump_patt2.txt" 2>&1 || true
  ng bbmatch -v "$PATTS" "$OUT/ng_patt2.bbs" > "$OUT/ng_bbmatch_patt2_v.txt" 2>&1 || true
  ng bbmatch "$PATTS" "$OUT/ng_patt2.bbs" > "$OUT/ng_bbmatch_patt2.txt" 2>&1 || true
  ng bbmatch -c "$OUT/ng_patt2.bbs" > "$OUT/ng_bbmatch_c_patt2.txt" 2>&1 || true
  ng bbfind -d "$OUT/patt2.o" > "$OUT/ng_disasm_patt2.txt" 2>&1 || true

  # --- cross-format bbdump checks (expected to fail) ---
  orig bbdump "$OUT/ng_patt2.bbs" > "$OUT/orig_bbdump_on_ng.txt" 2>&1 || true
  ng bbdump "$OUT/orig_patt2.bbs" > "$OUT/ng_bbdump_on_orig.txt" 2>&1 || true

  # --- bbfind -m patch comparison ---
  cp "$OUT/patt2.o" "$OUT/orig_bfind_m.o"
  orig bbfind -m "$PATTS" "$OUT/patt2.o" "$OUT/orig_bfind_m.o" \
    > "$OUT/orig_bbfind_m.txt" 2>&1 || true
  orig bbfind "$OUT/patt2.o" "$OUT/orig_bfind_out.o" \
    > "$OUT/orig_bbfind_out.txt" 2>&1 || true
  cp "$OUT/patt2.o" "$OUT/ng_bfind_m.o"
  ng bbfind -m "$PATTS" "$OUT/patt2.o" "$OUT/ng_bfind_m.o" \
    > "$OUT/ng_bbfind_m.txt" 2>&1 || true
  cmp -l "$OUT/patt2.o" "$OUT/orig_bfind_m.o" > "$OUT/orig_bfind_m.diff" 2>&1 || true
  cmp -l "$OUT/patt2.o" "$OUT/ng_bfind_m.o" > "$OUT/ng_bfind_m.diff" 2>&1 || true

  # --- bbrewrite comparison ---
  cp "$OUT/patt2.o" "$OUT/orig_rw.o"
  orig bbrewrite -v "$PATTS" "$OUT/orig_patt2.bbs" "$OUT/orig_rw.o" \
    > "$OUT/orig_bbrewrite.txt" 2>&1 || true
  cp "$OUT/patt2.o" "$OUT/ng_rw.o"
  ng bbrewrite -v "$PATTS" "$OUT/ng_patt2.bbs" "$OUT/ng_rw.o" \
    > "$OUT/ng_bbrewrite.txt" 2>&1 || true
  cmp -s "$OUT/patt2.o" "$OUT/orig_rw.o" && echo "orig bbrewrite: image unchanged" \
    > "$OUT/bbrewrite_cmp.txt" || echo "orig bbrewrite: image changed" > "$OUT/bbrewrite_cmp.txt"
  cmp -s "$OUT/patt2.o" "$OUT/ng_rw.o" && echo "ng bbrewrite: image unchanged" \
    >> "$OUT/bbrewrite_cmp.txt" || echo "ng bbrewrite: image changed" >> "$OUT/bbrewrite_cmp.txt"
fi

# ---------------------------------------------------------------------------
# 3. m2v CLI / output comparison (does not require clang)
# ---------------------------------------------------------------------------
( cd "$ROOT" && orig m2v -v "$PATTS" "$OUT/orig_patts.v" ) > "$OUT/orig_m2v.txt" 2>&1 || true
ng m2v -v "$PATTS" "$OUT/ng_patts.v" > "$OUT/ng_m2v.txt" 2>&1 || true

# ---------------------------------------------------------------------------
# 4. patts.bbw SHA-256 and ng byte-exact round-trip
# ---------------------------------------------------------------------------
sha256sum "$PATTS" > "$OUT/patts.sha256"
if command -v python3 >/dev/null 2>&1; then
  PYTHONPATH="$NG" python3 - "$PATTS" "$OUT/patts_roundtrip.bbw" <<'PY'
import hashlib, sys
from bbtools.bbw import BbwFile
src, dst = sys.argv[1], sys.argv[2]
raw = open(src, 'rb').read()
out = BbwFile.load(src).to_bytes()
open(dst, 'wb').write(out)
print("patts.bbw sha256:", hashlib.sha256(raw).hexdigest())
print("roundtrip sha256:", hashlib.sha256(out).hexdigest())
print("byte-identical:", raw == out)
PY
fi

echo "Done. Inspect results under $OUT."
