# Wine oracle report: original Win32 `bbtools` vs `bbtools-ng`

Date: 2026-12-20
Environment: Linux, Wine 10 (`/usr/bin/wine`), prefix
`/tmp/opencode/wine-bbtools`, `WINEDEBUG=-all`.
Original binaries: `bbtools/*.exe` (read-only oracle, not modified).  The
comparison below was run while they were still checked in; they have since
been removed from the repository and archived outside it at
`~/emips-ms-archive/emips-ms-binaries-20261220.tar.gz` — extract that archive
and set `ORACLE_MS_ROOT` to re-run the reproducer.
Clean-room implementation: `tools/bbtools/*` (bbtools-ng, Python).
Detailed scratch captures: `/tmp/opencode/oracle/` (not committed).
Reproducer: `tests/bbtools/run_wine_oracle.sh`.

## 0. Input constraints and test-object generation

The checked-in `tb/t1`, `tb/techo`, `tb/tdiv`, `tb/mmldiv64_test2` are linked
ELF32 MSB MIPS **executables**.  The original `bbfind.exe` rejects them:

```
$ wine bbtools/bbfind.exe -p -b /tmp/opencode/oracle/x.bbs tb/t1
Error -- No valid relocations!
Fatal -- DoElfRelocations failed
LoadImage failed			(rc=1)
```

Raw `.bin` inputs are also rejected (`Error -- <file> Unrecognized file image
format.`).  The original usage says the input must be an object file, the
output of `ld -r -d`, or the output of a previous `bbfind`.  Therefore all
original-vs-ng tests on ELF code used small relocatable MIPS objects generated
with the installed clang:

```
clang --target=mips-unknown-elf -march=mips2 -O0 -c test.c -o test.o
clang --target=mips-unknown-elf -march=mips2 -c patt2.s -o patt2.o
```

Two clang artifacts matter for interpreting the results:

* clang emits `.rel.pdr` with `R_MIPS_32` entries (symbol `loop`/`g` at
  section offsets 0 and 0x20).  The original `bbfind` appears to apply those
  relocations to `.text` at offsets 0 and 0x20, overwriting the instruction
  words with the relocated address (`0x00004000` at default base `0x4000`).
  For the clean comparisons the reproducer zeros the section-header type of
  `.rel.pdr` (`SHT_REL` -> `SHT_NULL`) before feeding the object to the
  original tool.  This is a clang-vs-original-toolchain artifact, but it is
  also a genuine robustness gap in the original relocation pass.
* `R_MIPS_PC16` (branch relocation) was also miscomputed by the original
  while other `R_MIPS_26` jumps were relocated correctly
  (`PC16: PC=400c A=ffff ==> 2ffb ~> ffff4010`).  Test objects used for
  matching therefore avoid PC-relative relocations.

All `bbtools/*.exe`, `bbtools/*.dll`, and `tb/bbtools/patts.bbw` sources were
left untouched.

## 1. Original `.bbs` layout vs `BBSNG1`

### 1.1 Observed original `.bbs` format (12-block `test.o` example)

Header is a fixed 0x40 bytes.  All integer fields except the first tag are
32-bit **little-endian**.  `bbdump.exe` prints the first tag as four bytes,
and the rest as ordinary numbers.

| Offset | Size | Meaning (inferred from `bbdump` + hex) |
|---|---|---|
| 0x00 | 4 | `FileTag[4]` = `7f 45 4c 46` — literally the ELF magic bytes |
| 0x04 | 4 | `ArchTag` u32 = `8` (ELF `EM_MIPS`) |
| 0x08 | 4 | `IsLittleEndian` u32 = `0` (MIPSBE) |
| 0x0c | 4 | `BasicBlocksOffset` u32 = `0x40` |
| 0x10 | 4 | `BasicBlocksSize` u32 (sum of block code sizes, e.g. `0xf4`) |
| 0x14 | 4 | `MetadataOffset` u32 (e.g. `0x174`) |
| 0x18 | 4 | `MetadataSize` u32 = `N * 0x40` (e.g. 12*64 = `0x300`) |
| 0x1c..0x3f | 36 | zero padding |

