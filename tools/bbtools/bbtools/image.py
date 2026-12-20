"""Image loading: ELF32 MSB MIPS executables/objects and raw binary mapping."""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .mips import MASK32, decode_block, disassemble_word, u32

ELF_MAGIC = b"\x7fELF"
EM_MIPS = 8
PT_LOAD = 1
PF_X = 1
SHT_SYMTAB = 2
SHT_STRTAB = 3
SHF_ALLOC = 0x2
SHF_EXECINSTR = 0x4
STT_FUNC = 2


class ImageError(Exception):
    pass


@dataclass
class Segment:
    vaddr: int
    memsz: int
    data: bytearray
    file_offset: int = 0
    flags: int = 0
    executable: bool = False

    def contains(self, addr: int) -> bool:
        return self.vaddr <= addr < self.vaddr + self.memsz

    def read(self, addr: int, size: int) -> bytes:
        off = addr - self.vaddr
        if off < 0 or off + size > self.memsz:
            raise ImageError(f"read out of range at 0x{addr:08x} size {size}")
        chunk = bytes(self.data[off:off + size])
        if len(chunk) < size:
            chunk += b"\x00" * (size - len(chunk))
        return chunk

    def write(self, addr: int, data: bytes) -> None:
        off = addr - self.vaddr
        if off < 0 or off + len(data) > self.memsz:
            raise ImageError(f"write out of range at 0x{addr:08x} size {len(data)}")
        if len(self.data) < off + len(data):
            self.data.extend(b"\x00" * (off + len(data) - len(self.data)))
        self.data[off:off + len(data)] = data


@dataclass
class Symbol:
    name: str
    value: int
    size: int = 0
    stype: int = 0
    bind: int = 0


@dataclass
class Section:
    name: str
    sh_type: int
    flags: int
    addr: int
    offset: int
    size: int
    link: int = 0
    entsize: int = 0


