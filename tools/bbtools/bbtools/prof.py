"""Dynamic replication count profiling helpers for bbsprof.

Supported profile input (text, one record per line, '#' comments):
    <address-or-offset-hex> <count>
    block:<index> <count>
    hash:<h0>.<h1>.<h2>.<h3> <count>
    <address-or-offset-hex>            (implicit count 1; trace form)

Counts are added to the matching block's DRep field.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from .bbs import BbsFile, BbsBlock


def parse_profile(text: str) -> List[Tuple[str, str, int]]:
    records: List[Tuple[str, str, int]] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        toks = line.replace(",", " ").split()
        if not toks:
            continue
        key = toks[0]
        count = 1
        if len(toks) > 1:
            try:
                count = int(toks[1], 0)
            except ValueError:
                count = int(toks[1], 16)
        if key.startswith("hash:"):
            records.append(("hash", key[5:], count))
        elif key.startswith("block:"):
            records.append(("index", key[6:], count))
        elif key.startswith("@"):
            records.append(("addr", key[1:], count))
        else:
            records.append(("addr", key, count))
    return records


def _parse_num(tok: str) -> Optional[int]:
    try:
        if tok.lower().startswith("0x"):
            return int(tok, 16)
        return int(tok, 16)
    except ValueError:
        return None


def _parse_hash(tok: str) -> Optional[Tuple[int, int, int, int]]:
    parts = tok.replace(":", ".").split(".")
    if len(parts) != 4:
        return None
    try:
        return tuple(int(p, 16) for p in parts)
    except ValueError:
        return None


def apply_profile(bbs: BbsFile, text: str) -> int:
    """Apply profile counts to bbs (in place); return number of matched records."""
    by_hash: Dict[Tuple[int, int, int, int], List[BbsBlock]] = {}
    for b in bbs.blocks:
        by_hash.setdefault(tuple(b.hash), []).append(b)
    matched = 0
    for kind, key, count in parse_profile(text):
        targets: List[BbsBlock] = []
        if kind == "hash":
            h = _parse_hash(key)
            if h is not None:
                targets = by_hash.get(h, [])
        elif kind == "index":
            try:
                idx = int(key, 0)
            except ValueError:
                idx = -1
            if 0 <= idx < len(bbs.blocks):
                targets = [bbs.blocks[idx]]
        else:
            val = _parse_num(key)
            if val is None:
                continue
            for b in bbs.blocks:
                if b.address == val or b.offset == val or \
                        (b.laddr == 0 and b.offset == val):
                    targets.append(b)
            if not targets:
                # fall back to offset match even when laddr != 0
                targets = [b for b in bbs.blocks if b.offset == val]
        if targets:
            for b in targets:
                b.drep += count
            matched += 1
    return matched