First 256 bytes of the original `test.o` `.bbs` (`orig_test.bbs`, 1140 bytes):

```
000000 7f 45 4c 46 08 00 00 00 40 00 00 00 f4 00 00 00  >.ELF....@.......<
000010 74 01 00 00 00 03 00 00 00 00 00 00 00 00 00 00  >t...............<
000020 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00  >................<
*
000040 00 00 40 00 af bf 00 14 af be 00 10 03 a0 f0 25  >..@............%<
000050 af c4 00 0c af c5 00 08 af c0 00 04 af c0 00 00  >................<
000060 00 00 40 00 00 00 00 00 8f c1 00 00 8f c2 00 08  >.............<....
000070 00 22 08 2a 10 20 00 1c 00 00 00 00 08 00 10 11  >.".*. ..........<
000080 00 00 00 00 93 c1 00 0f 30 21 00 01 10 20 00 09  >........0!... ..<
000090 00 00 00 00 08 00 10 17 00 00 00 00 8f c2 00 00  >................<
0000a0 8f c1 00 04 00 22 08 21 af c1 00 04 08 00 10 23  >.....".!.......#<
0000b0 00 00 00 00 8f c2 00 00 8f c1 00 04 00 22 08 23  >.............".#<
0000c0 af c1 00 04 08 00 10 23 00 00 00 00 08 00 10 25  >.......#.......%<
0000d0 00 00 00 00 8f c1 00 00 24 21 00 01 af c1 00 00  >........$!......<
0000e0 08 00 10 0a 00 00 00 00 8f c2 00 04 03 c0 e8 25  >...............%<
0000f0 8f be 00 10 8f bf 00 14 27 bd 00 18 03 e0 00 08  >........'.......<
000100
```

Observations:

* The file starts with ELF magic but is **not** an ELF file (`bbdump` reads it
  as a bbtools BBS; `file` would identify it only by magic).  There is no
  separate `BBS...` magic string.
* At `BasicBlocksOffset` (`0x40`) is the concatenated **relocated** block
  code.  In this example block 0 starts `00 00 40 00 af bf 00 14 ...`
  (instruction at image offset 0 was overwritten by `0x4000` by the clang
  `.rel.pdr` interaction described above).  Jumps are relocated:
  `08000011` in the input became `08001011` (jump to 0x4044 at base 0x4000).
* The metadata span is an array of fixed **64-byte records**, one per block
  (`MetadataSize = 64*N`).  In `test.o`, metadata starts at `0x174`; in the
  simpler `patt2.o` example it starts at `0x54`.  In some outputs there are
  zero bytes between the end of the code span and `MetadataOffset`
  (observed 0 bytes on one-block `t.o`, 8 bytes on `patt2.o`, 0x40 bytes on
  `test.o`); use the header offsets rather than assuming adjacency.
* A zero-padded 64-byte example record (from `patt2.o`, metadata at `0x54`):

```
000050                   00 00 00 00 0a 05 f9 37 4f 48 dc 21
000060 28 65 2b a5 ce f4 6a b7 0c 00 00 00 00 00 00 00  (e+..j..........<
000070 01 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00  ................<
000080 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00  ................<
000090 00 00 00 00                                      ....<
```

Record fields inferred and verified against all 12 blocks of `test.o`:

| Record offset | Size | Meaning |
|---|---|---|
| 0x00 | 16 | **MD5 of the block's raw code bytes**, stored as raw digest bytes |
| 0x10 | 4 | Size in bytes (u32 LE) |
| 0x14 | 4 | Code offset within the `BasicBlocks` span (u32 LE; cumulative block sizes) |
| 0x18 | 4 | `SRep` static replication count (u32 LE; default 1) |
| 0x1c | 4 | `DRep` dynamic replication count (u32 LE; default 0) |
| 0x20 | 4 | `LAddr` — image/load address **relative to the relocation base** (u32 LE) |
| 0x24 | 28 | zero/reserved |

