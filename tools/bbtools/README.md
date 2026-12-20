# bbtools-ng

Clean-room, stdlib-only Python replacement for the closed Win32 eMIPS
`bbtools` (bbfind/bbdump/bbmatch/bbsort/bbselect/bbcat/bbmerge/bbuniq/
bbrewrite/bbsprof).  It does not touch `eMIPS_Sources`.

## Running

No installation or third-party packages are required (Python >= 3.9).

```sh
# the repository ships no prebuilt binaries: rebuild a test image first
tools/mmchain/mmchain t1            # -> sim/build/mmchain/obj/t1.elf/.bin

# wrappers (directly executable)
tools/bbtools/bbfind -p -b /tmp/t1.bbs sim/build/mmchain/obj/t1.elf
tools/bbtools/bbdump /tmp/t1.bbs

# or as a module
PYTHONPATH=tools/bbtools python3 -m bbtools bbfind -p -b /tmp/t1.bbs \
    sim/build/mmchain/obj/t1.elf
```

`pip install -e tools/bbtools` also works and installs per-tool console
scripts; the wrappers are the zero-install interface.

## Tools

- `bbfind [-c[n]] [-p] [-d] [-z] [-T hexAddr] [-v Flags] [-s sy] [-b bbs] [-m bbw] In [Out]`
  Loads ELF32 MSB MIPS or raw binary (raw defaults to base `0x80000000`).
  `-p` branch/CFG analysis, `-b` create BBS, `-d` disassembly, `-s` text
  symbols, `-m` match BBW patterns and patch matching basic blocks into Out.
- `bbdump BBS [Symbols]` dump BBS header/records (and embedded code).
- `bbmatch [-v] [-c] Patt BBS` match BBW patterns against BBS blocks
  (embedded code); `-c` emits an editable BBW skeleton on stdout.
- `bbsort [-v] [-r] [-hash|-size|-static|-dynamic|-offset] Src [Dst]`
- `bbselect [-v] [-p<n>] <How> Src [Dst]`
  `<How>` = `-hash:h1.h2.h3.h4`, `-hash?h...`, `-size:n`, `-size?n`,
  `-static:n`, `-static?n`, `-dynamic:n`, `-dynamic?n`, `-address:h`,
  `-address?h` (`:` equality, `?` strictly greater).
- `bbcat [-v] Src1 Src2 Dst` concatenate (safe when Dst == Src1).
- `bbmerge [-v] [-V] [-p<n>] Src1 Src2 [Dst]` merge by hash, summing
  SRep/DRep counts.
- `bbuniq [-v] [-V] [-p<n>] Src [Dst]` remove duplicate hashes (keep first).
- `bbrewrite [-v] Patt BBS Image` rewrite blocks listed in BBS inside Image
  in place, preserving file size/layout.
- `bbsprof [-v] [-o Out] BBS [Profile]` add dynamic counts from a text
  profile (address/offset/hash/block-index records) to DRep.

For commands with an optional destination, omitting it rewrites the source
file atomically (all inputs are read fully first).

## Modern BBS format

The original `.bbs` layout was reverse-engineered by running the original
Win32 binaries under Wine (see `docs/wine_oracle_report.md`): a 64-byte
header (ELF magic, little-endian fields), a raw block-code span, and 64-byte
metadata records keyed by the raw MD5 digest of the block code.  Strict
byte-compatibility with it is not a goal of this package; this implementation
uses a documented, versioned big-endian format instead: magic `BBSNG1\0\0`,
version 1, arch tag, block table offsets, metadata span and optional embedded
block-code span.  Each block stores Offset, Size, Hash[4] (`MD5(block code
bytes)` as 4 big-endian words), SRep, DRep, LAddr and a code file offset.
See `bbtools/bbs.py` for the full byte layout.  Round-trip (`load` -> `save`)
is byte-identical.  The two formats are incompatible in both directions
(the originals reject `BBSNG1` and vice versa).

## BBW notes

`bbtools/bbw.py` parses/serializes the exact syntax in
`tb/bbtools/patts.bbw` (including the `[valuess]` spelling variant) and
round-trips `patts.bbw` byte-for-byte.  `[code]` words are stored as
little-endian integer representations of big-endian MIPS words, as in the
sample.  `[registers]` is generated in first-use instruction field order
(`rs`, `rt`, `rd`), starting with register 0, matching `bbmatch -c`.
`[values]` holds `{offset,type,value}` triples using BBW's
`{%d,%d,%x}` format (decimal offset/type, hexadecimal address); preconditions
constrain those tables.  Matching is structural: concrete code is
canonicalized to first-use symbolic registers, `[values]` offsets mask the
16-bit immediate and bind candidate values, preconditions are evaluated, and
symbols encoded or affine-derived via `[encoding]` may vary at runtime while
unencoded symbols must stay at the pattern's concrete table value.  Rewriting
follows the documented contract: the first instruction of a matched block
becomes the extension instruction encoded from the candidate's matched
`rN`/`vN`/constant bindings, and the remaining slots become NOPs
(`0x00000000`), preserving block size and image layout exactly.

## Limitations / compatibility notes

Behavioral differences from the original Win32 tools are now documented from
direct Wine experiments in `docs/wine_oracle_report.md` (reproducer:
`tests/bbtools/run_wine_oracle.sh`; the original binaries themselves are not
in this repository — see "Original binaries" below).  Key deliberate gaps:

- The original `.bbs` format is partially decoded but intentionally not
  implemented; this package reads/writes only the documented `BBSNG1` format.
- `bbfind -c[n]`, `-z`, `-C`, and `-P<n>` are accepted, but canonicalization,
  block instruction sorting, and processor selection are metadata/no-op only
  rather than full reproductions of the original passes.
- Structural matching supports the operations in `patts.bbw`: register
  renaming by first-use table, low-16-bit value/immediate substitution,
  affine/relational preconditions (`= < > !`), and dynamic extension-field
  bindings.  It does not reproduce the original opaque MD5 layering or
  canonical-hash partitioning.
- `bbsprof` ingests text profiles (`address/offset count`, `hash:h0.h1.h2.h3
  count`, `block:index count`); it does not bundle a MIPS emulator/Giano.
- `bbrewrite`/`bbfind -m` patch matched whole CFG basic blocks in place as
  extension-word + NOP fill, preserving block size and image layout.  The
  original `bbfind -m` instead *inserts* the extension word before the block
  and rewrites the ELF; that behavior is deliberately not reproduced.
- `bbfind -T` shifts image base, sections and symbols consistently but does
  not relocate branch/jump instructions themselves (the originals rewrite
  `R_MIPS_26` jump targets in relocated objects).

## Original binaries

The Microsoft Win32 binaries (`bbtools/*.exe`, `bbs.dll`, `bbw.dll`, the
`eMIPS_Configurations/` bitstreams, the prebuilt `tb/` images and the Win32
VPI DLLs) were removed from this repository.  They are archived outside the
repo at `~/emips-ms-archive/emips-ms-binaries-20261220.tar.gz` with a
`SHA256SUMS.txt` manifest, should a byte-level comparison ever be needed
again.  Nothing in this repository depends on them: test images are rebuilt
on demand from `tb/` sources by `tools/mmchain`.