class Image:
    """A loadable memory image with file-layout-preserving patch support."""

    def __init__(self, raw: bytes, base: int, segments: List[Segment],
                 entry: int, architecture: str = "MIPSBE",
                 sections: Optional[List[Section]] = None,
                 symbols: Optional[List[Symbol]] = None,
                 is_elf: bool = False):
        self.raw = bytes(raw)
        self.base = base & MASK32
        self.segments = segments
        self.entry = entry & MASK32
        self.architecture = architecture
        self.sections = sections or []
        self.symbols = symbols or []
        self.is_elf = is_elf
        self._patches: Dict[int, bytes] = {}

    # ------------------------------------------------------------------ loads
    @classmethod
    def load(cls, path: str, base: Optional[int] = None) -> "Image":
        with open(path, "rb") as f:
            data = f.read()
        if data[:4] == ELF_MAGIC:
            return cls.from_elf(data, relocate_base=base)
        if base is None:
            base = 0x80000000
        seg = Segment(base, len(data), bytearray(data), 0, PF_X | 2 | 4, True)
        return cls(data, base, [seg], base, "MIPSBE", [], [], False)

    @classmethod
    def from_elf(cls, data: bytes, relocate_base: Optional[int] = None) -> "Image":
        if len(data) < 52:
            raise ImageError("truncated ELF header")
        magic, e_class, e_data, e_version = data[:4], data[4], data[5], data[6]
        if magic != ELF_MAGIC:
            raise ImageError("not an ELF file")
        if e_class != 1:
            raise ImageError("only ELF32 is supported")
        if e_data != 2:
            raise ImageError("only big-endian (MSB) ELF is supported")
        (e_type, e_machine, e_version2, e_entry, e_phoff, e_shoff,
         e_flags, e_ehsize, e_phentsize, e_phnum, e_shentsize, e_shnum,
         e_shstrndx) = struct.unpack(">HHIIIIIHHHHHH", data[16:52])
        if e_machine != EM_MIPS:
            raise ImageError(f"unsupported ELF machine {e_machine} (expected MIPS)")
        if e_phoff + e_phnum * e_phentsize > len(data):
            raise ImageError("truncated program headers")
        segments: List[Segment] = []
        for i in range(e_phnum):
            off = e_phoff + i * e_phentsize
            (p_type, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz,
             p_flags, p_align) = struct.unpack(">IIIIIIII", data[off:off + 32])
            if p_type != PT_LOAD or p_memsz == 0:
                continue
            vaddr = p_vaddr
            if p_offset + p_filesz > len(data):
                raise ImageError("PT_LOAD extends beyond file")
            buf = bytearray(data[p_offset:p_offset + p_filesz])
            if p_memsz > p_filesz:
                buf.extend(b"\x00" * (p_memsz - p_filesz))
            segments.append(Segment(vaddr, p_memsz, buf, p_offset, p_flags,
                                    bool(p_flags & PF_X)))
        sections: List[Section] = []
        shstr = b""
        raw_sections: List[Tuple[int, ...]] = []
        if e_shoff and e_shnum:
            if e_shoff + e_shnum * e_shentsize > len(data):
                raise ImageError("truncated section headers")
            for i in range(e_shnum):
                off = e_shoff + i * e_shentsize
                fields = struct.unpack(">IIIIIIIIII", data[off:off + 40])
                raw_sections.append(fields)
            if e_shstrndx < len(raw_sections):
                f = raw_sections[e_shstrndx]
                shstr = data[f[4]:f[4] + f[5]]
        def get_name(off: int) -> str:
            end = shstr.find(b"\x00", off)
            if end < 0:
                end = len(shstr)
            return shstr[off:end].decode("ascii", "replace")
        for f in raw_sections:
            name_off, sh_type, sh_flags, sh_addr, sh_offset, sh_size, sh_link, sh_info, sh_addralign, sh_entsize = f
            sections.append(Section(get_name(name_off), sh_type, sh_flags,
                                    sh_addr, sh_offset, sh_size, sh_link, sh_entsize))
        if not segments:
            # ET_REL / relocatable object: map allocated sections.
            for sec in sections:
                if sec.flags & SHF_ALLOC and sec.size:
                    buf = bytearray(data[sec.offset:sec.offset + sec.size])
                    segments.append(Segment(sec.addr, sec.size, buf, sec.offset,
                                            sec.flags, bool(sec.flags & SHF_EXECINSTR)))
        if not segments:
            raise ImageError("ELF has no loadable segments or allocated sections")
        symbols = parse_elf_symbols(data, raw_sections, sections, e_shstrndx)
        base = min(s.vaddr for s in segments)
        if relocate_base is not None:
            delta = (relocate_base - base) & MASK32
            # Keep segments, section/code ranges and absolute symbols
            # consistent with the relocated base; otherwise code_ranges()
            # still points at the old addresses and block offsets wrap
            # around 0xffffffff.
            for seg in segments:
                seg.vaddr = (seg.vaddr + delta) & MASK32
            for sec in sections:
                if sec.flags & SHF_ALLOC:
                    sec.addr = (sec.addr + delta) & MASK32
            if e_type != 1:  # ET_REL symbol values are section-relative
                for sym in symbols:
                    if sym.value:
                        sym.value = (sym.value + delta) & MASK32
            e_entry = (e_entry + delta) & MASK32
            base = relocate_base
        return cls(data, base, segments, e_entry, "MIPSBE", sections, symbols, True)

    # ---------------------------------------------------------------- access
    def segment_for(self, addr: int) -> Optional[Segment]:
        for seg in self.segments:
            if seg.contains(addr):
                return seg
        return None

    def read(self, addr: int, size: int) -> bytes:
        """Read memory, spanning adjacent segments if necessary."""
        addr &= MASK32
        out = bytearray()
        cur, remain = addr, size
        while remain > 0:
            seg = self.segment_for(cur)
            if seg is None:
                # allow reading a contiguous region that crosses at most one gap
                raise ImageError(f"address 0x{cur:08x} not mapped")
            n = min(remain, seg.vaddr + seg.memsz - cur)
            out.extend(seg.read(cur, n))
            cur += n
            remain -= n
        return bytes(out)

    def try_read(self, addr: int, size: int) -> Optional[bytes]:
        try:
            return self.read(addr, size)
        except ImageError:
            return None

    def write(self, addr: int, data: bytes) -> None:
        """Write bytes into the in-memory image and remember file patch."""
        addr &= MASK32
        seg = self.segment_for(addr)
        if seg is None:
            raise ImageError(f"address 0x{addr:08x} not mapped")
        if addr - seg.vaddr + len(data) > seg.memsz:
            raise ImageError(f"write crosses segment end at 0x{addr:08x}")
        seg.write(addr, data)
        # record patch at address granularity
        self._patches[addr] = bytes(data)

    def patch_bytes(self, addr: int, data: bytes) -> None:
        self.write(addr, data)

    def code_ranges(self) -> List[Tuple[int, int, int]]:
        """Return (vaddr, size, file_offset_or_0) executable ranges."""
        ranges: List[Tuple[int, int, int]] = []
        for sec in self.sections:
            if (sec.flags & SHF_EXECINSTR) and sec.size and sec.sh_type != 8:  # not NOBITS
                ranges.append((sec.addr & MASK32, sec.size, sec.offset))
        if ranges:
            return sorted(ranges)
        for seg in self.segments:
            if seg.executable and seg.memsz:
                ranges.append((seg.vaddr & MASK32, seg.memsz, seg.file_offset))
        if not ranges:
            for seg in self.segments:
                ranges.append((seg.vaddr & MASK32, seg.memsz, seg.file_offset))
        return sorted(ranges)

    def executable_bytes(self) -> List[Tuple[int, bytes]]:
        out = []
        for start, size, _off in self.code_ranges():
            out.append((start, self.read(start, size)))
        return out

    # --------------------------------------------------------------- symbols
    def function_symbols(self) -> List[Symbol]:
        return [s for s in self.symbols if s.stype == STT_FUNC and s.value]

    def symbol_text(self) -> str:
        lines = []
        for s in sorted(self.symbols, key=lambda x: (x.value, x.name)):
            if not s.name:
                continue
            lines.append(f"{s.value:08x} {s.size:x} {s.name}")
        return "\n".join(lines) + ("\n" if lines else "")

    # ----------------------------------------------------------------- write
    def to_bytes(self, extra_patches: Optional[Dict[int, bytes]] = None) -> bytes:
        """Serialize the original file, applying all address patches in place."""
        patches = dict(self._patches)
        if extra_patches:
            patches.update(extra_patches)
        if not patches:
            return self.raw
        if self.is_elf:
            buf = bytearray(self.raw)
            # apply in address order; patches may overlap (last wins by address order)
            for addr in sorted(patches):
                data = patches[addr]
                seg = self.segment_for(addr)
                if seg is None:
                    raise ImageError(f"patch at unmapped address 0x{addr:08x}")
                off = seg.file_offset + (addr - seg.vaddr)
                end = off + len(data)
                if end > len(buf):
                    # BSS / non-file-backed write: cannot preserve file layout.
                    raise ImageError("patch falls outside file-backed ELF data")
                buf[off:end] = data
            return bytes(buf)
        # raw binary
        buf = bytearray(self.raw)
        for addr in sorted(patches):
            data = patches[addr]
            off = addr - self.base
            if off < 0 or off + len(data) > len(buf):
                raise ImageError("patch falls outside raw image")
            buf[off:off + len(data)] = data
        return bytes(buf)

    def write_file(self, path: str) -> None:
        import os
        tmp = path + ".tmp.bbtools"
        with open(tmp, "wb") as f:
            f.write(self.to_bytes())
        os.replace(tmp, path)