Confirmation of the hash: for block 1 of `test.o` the code bytes are
`8fc100008fc200080022082a1020001c00000000`; `MD5(code)` is
`af3e7443dc5d8f746c54e7114ba98c39`, exactly the 16 metadata bytes for the
record.  `bbdump` displays each 4-byte chunk byte-swapped as a little-endian
word (`43743eaf 748f5ddc 11e7546c 398ca94b`), so its displayed words look
different from `md5sum`/Python display even though the stored digest is the
ordinary MD5 digest.

`Off` vs `LAddr` are distinct: in `test.o`, block 10 has `Off = 0xc4`
(code offset in the BBS code span) and `LAddr = +0xf0` (image offset of the
block in the relocated image).  `bbdump` prints `[10] Off c4 Size 14 ...
LAddr +f0`.

Original `bbdump` sample (first blocks):

```
Read BBS file /tmp/opencode/oracle/orig_test.bbs [244:768] 12 basic blocks
BBS FileHeader:
	FileTag[4]: 7f 45 4c 46
	ArchTag:    8
	IsLittleEndian:    0
	BasicBlocksOffset:       40
	BasicBlocksSize:       f4
	MetadataOffset:      174
	MetadataSize:      300
File contains 12 basic blocks:
[0] Off  0 Size 40 Hash [f347fcc4 d3ef4832 e694356 c1597b8e] SRep 1 DRep 0 LAddr +0
	[  0]     4000 sll	t0,zero,0
	[  4] afbf0014 sw	ra,14(sp)
...
[1] Off 28 Size 20 Hash [43743eaf 748f5ddc 11e7546c 398ca94b] SRep 1 DRep 0 LAddr +28
	[  0] 8fc10000 lw	at,0(s8)
```

### 1.2 `BBSNG1` differences

`tools/bbtools/bbdump` on the equivalent ng BBS:

```
BBS FileHeader:
	Magic b'BBSNG1\x00\x00'
	Version 1
	ArchTag 1 (MIPSBE)
	BasicBlocksOffset 34
	BasicBlocksSize 258
	MetadataSize 67
	Blocks 15
[0] Off  0 Size 40 Hash [c850a389 2aec4924 e1eceeb2 9037fcff] SRep 1 DRep 0 LAddr +0
    00000000  27bdffe8  addiu	r29,r29,-0x18
...
```

Differences confirmed:

* Completely different magic/header (`BBSNG1\0\0`, version, BE fields,
  0x34-byte header) and record layout (`bbtools/bbs.py`), not byte-compatible
  with the original `.bbs`.  Cross-reading fails both ways:
  original `bbdump.exe` on ng BBS: `Short read(64?...) or bad BBS file`
  (rc=1); ng `bbdump` on original BBS: `ReadBbs failed: bad BBS magic`.
* ng stores/prints hash as BE words of the MD5 digest; the digest algorithm
  is the same raw MD5 over block code where the code bytes are identical.
  (On `test.o` the blocks differ because original relocated code and ng did
  not, so their hashes naturally differ there.  On `patt2.o` the code is
  identical and the stored MD5 digest matches.)
* ng `bbdump` uses `Off` for image/record offset and `LAddr +0` for generated
  files; original separates `Off` (code-span offset) and `LAddr` (image
  offset).  ng `bbdump` also prints `Stats: ...`, original does not, and ng
  does not print the `Read BBS file ...` line.
* Both formats carry size, SRep, DRep and a 4-word MD5 hash structure, but
  the original 64-byte record has a different field order and reserves
  28 bytes; BBSNG1 has its own layout and optional code `coff` field.

## 2. `bbdump` comparison (same input, original vs ng)

On the generated `test.o`:

| Aspect | Original | ng |
|---|---|---|
| Blocks reported | **12** | **15** |
| Block addresses/offsets | Block list `Off` = code offset, `LAddr` = image offset; disasm lines show `[relative offset] word` | `Off` = image offset, `LAddr +0`; disasm lines show 8-digit address, word |
| Hash display | bytes swapped per 4-byte word | big-endian digest words, no leading zeros in `%x` |
| Register names | MIPS ABI names: `zero at v0 v1 a0.. s0.. t0.. sp s8 ra` | `r0 r1 ... r31` |
| Immediate format | bare hex (`addiu at,at,12`, `lbu at,f(s8)`) | `0x12`, `0x1`, offsets like `f(r30)` |
| Branch target in block dump | relative to block/`LAddr` (e.g. `beq at,zero,80`) | absolute image offset (`beq r1,r0,a8`) |
| Header/log lines | `Read BBS file ... [code:meta]`, `File contains ...` | `BBS FileHeader`, `Blocks N`, trailing `Stats:` |

