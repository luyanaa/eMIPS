"""Pattern matching and image/block rewriting (bbfind -m, bbrewrite)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

from .bbs import BbsFile
from .bbw import BbwError, BbwFile, BbwPattern, MatchBinding
from .cfg import Block, discover_blocks
from .image import Image, ImageError
from .mips import MASK32, swap32

NOP_WORD = 0x00000000


@dataclass
class MatchResult:
    addr: int
    size: int
    pattern: str
    extension_word: int


def code_to_words(code: bytes) -> List[int]:
    return [int.from_bytes(code[i:i + 4], "big")
            for i in range(0, len(code) - len(code) % 4, 4)]


def find_pattern_binding(patterns: Sequence[BbwPattern], code: bytes
                         ) -> Optional[MatchBinding]:
    words = code_to_words(code)
    for pat in patterns:
        binding = pat.match_words(words)
        if binding is not None:
            return binding
    return None


def find_pattern_match(patterns: Sequence[BbwPattern], code: bytes
                       ) -> Optional[BbwPattern]:
    binding = find_pattern_binding(patterns, code)
    return binding.pattern if binding is not None else None


def rewritten_block(pattern: BbwPattern,
                    binding: Optional[MatchBinding] = None) -> bytes:
    """Encode a matched block so its length is preserved.

    Contract: the first instruction word is replaced by the extension
    instruction built from the BBW [encoding] section.  When a structural
    match binding is supplied, the extension fields are populated from the
    candidate block's registers/values (dynamic rewrite); otherwise the
    pattern's own resolved tables are used.  Remaining slots are NOPs.
    """
    n = len(pattern.code_words)
    if n == 0:
        return b""
    if binding is not None and binding.pattern is not pattern:
        raise BbwError("match binding does not belong to pattern")
    ext = (binding.encode_extension() if binding is not None
           else pattern.extension_word())
    out = bytearray(ext.to_bytes(4, "big"))
    out.extend(NOP_WORD.to_bytes(4, "big") * (n - 1))
    return bytes(out)


def match_block_code(patterns: Sequence[BbwPattern], code: bytes
                     ) -> Optional[Tuple[BbwPattern, bytes]]:
    binding = find_pattern_binding(patterns, code)
    if binding is None:
        return None
    pat = binding.pattern
    try:
        new = rewritten_block(pat, binding)
    except BbwError:
        return None
    return pat, new


def rewrite_image(image: Image, patterns: Sequence[BbwPattern]
                  ) -> List[MatchResult]:
    """Find matching basic blocks in image executable code and patch them."""
    results: List[MatchResult] = []
    cfg = discover_blocks(image)
    for blk in cfg.blocks:
        code = blk.data
        m = match_block_code(patterns, code)
        if m is None:
            continue
        pat, new = m
        image.write(blk.addr, new)
        results.append(MatchResult(blk.addr, blk.size, pat.name,
                                   int.from_bytes(new[:4], "big")))
    return results


def rewrite_bbs_image(image: Image, bbs: BbsFile,
                      patterns: Sequence[BbwPattern]
                      ) -> List[MatchResult]:
    """Patch image blocks listed in a BBS file (bbrewrite)."""
    results: List[MatchResult] = []
    for blk in bbs.blocks:
        addr = blk.address
        code = blk.code
        if not code:
            data = image.try_read(addr, blk.size)
            if data is None and not image.is_elf:
                alt = image.base + blk.offset
                data = image.try_read(alt, blk.size)
                if data is not None:
                    addr = alt
            if data is None:
                continue
            code = data
        if len(code) % 4:
            continue
        m = match_block_code(patterns, code)
        if m is None:
            continue
        pat, new = m
        patch_addr = addr
        if image.segment_for(patch_addr) is None:
            if not image.is_elf and image.segment_for(image.base + blk.offset) is not None:
                patch_addr = image.base + blk.offset
            else:
                continue
        image.write(patch_addr, new)
        results.append(MatchResult(patch_addr, blk.size, pat.name,
                                   int.from_bytes(new[:4], "big")))
    return results


def match_bbs(patterns: Sequence[BbwPattern], bbs: BbsFile
              ) -> List[Tuple[int, str, int]]:
    """Return (bbs block index, pattern name, offset) for matching blocks."""
    out = []
    for i, blk in enumerate(bbs.blocks):
        if not blk.code:
            continue
        pat = find_pattern_match(patterns, blk.code)
        if pat is not None:
            out.append((i, pat.name, blk.offset))
    return out