def min_load_vaddr(data: bytes, phoff: int, phnum: int, phentsize: int) -> int:
    vals = []
    for i in range(phnum):
        off = phoff + i * phentsize
        p_type, _o, p_vaddr, _p, _fs, p_memsz, _fl, _al = struct.unpack(
            ">IIIIIIII", data[off:off + 32])
        if p_type == PT_LOAD and p_memsz:
            vals.append(p_vaddr)
    return min(vals) if vals else 0


def parse_elf_symbols(data: bytes, raw_sections: List[Tuple[int, ...]],
                      sections: List[Section], shstrndx: int) -> List[Symbol]:
    symbols: List[Symbol] = []
    for idx, f in enumerate(raw_sections):
        name_off, sh_type, sh_flags, sh_addr, sh_offset, sh_size, sh_link, sh_info, sh_align, sh_entsize = f
        if sh_type != SHT_SYMTAB or sh_entsize < 16 or sh_link >= len(raw_sections):
            continue
        strf = raw_sections[sh_link]
        strtab = data[strf[4]:strf[4] + strf[5]]
        count = sh_size // sh_entsize
        for i in range(count):
            off = sh_offset + i * sh_entsize
            if off + 16 > len(data):
                break
            st_name, st_value, st_size, st_info, st_other, st_shndx = struct.unpack(
                ">IIIBBH", data[off:off + 16])
            end = strtab.find(b"\x00", st_name)
            if end < 0:
                end = len(strtab)
            name = strtab[st_name:end].decode("ascii", "replace") if st_name < len(strtab) else ""
            symbols.append(Symbol(name, st_value, st_size, st_info & 0xF, st_info >> 4))
    return symbols


def dump_symbols(path: str) -> str:
    img = Image.load(path)
    return img.symbol_text()