Block **selection** also differs on `test.o`: original has 12 blocks and ng
has 15.  Original emits blocks at the entry point and at branch/jump target
addresses derived from branch analysis, and skips non-targeted function-entry
blocks (e.g. `g` entry at 0xc4 and fallthrough/target block at 0x104 are
absent); ng partitions the whole executable text linearly (includes blocks
at 0xc4, 0xe8, 0x104).  On `patt2.o`, original has 1 block (only the block
at offset 0), ng has 2 blocks (also the `other` block at 0xc).  Original
`-b` creates the same blocks with or without `-p`; `-p` only prints the
branch analysis table.

Instruction decoding itself was identical where the same words were decoded
(e.g. `lw`, `sw`, `jr`, `j`, `beq`, `bne`, `slt`, `sltu`, `addiu`, `andi`,
`lbu`, `or`, `addu`, `subu`, `sll`, `srl`, `sra`); differences are naming,
addressing/relocation and formatting.

## 3. `bbmatch` comparison

Test: `tb/bbtools/patts.bbw` against the original/ng BBS for `patt2.o`
(block 0 is `lw r2,10(r1); jr r2; addiu r1,r1,18`, candidate block has
immediates `0xa` and `0x12` instead of `0x10`/`0x18`).

* **Matching semantics**: both match the candidate block (structural match
  despite different concrete immediate values, binding the candidate's
  `a`/`12` values).  Original:
  ```
  Attempting pattern #0:
  Regs: 0 29 31
  Values: {0,6,10} {8,6,18}
  Code: ...
  Gottamatch @0:
  Regs: 0 1 2
  Values: {0,6,a} {8,6,12}
  Code: ...
  Got 1 matches and 0 partial matches
  ```
  ng: `Block[0] Off 0 matches pattern return` / `Got 1 matches`.  Original
  non-verbose output literally prints `Gottamatch @0:` (no space/typo) and
  `N partial matches`; ng prints a different message and no partial count.
* **Verbose** (`-v`): original prints each pattern dump and
  `Block[0] no match (3)` for nonmatches; ng differs in format.
* **`bbmatch -c`**: original requires `bbmatch -c PattFilename BBSFilename`
  (the pattern file is effectively ignored/needed as dummy argument; `-c`
  dumps the BBS blocks to stdout as a BBW skeleton).  Output format is very
  close to `patts.bbw`:
  ```

  [bbname block_0]
  MIPSBE
  [encoding]
  b26.6:c011111;
  [code 12]
  a00228c
  8004000
  12002124
  [disasm]
  lw	r2,a(r1)
  jr	r2
  addiu	r1,r1,12
  [registers 3]
  0,1,2
  [values 2]
  {0,6,a}
  {8,6,12}
  ```
  ng `-c` output differences observed:
  * ng names blocks `blk_0`, `blk_28`, ...; original `block_0`, `block_1`, ...
  * original default encoding is `b26.6:c011111;` (all blocks in the test
    output); ng default is `b26.6:c000000;`
  * original emits a `[values N]` section with `{offset,type,value}` for
    immediates; ng omitted `[values]` in the tested output
  * both use little-endian integer hex of the big-endian code words with no
    leading zeros (`a00228c`, `8004000`), and the same first-use register
    numbering (`[registers 3] 0,1,2` for the 3-instruction block)
  * ng disasm shows `0x12`, original shows `12`; original prints branch
    targets relative to block (e.g. `beq r2,r0,80` vs ng `a8`).
