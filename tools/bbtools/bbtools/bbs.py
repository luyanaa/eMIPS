"""Modern, documented BBS (Basic Block Set) binary format.

The original Win32 bbs.dll format is undocumented.  This clean-room
implementation defines a self-consistent, versioned format:

File layout (all header/record integers are big-endian):

    offset 0    Header (52 bytes):
        char[8]  magic = "BBSNG1\\0\\0"
        u32      version = 1
        u32      arch_tag (0=NULL, 1=MIPSBE, 2=ARMLE, 3=PPCBE)
        u32      flags (reserved, 0)
        u32      basic_blocks_offset (52)
        u32      basic_blocks_size (40 * nblocks)
        u32      metadata_offset
        u32      metadata_size
        u32      code_offset
        u32      code_size
        u32      block_count
        u32      reserved (0)
    ...         nblocks fixed 40-byte records:
        u32 offset       byte offset of block relative to LAddr (load base)
        u32 size         block size in bytes
        u32 hash[4]      MD5(block machine code bytes), 4 big-endian words
        u32 srep         static replication count
        u32 drep         dynamic replication count
        u32 laddr        image load base address
        u32 code_offset  absolute file offset of block bytes, or 0 if absent
    ...         metadata region (opaque bytes; preserved on round-trip)
    ...         code region (contiguous block instruction bytes)

Blocks with code_offset == 0 have no embedded code (metadata-only BBS), in
which case matching against BBW patterns requires the image file.  When code
is embedded, bbmatch -c / bbmatch can inspect the instructions directly.

Hash note: hash is MD5 over the raw big-endian MIPS instruction bytes of the
block.  This is intentionally simple, deterministic and round-trip safe.
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Tuple

MAGIC = b"BBSNG1\x00\x00"
VERSION = 1
HEADER_FMT = ">8sIIIIIIIIIII"
HEADER_SIZE = struct.calcsize(HEADER_FMT)
BLOCK_FMT = ">IIIIIIIIII"
BLOCK_SIZE = struct.calcsize(BLOCK_FMT)

ARCH_CODES = {"NULL": 0, "MIPSBE": 1, "ARMLE": 2, "PPCBE": 3}
ARCH_NAMES = {v: k for k, v in ARCH_CODES.items()}


class BbsError(Exception):
    pass


def make_hash(code: bytes) -> Tuple[int, int, int, int]:
    digest = hashlib.md5(bytes(code)).digest()
    return tuple(int.from_bytes(digest[i:i + 4], "big") for i in range(0, 16, 4))


@dataclass
class BbsBlock:
    offset: int
    size: int
    hash: Tuple[int, int, int, int]
    srep: int = 0
    drep: int = 0
    laddr: int = 0
    code: bytes = b""

    @property
    def address(self) -> int:
        return (self.laddr + self.offset) & 0xFFFFFFFF

    def copy(self) -> "BbsBlock":
        return BbsBlock(self.offset, self.size, tuple(self.hash), self.srep,
                        self.drep, self.laddr, bytes(self.code))

    def has_code(self) -> bool:
        return bool(self.code)

    def hash_string(self) -> str:
        return ".".join(f"{h:x}" for h in self.hash)


def block_from_code(addr: int, code: bytes, base: int = 0x80000000,
                    srep: int = 1, drep: int = 0,
                    laddr: Optional[int] = None) -> BbsBlock:
    if laddr is None:
        laddr = base
    offset = (addr - laddr) & 0xFFFFFFFF
    return BbsBlock(offset, len(code), make_hash(code), srep, drep, laddr,
                    bytes(code))


@dataclass
class BbsFile:
    blocks: List[BbsBlock] = field(default_factory=list)
    arch: str = "MIPSBE"
    metadata: bytes = b""
    flags: int = 0

    @property
    def arch_tag(self) -> int:
        return ARCH_CODES.get(self.arch, 1)

    def copy(self) -> "BbsFile":
        return BbsFile([b.copy() for b in self.blocks], self.arch,
                       bytes(self.metadata), self.flags)

    def by_hash(self, digest: Sequence[int]) -> List[BbsBlock]:
        key = tuple(digest)
        return [b for b in self.blocks if tuple(b.hash) == key]

    def unique_by_hash(self) -> "BbsFile":
        seen = set()
        out = []
        for b in self.blocks:
            if b.hash in seen:
                continue
            seen.add(b.hash)
            out.append(b.copy())
        return BbsFile(out, self.arch, self.metadata, self.flags)

    # ------------------------------------------------------------ serialization
    def to_bytes(self) -> bytes:
        n = len(self.blocks)
        bb_offset = HEADER_SIZE
        bb_size = BLOCK_SIZE * n
        meta_offset = bb_offset + bb_size
        meta_size = len(self.metadata)
        code_offset = meta_offset + meta_size
        code_size = sum(len(b.code) for b in self.blocks if b.code)
        header = struct.pack(HEADER_FMT, MAGIC, VERSION,
                             self.arch_tag, self.flags, bb_offset, bb_size,
                             meta_offset, meta_size, code_offset, code_size,
                             n, 0)
        rec_bytes = bytearray()
        cur_code = code_offset
        for b in self.blocks:
            if b.code:
                coff = cur_code
                cur_code += len(b.code)
            else:
                coff = 0
            rec_bytes.extend(struct.pack(BLOCK_FMT, b.offset & 0xFFFFFFFF,
                                         b.size & 0xFFFFFFFF,
                                         b.hash[0] & 0xFFFFFFFF,
                                         b.hash[1] & 0xFFFFFFFF,
                                         b.hash[2] & 0xFFFFFFFF,
                                         b.hash[3] & 0xFFFFFFFF,
                                         b.srep & 0xFFFFFFFF,
                                         b.drep & 0xFFFFFFFF,
                                         b.laddr & 0xFFFFFFFF, coff))
        return (header + bytes(rec_bytes) + self.metadata +
                b"".join(b.code for b in self.blocks if b.code))

    @classmethod
    def from_bytes(cls, data: bytes) -> "BbsFile":
        if len(data) < HEADER_SIZE:
            raise BbsError("truncated BBS header")
        (magic, version, arch_tag, flags, bb_offset, bb_size, meta_offset,
         meta_size, code_offset, code_size, count, reserved) = struct.unpack(
            HEADER_FMT, data[:HEADER_SIZE])
        if magic != MAGIC:
            raise BbsError("bad BBS magic (not a bbtools-ng BBS file)")
        if version != VERSION:
            raise BbsError(f"unsupported BBS version {version}")
        if bb_offset + bb_size > len(data) or bb_size != count * BLOCK_SIZE:
            raise BbsError("corrupt BBS block table")
        if meta_offset + meta_size > len(data):
            raise BbsError("corrupt BBS metadata span")
        if code_offset + code_size > len(data):
            raise BbsError("corrupt BBS code span")
        blocks: List[BbsBlock] = []
        for i in range(count):
            off = bb_offset + i * BLOCK_SIZE
            f = struct.unpack(BLOCK_FMT, data[off:off + BLOCK_SIZE])
            offset, size = f[0], f[1]
            h = tuple(f[2:6])
            srep, drep, laddr, coff = f[6], f[7], f[8], f[9]
            if coff and size:
                if coff + size > len(data):
                    raise BbsError(f"block {i} code outside file")
                code = data[coff:coff + size]
            else:
                code = b""
            blocks.append(BbsBlock(offset, size, h, srep, drep, laddr, code))
        metadata = data[meta_offset:meta_offset + meta_size] if meta_size else b""
        arch = ARCH_NAMES.get(arch_tag, "MIPSBE")
        return cls(blocks, arch, metadata, flags)

    @classmethod
    def load(cls, path: str) -> "BbsFile":
        with open(path, "rb") as f:
            return cls.from_bytes(f.read())

    def save(self, path: str) -> None:
        tmp = f"{path}.tmp.bbtools.{os.getpid()}"
        with open(tmp, "wb") as f:
            f.write(self.to_bytes())
        os.replace(tmp, path)

    # ----------------------------------------------------------------- metadata
    def metadata_text(self) -> str:
        if not self.metadata:
            return ""
        return self.metadata.decode("utf-8", "replace")

    def metadata_json(self) -> Optional[dict]:
        if not self.metadata:
            return {}
        try:
            obj = json.loads(self.metadata.decode("utf-8"))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None

    def set_metadata_json(self, obj: dict) -> None:
        self.metadata = json.dumps(obj, sort_keys=True).encode("utf-8")

    # -------------------------------------------------------------- operations
    def select(self, pred) -> "BbsFile":
        return BbsFile([b.copy() for b in self.blocks if pred(b)],
                       self.arch, self.metadata, self.flags)

    def sort_key(self, how: str):
        if how == "hash":
            return lambda b: (tuple(b.hash), b.offset)
        if how == "size":
            return lambda b: (b.size, b.offset)
        if how == "static":
            return lambda b: (b.srep, b.offset)
        if how == "dynamic":
            return lambda b: (b.drep, b.offset)
        if how == "offset":
            return lambda b: (b.offset, b.size)
        raise BbsError(f"unknown sort key {how}")

    def sorted(self, how: str = "hash", reverse: bool = False) -> "BbsFile":
        key = self.sort_key(how)
        blocks = sorted((b.copy() for b in self.blocks), key=key,
                        reverse=reverse)
        return BbsFile(blocks, self.arch, self.metadata, self.flags)

    def dump(self) -> str:
        lines = ["BBS FileHeader:",
                 f"\tMagic {MAGIC!r}",
                 f"\tVersion {VERSION}",
                 f"\tArchTag {self.arch_tag:x} ({self.arch})",
                 f"\tBasicBlocksOffset {HEADER_SIZE:x}",
                 f"\tBasicBlocksSize {BLOCK_SIZE * len(self.blocks):x}",
                 f"\tMetadataSize {len(self.metadata):x}",
                 f"\tBlocks {len(self.blocks)}"]
        for i, b in enumerate(self.blocks):
            lines.append(
                f"[{i}] Off {b.offset:2x} Size {b.size:2d} Hash "
                f"[{b.hash[0]:8x} {b.hash[1]:x} {b.hash[2]:x} {b.hash[3]:x}] "
                f"SRep {b.srep} DRep {b.drep} LAddr +{b.laddr:x}")
            if b.code:
                from .mips import decode
                for j in range(0, len(b.code) - len(b.code) % 4, 4):
                    word = int.from_bytes(b.code[j:j + 4], "big")
                    pc = b.address + j
                    ins = decode(word, pc)
                    lines.append(f"    {pc:08x}  {word:08x}  {ins.text()}")
        s4 = sum(1 for b in self.blocks if b.size == 4)
        s8 = sum(1 for b in self.blocks if b.size == 8)
        sbig = sum(1 for b in self.blocks if b.size > 8)
        lines.append(f"Stats: nBlocks: {len(self.blocks)} Size=4: {s4} "
                     f"Size=8: {s8} Size>8: {sbig} ")
        return "\n".join(lines) + "\n"


def concat(a: BbsFile, b: BbsFile) -> BbsFile:
    return BbsFile([x.copy() for x in a.blocks] +
                   [x.copy() for x in b.blocks],
                   a.arch, a.metadata, a.flags)


def merge(a: BbsFile, b: BbsFile) -> BbsFile:
    """Merge two BBS files by hash; duplicate hashes combine replication counts."""
    out = a.copy()
    index = {tuple(blk.hash): blk for blk in out.blocks}
    for blk in b.blocks:
        key = tuple(blk.hash)
        if key in index:
            dst = index[key]
            dst.srep = dst.srep + blk.srep
            dst.drep = dst.drep + blk.drep
            if not dst.code and blk.code:
                dst.code = bytes(blk.code)
        else:
            nb = blk.copy()
            out.blocks.append(nb)
            index[key] = nb
    return out


def uniq(b: BbsFile) -> BbsFile:
    """Remove duplicate hashes, keeping the first occurrence."""
    return b.unique_by_hash()
