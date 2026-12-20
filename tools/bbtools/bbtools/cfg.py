"""Basic block / CFG discovery with MIPS delay-slot handling."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .image import Image
from .mips import MASK32, decode, u32


@dataclass
class Block:
    addr: int
    words: List[int]

    @property
    def size(self) -> int:
        return 4 * len(self.words)

    @property
    def data(self) -> bytes:
        return b"".join((w & MASK32).to_bytes(4, "big") for w in self.words)

    @property
    def end(self) -> int:
        return (self.addr + self.size) & MASK32

    def successors(self) -> List[int]:
        if not self.words:
            return []
        last_idx = len(self.words) - 1
        # branch/jump is the instruction before the delay slot
        cand = last_idx - 1 if last_idx > 0 else last_idx
        insn = decode(self.words[cand], self.addr + 4 * cand)
        if not insn.uses_delay_slot:
            insn = decode(self.words[last_idx], self.addr + 4 * last_idx)
        out: List[int] = []
        if insn.kind == "branch":
            if insn.branch_target is not None:
                out.append(insn.branch_target)
            out.append(self.end)
        elif insn.kind == "jump":
            if insn.branch_target is not None:
                out.append(insn.branch_target)
        elif insn.kind == "jr":
            pass
        else:
            out.append(self.end)
        return out


@dataclass
class CFG:
    blocks: List[Block]
    leaders: Set[int]
    entry: int
    base: int


def _exec_words(image: Image) -> Tuple[Dict[int, int], List[Tuple[int, int]]]:
    """Read all executable words keyed by address, plus executable ranges."""
    words: Dict[int, int] = {}
    ranges: List[Tuple[int, int]] = []
    for start, size, _off in image.code_ranges():
        size -= size % 4
        if size <= 0:
            continue
        ranges.append((start, start + size))
        data = image.read(start, size)
        for off in range(0, size, 4):
            words[(start + off) & MASK32] = u32(data, off)
    return words, ranges


def discover_blocks(image: Image, eager: bool = True) -> CFG:
    """Split executable code into basic blocks, honoring MIPS delay slots.

    A block that ends in a branch/jump includes its delay slot instruction.
    Branch targets and fall-through addresses (after the delay slot) start new
    blocks.  When a block ends in a branch whose delay slot lies outside the
    executable range (as happens for tb/t1, where the delay slot word is in
    .data), the block simply ends at the branch.
    """
    words, ranges = _exec_words(image)
    if not words:
        return CFG([], set(), image.entry, image.base)
    sorted_addrs = sorted(words)

    def in_code(addr: int) -> bool:
        addr &= MASK32
        for lo, hi in ranges:
            if lo <= addr < hi:
                return True
        return False

    entry = image.entry if in_code(image.entry) else sorted_addrs[0]

    leaders: Set[int] = {entry}
    # Function symbols and first word of each range are leaders too.
    for sym in image.function_symbols():
        if in_code(sym.value):
            leaders.add(sym.value & MASK32)
    for lo, hi in ranges:
        if lo in words:
            leaders.add(lo)

    # Scan linearly for branch/jump targets and fallthroughs.
    for addr in sorted_addrs:
        insn = decode(words[addr], addr)
        if insn.uses_delay_slot:
            if insn.branch_target is not None and in_code(insn.branch_target):
                leaders.add(insn.branch_target & MASK32)
            nxt = addr + 8
            if insn.kind == "branch" and in_code(nxt):
                leaders.add(nxt & MASK32)
        # An instruction right after a branch delay slot is also a leader
        prev = (addr - 8) & MASK32
        if prev in words:
            pinsn = decode(words[prev], prev)
            if pinsn.uses_delay_slot and in_code(addr):
                leaders.add(addr)
        prev1 = (addr - 4) & MASK32
        if prev1 in words and not in_code(prev1):
            leaders.add(addr)

    # Build blocks from leaders.  Stop before a known leader and after a
    # branch/jump plus its delay slot.
    sorted_leaders = sorted(a for a in leaders if a in words)
    blocks: List[Block] = []
    seen: Set[int] = set()

    def build(start: int) -> Optional[Block]:
        if start in seen or start not in words:
            return None
        cur = start
        ws: List[int] = []
        while cur in words:
            w = words[cur]
            insn = decode(w, cur)
            ws.append(w)
            seen.add(cur)
            next_addr = (cur + 4) & MASK32
            if insn.uses_delay_slot:
                # delay slot belongs to this block when present in code
                if next_addr in words:
                    ws.append(words[next_addr])
                    seen.add(next_addr)
                    cur = (next_addr + 4) & MASK32
                else:
                    cur = next_addr
                break
            if next_addr in leaders or next_addr not in words:
                cur = next_addr
                break
            cur = next_addr
        if not ws:
            return None
        return Block(start, ws)

    # Build from sorted leaders first, then sweep any reachable leftovers.
    for start in sorted_leaders:
        if start in seen:
            continue
        # If this leader is inside an already-built block, skip.
        b = build(start)
        if b is not None:
            blocks.append(b)
    for addr in sorted_addrs:
        if addr not in seen:
            b = build(addr)
            if b is not None:
                blocks.append(b)
    blocks.sort(key=lambda b: b.addr)
    return CFG(blocks, leaders, entry, image.base)


def discover_raw(data: bytes, base: int = 0x80000000) -> CFG:
    """Convenience: split a raw instruction stream."""
    from .image import Segment
    img = Image(data, base, [Segment(base, len(data), bytearray(data), 0, 7, True)],
                base, "MIPSBE")
    return discover_blocks(img)