* **Encoding produced**: original `bbrewrite -v`/`bbfind -m` log prints
  `Encoding return with rules=[v1=v0+8]b26.6:c011111;b21.5:r1;b16.5:r2;b0.16:v1;`
  and encodes the candidate extension word as `0x7c220012`; ng
  `bbfind -m` encoded the same word `0x7c220012` for this block.  So the
  BBW encoding formula/binding is compatible for this pattern.

## 4. `bbfind -d` disassembly comparison

On `patt2.o`:

* Original (`-d`) prints absolute addresses starting at default base
  `0x4000`, a symbol label (`patt:`), ABI register names and resolved
  branch/jump targets with symbol annotation:
  ```
   Disassembling 5 instructions for section 0:
  Address  [ Offset ]  Content   Instruction
  patt:
      4000 [       0] 8c22000a   lw	v0,a(at)
      4004 [       4]   400008   jr	v0
      4008 [       8] 24210012   addiu	at,at,12
  other:
      400c [       c]  8001000   j	4000 <patt>
      4010 [      10]        0   nop
  ```
  (`j` word was relocated from `08000000` to `08001000` at base 0x4000.)
* ng (`-d`) prints section-relative addresses starting at 0, `rN` names,
  no relocation applied and no symbol labels:
  ```
  00000000: 8c22000a  lw	r2,a(r1)
  00000004: 00400008  jr	r2
  00000008: 24210012  addiu	r1,r1,0x12
  0000000c: 08000000  j	0x00000000
  ```
* `-T`: original default relocated base is `0x4000` and `-T 0x80000000`
  changes relocated code/addresses accordingly (`-T 0` gives base 0).
  ng accepts `-T`, but only sets the image base: disasm addresses still
  start at 0, code is not relocated, and `bbdump` for `-T 0x4000` on this
  object shows a **wrapped offset** `Off ffffc000 ... LAddr +4000`
  (because offset = 0 - 0x4000 mod 2^32).  This is an ng behavioral bug
  relative to the original; the offline report notes it without changing
  code/tests.
* `bbfind -s`: on these clang relocatable objects the original `-s` wrote
  an empty 0-byte symbols file (even with `-v 2`/`-p`), while ng wrote
  `loop`/`g`/`test.c` symbols.  Could be an input/toolchain format
  difference (clang `.symtab`/section layout) rather than a semantic rule;
  recorded as unresolved, not forced.

## 5. `bbfind -m` and `bbrewrite` patch behavior

Using `patt2.o` (matching block `return`) and `patts.bbw`:

* Original `bbfind.exe -m tb/bbtools/patts.bbw patt2.o out.o` (rc=0):
  prints `Will rewrite 1 matching basic blocks`, and **rewrites by inserting
  the extension instruction before the matched block while preserving the
  original block instructions**.  In `.text`:

```
input .text (5 words, 0x14 bytes):
  8c22000a 00400008 24210012 08000000 00000000

original output image .text (6 words, 0x18 bytes, at file offset 0x200):
  7c220012 8c22000a 00400008 24210012 08001000 00000000
  ^extension ^original block preserved       ^relocated j 0x4000
```

  The output `out.o` is not the input ELF with bytes patched: original
  `bbfind` emits a newly synthesized stripped ELF executable (header type
  EXEC, entry `0x8000`, base `0x4000`, reused `.text` at vaddr `0x4000` /
  file offset `0x200`; file shrank from 804 to 560 bytes).  `-p -m` also
  works this way.
* ng `tools/bbtools/bbfind -m tb/bbtools/patts.bbw patt2.o out.o` (rc=0):
  prints `Will rewrite 1 matching basic blocks`; rewrites the block **in
  place** preserving the input ELF layout and block size: it changes the
  first word to `7c220012` and fills the remaining block slots with NOPs
  (`00000000`), leaving the `j` word unrelocated:
  ```
  ng output .text (still 0x14 bytes, file offset 0x40):
  7c220012 00000000 00000000 08000000 00000000
  ```
  Extension word matches original; insertion-vs-replacement and output
  image/relayout differ fundamentally.  This matches ng README's documented
  in-place contract but is **not** the original behavior.
* Original `bbrewrite.exe -v patts.bbw orig_patt2.bbs image.o`: matched the
  pattern (`Gottamatch @0:`), logged
  `Encoding return with rules=...`, but did **not change any bytes** of the
  ELF object, the bbfind-generated image, a copy with `LAddr` patched to
  0x4000, or a raw 12-byte image (all `cmp` identical; rc=0).  No
  `Will rewrite` line was emitted.  ng `bbrewrite -v` rewrote the object in
  place and logged `rewrite 0x00000000 size 12 pattern return -> 0x7c220012`
  / `optimized image`.  Thus original `bbrewrite`'s observable rewrite
  contract on these inputs is a no-op (or requires a different image/flow
  not found), and ng's in-place rewrite is not confirmed compatible with it.

## 6. `m2v` CLI and output comparison

Original usage (`wine bbtools/m2v.exe` with no args):

```
	m2v revision 1.0, 09/19/07
	Convert a bbw file into a synthesizable extension for eMIPS.
	Usage: ...\m2v.exe [-v] bbw_PattFilename [VerilogOutfileName]
		-v makes it verbose
		default Verilog output file is a.v
```

Running original on `tb/bbtools/patts.bbw` output to
`/tmp/opencode/oracle/orig_patts.v`:

* It processes only the first pattern (`return`) in `Basic Block Dump`, then
  fails parsing the sample's `[encoding]` preconditions:
  ```
  Parsing register relationships (pre-conditions)
  ERROR: parsing pre-conditions
         expected a register
  Parsing instruction encoding
  ERROR: parsing instruction encoding
         expected a bit-field expression
     extension is encoded as: 0x0
  ...
  ERROR: instruction type, 0x8c220010 is not implemented yet!
  ERROR: instruction type, 0x400008 is not implemented yet!
  ERROR: instruction type, 0x24210018 is not implemented yet!
  ...
  ERROR: failed to read m2v_mod_bp.v
  ERROR: failed to read m2v_ex_bp.v
  ERROR: failed to read m2v_state_mc.v
  ...
  FAIL: m2v completed with failures and or multiple warnings
  return code = 300
  ```
  Wine exits with rc=44 (300 & 0xff).  It still writes a partial 3262-byte
  `orig_patts.v` with `module ext_id(...)` ports (`DIMM`, `JMPADD`,
  `REGWRITE`, `RI`, `RS`, `RT`, `SLL128`, `CLK/EN/INSTR/PC/RESET`) and
  `opcode_match = (op_r == 15)`.  It also requires external template files
  `m2v_mod_bp.v`, `m2v_ex_bp.v`, `m2v_state_mc.v`, which are not present
  in this repo (`find . -name 'm2v_*'` finds none matching those).
* ng `tools/m2v/m2v -v tb/bbtools/patts.bbw /tmp/opencode/oracle/ng_patts.v`
  exits 0 and compiles all three patterns (`return` opcode=0x1f,
  `__ull_div` opcode=0x1e, `R_DrawColumnLoop_c` opcode=0x1d) into a
  self-contained ~33 KB Verilog file with `ext_id` core and `extension0`
  wrapper (different port list/interface style from original partial
  output), plus a JSON manifest (`ng_patts.v.manifest.json`) containing
  `status: ok` and pattern metadata.  ng has additional CLI options
  (`-o`, `--module`, `--wrapper-name`, `--no-wrapper`, `--scheduler`,
  `--manifest`, `--no-manifest`, `--skip-unsupported`, `--version`) not in
  original, and does not need the template files.
* Original log derives the Verilog module name from the output path string
  (`Writing Verilog module, /tmp/.../orig_patts, to ...`) while emitting
  `module ext_id` in the file; ng names are explicit CLI options.

## 7. `patts.bbw` round-trip and SHA-256

* `sha256sum tb/bbtools/patts.bbw` =
  `18cbfa8a17cd75c0662f63c1db2c579131300d8ebebc31259b0fc90870c62ca8`
  (1185 bytes; MD5 `e0e4ed48f1481368291057cccb9a0ef5`).
* Original tools `bbmatch`/`m2v` read `patts.bbw` successfully; there is no
  original BBW-rewriter utility in `bbtools/`.  `bbmatch -c` generates a new
  BBW skeleton from a BBS (not a round-trip of the input BBW).  Original
  `bbfind -m` outputs are patched **image** files, not BBW files.
* ng `BbwFile.load(...).to_bytes()` reproduces `patts.bbw` byte-for-byte
  (same SHA-256); byte-exact round-trip confirmed.  (See reproducer script.)

## 8. Summary: compatible vs different, and ng gap list

### Confirmed compatible

* `patts.bbw` syntax parsing and byte-exact round-trip in ng (including
  `[valuess]` spelling and little-endian code-word hex representation).
* BBW extension encoding/binding formula for the tested `return` pattern:
  original and ng both produce extension word `0x7c220012` for the
  `patt2.o` candidate values.
* Hash algorithm: both use raw 16-byte MD5 of block code; only storage/display
  order differs.
* Structural pattern matching semantics for `patts.bbw` against a block with
  different concrete immediates (both matched and bound candidate values).
* Core MIPS-II instruction decode for the tested instructions.
* CLI names/options largely mirror the original help strings.

### Confirmed different / incompatible

* `.bbs` binary format: original custom header starting with ELF magic,
  LE metadata records, separate code-offset/`LAddr`; ng `BBSNG1` is
  completely different and neither tool reads the other's files.
* Original `bbfind` block discovery is branch/target oriented (12 blocks vs
  ng's 15 on `test.o`; 1 vs 2 on `patt2.o`), while ng linearly partitions
  all text.
* Original `bbfind` relocates code (default base `0x4000`; `-T` changes
  base and rewrites R_MIPS_26/labels) and displays relocated absolute
  addresses plus ELF symbols; ng does not relocate instructions and
  addresses start at 0.  ng `-T` produces wrapped negative block offsets
  (`ff ffc000`) rather than relocating.
* `bbfind -m`: original **inserts** the extension word before the matched
  block (block and rest preserved, code size grows) and synthesizes a new
  stripped ELF executable at base 0x4000; ng replaces the whole matched
  block in place with extension + NOPs, preserving size and input ELF
  layout, and leaves branches unrelocated.  Encoding word itself matches.
* `bbrewrite`: original matched/encoded but made no observable file change
  on tested ELF/raw images; ng rewrites in place (contract differs).
* `bbmatch -c`: original default encoding `b26.6:c011111;` and emits
  `[values]` entries, names `block_N`; ng default `b26.6:c000000;`, omits
  `[values]` in tested output, names `blk_N`; message/disasm formats differ.
* `bbdump`/`-d` output formatting differs (ABI vs `rN` registers, hex
  immediate style, branch target base, address width, symbols, stats).
* `m2v`: original is template-driven (`m2v_mod_bp.v`, `m2v_ex_bp.v`,
  `m2v_state_mc.v` missing) and failed on the checked-in `patts.bbw`
  encoding/instructions with partial output/rc=300; ng is self-contained,
  compiles all three patterns, emits a different full wrapper/interface and
  manifest.  Original CLI has fewer options and default `a.v`.
* Original `bbfind -s` produced empty symbol files on the clang test objects
  while ng emitted symbols (possible input/format artifact; unresolved).

### Whether ng needs changing to match original

* If the requirement is **strict behavioral/byte compatibility with the
  closed tools**, ng needs changes in: `.bbs` reader/writer format, original
  block-discovery rules, relocation/`-T` handling, `bbfind -m` insertion +
  ELF image regeneration, `bbmatch -c` defaults/`[values]`/naming, and
  `bbdump` formatting; original `bbfind -s`/`bbrewrite` behavior would need
  clarification on a non-clang input.  The ng `-T` negative-offset bug
  should be fixed regardless.
* If the requirement is a clean-room replacement with its own documented
  modern format, the current ng behavior is internally consistent and
  documented in `tools/bbtools/README.md`, but it is **not** a drop-in
  replacement for original `.bbs` files or original `bbfind -m` patch
  byte layout.  The report records these as deliberate compatibility
  gaps rather than code changes in this task.
