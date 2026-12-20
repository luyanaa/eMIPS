"""Small local BBW reader.

This is a deliberately self-contained adapter for the m2v lane.  It accepts
the text BBW dialect produced by the original ``bbmatch -c`` tool, including
the ``[valuess]`` typo present in ``tb/bbtools/patts.bbw``.

The parser is intentionally strict about malformed sections while remaining
permissive about whitespace / CRLF and the two spellings of values.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional, Tuple


class BbwError(ValueError):
    """Raised when a BBW file cannot be parsed."""


@dataclass
class EncodingField:
    """A bit field of the extension instruction encoding.

    ``pos`` is the LSB position (the ``b26.6`` syntax denotes bits 26..31),
    ``width`` is the field width and ``kind`` is one of ``c``, ``r``, ``v``.
    For constants ``value`` is an int; for registers/values it is the index.
    """

    pos: int
    width: int
    kind: str
    value: object
    text: str = ""


@dataclass
class Precondition:
    lhs: str
    op: str
    rhs: str


@dataclass
class ValueEntry:
    offset: int
    type: int
    address: int


@dataclass
class Pattern:
    name: str
    arch: str
    encoding_text: str = ""
    fields: List[EncodingField] = field(default_factory=list)
    preconditions: List[Precondition] = field(default_factory=list)
    code_words: List[int] = field(default_factory=list)  # raw BBW 32-bit words
    code_size: int = 0
    disasm: List[str] = field(default_factory=list)
    registers: List[int] = field(default_factory=list)
    values: List[ValueEntry] = field(default_factory=list)
    line: int = 0

    def mips_words(self) -> List[int]:
        """Return instruction words in native MIPS numeric order.

        ``[code]`` stores the hexadecimal representation of the little-endian
        integer formed from the instruction bytes; MIPSBE words therefore need
        a 32-bit byte swap.
        """
        if self.arch.upper() == "MIPSBE":
            return [byteswap32(w) for w in self.code_words]
        if self.arch.upper() == "MIPSLE":
            return list(self.code_words)
        raise BbwError(
            f"pattern {self.name!r}: unsupported architecture {self.arch!r} "
            "(m2v-ng supports MIPSBE/MIPSLE)"
        )


@dataclass
class BbwFile:
    patterns: List[Pattern] = field(default_factory=list)
    path: Optional[str] = None
    raw_text: str = ""


def byteswap32(value: int) -> int:
    value &= 0xFFFFFFFF
    return (
        ((value & 0x000000FF) << 24)
        | ((value & 0x0000FF00) << 8)
        | ((value & 0x00FF0000) >> 8)
        | ((value & 0xFF000000) >> 24)
    )


_SECTION_RE = re.compile(r"^\[([^\]]*)\]\s*$")
_BBNAME_RE = re.compile(r"^\[bbname\s+(.*?)\]\s*$")
_FIELD_RE = re.compile(r"^b(\d+)\.(\d+):([crv])(.*)$")


def _parse_hex_token(tok: str, context: str) -> int:
    t = tok.strip()
    if t.lower().startswith("0x"):
        t = t[2:]
    if not t or not re.fullmatch(r"[0-9a-fA-F]+", t):
        raise BbwError(f"{context}: bad code word {tok!r}")
    return int(t, 16) & 0xFFFFFFFF


def _split_sections(lines: List[str], path: str) -> List[Tuple[int, str, List[str]]]:
    sections: List[Tuple[int, str, List[str]]] = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        if not (line.startswith("[") and line.endswith("]") and line.count("[") == 1):
            raise BbwError(
                f"{path}:{i + 1}: expected section header beginning with '[', got {line!r}"
            )
        header = line[1:-1].strip()
        start = i + 1
        body: List[str] = []
        i += 1
        while i < len(lines):
            s = lines[i].strip()
            if s.startswith("[") and s.endswith("]") and s.count("[") == 1:
                break
            body.append(lines[i].rstrip("\r\n"))
            i += 1
        sections.append((start, header, body))
    return sections


def _parse_encoding(pattern: Pattern, body: List[str], path: str, line: int) -> None:
    text = " ".join(s.strip() for s in body if s.strip())
    if not text:
        raise BbwError(f"{path}:{line}: [encoding] section is empty")
    pattern.encoding_text = text
    rest = text
    # Leading bracketed chunks are preconditions, e.g. [v1=v0+8;r1=r2+1]...
    while rest.startswith("["):
        depth = 0
        end = -1
        for idx, ch in enumerate(rest):
            if ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    end = idx
                    break
        if end < 0:
            raise BbwError(f"{path}:{line}: unterminated precondition in encoding")
        pre = rest[1:end].strip()
        rest = rest[end + 1 :].strip()
        if pre:
            for stmt in pre.split(";"):
                stmt = stmt.strip()
                if not stmt:
                    continue
                for op in ("=", "<", ">", "!"):
                    if op in stmt:
                        lhs, rhs = stmt.split(op, 1)
                        pattern.preconditions.append(
                            Precondition(lhs.strip(), op, rhs.strip())
                        )
                        break
                else:
                    raise BbwError(
                        f"{path}:{line}: bad precondition {stmt!r}: "
                        "operator must be one of '=', '<', '>', '!'"
                    )
    # Fields are semicolon terminated; tolerate a missing final semicolon.
    fields_text = rest
    for raw in fields_text.split(";"):
        raw = raw.strip()
        if not raw:
            continue
        m = _FIELD_RE.match(raw)
        if not m:
            raise BbwError(
                f"{path}:{line}: bad encoding field {raw!r} "
                "(expected b<pos>.<width>:<c|r|v><value>)"
            )
        pos = int(m.group(1))
        width = int(m.group(2))
        kind = m.group(3)
        suffix = m.group(4).strip()
        if width <= 0 or pos < 0 or pos + width > 32:
            raise BbwError(f"{path}:{line}: bitfield {raw!r} is outside a 32-bit word")
        if kind == "c":
            bits = suffix
            if not bits or not re.fullmatch(r"[01]+", bits):
                raise BbwError(f"{path}:{line}: bad constant bit string in {raw!r}")
            if len(bits) > width:
                raise BbwError(f"{path}:{line}: constant {bits!r} wider than field width")
            value = int(bits, 2)
        elif kind in ("r", "v"):
            if not suffix.isdigit():
                raise BbwError(f"{path}:{line}: bad {kind!r} field index in {raw!r}")
            value = int(suffix)
        else:  # pragma: no cover - guarded by regex
            raise BbwError(f"{path}:{line}: unsupported field kind {kind!r}")
        pattern.fields.append(EncodingField(pos, width, kind, value, raw))
    if not any(f.kind == "c" for f in pattern.fields):
        raise BbwError(f"{path}:{line}: encoding has no constant bit fields")


def _parse_int(s: str, base: int = 0) -> int:
    s = s.strip()
    if base == 0:
        return int(s, 0) if s.lower().startswith(("0x", "-0x", "+0x")) else int(s, 10)
    return int(s, base)


def _parse_values(entry: str, context: str) -> ValueEntry:
    s = entry.strip()
    if not (s.startswith("{") and s.endswith("}")):
        raise BbwError(f"{context}: bad value {entry!r}, '{{' expected")
    parts = [p.strip() for p in s[1:-1].split(",")]
    if len(parts) != 3:
        raise BbwError(f"{context}: bad value {entry!r}, expected {{offset,type,address}}")
    try:
        offset = _parse_int(parts[0], 0)
        vtype = _parse_int(parts[1], 0)
        # BBW prints the value address with %x (no 0x prefix).
        addr = int(parts[2][2:] if parts[2].lower().startswith("0x") else parts[2], 16)
    except ValueError as exc:
        raise BbwError(f"{context}: bad value {entry!r}: {exc}") from exc
    return ValueEntry(offset, vtype, addr)


def parse_bbw_text(text: str, path: str = "<string>") -> BbwFile:
    # Normalise CRLF and strip a UTF-8 BOM if present.
    if text.startswith("\ufeff"):
        text = text[1:]
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    result = BbwFile(path=path, raw_text=text)

    # Split into blocks starting at [bbname ...].  Anything before the first
    # bbname is ignored only if blank; otherwise report an error.
    starts: List[Tuple[int, str]] = []
    for idx, line in enumerate(lines):
        s = line.strip()
        if not s:
            continue
        m = _BBNAME_RE.match(s)
        if m:
            starts.append((idx, m.group(1).strip()))
            continue
        if not starts:
            raise BbwError(
                f"{path}:{idx + 1}: first section must be the 'bbname' one, got {s!r}"
            )
        if s.startswith("[bbname"):
            raise BbwError(f"{path}:{idx + 1}: malformed bbname section {s!r}")
    if not starts:
        raise BbwError(f"{path}: no [bbname ...] pattern found")

    for si, (start_idx, name) in enumerate(starts):
        end_idx = starts[si + 1][0] if si + 1 < len(starts) else len(lines)
        block_lines = lines[start_idx + 1 : end_idx]
        pat = Pattern(name=name, arch="", line=start_idx + 1)
        # Architecture is the first non-empty line after [bbname].
        arch_idx = 0
        while arch_idx < len(block_lines) and not block_lines[arch_idx].strip():
            arch_idx += 1
        if arch_idx >= len(block_lines):
            raise BbwError(f"{path}:{start_idx + 1}: pattern {name!r} has no architecture line")
        pat.arch = block_lines[arch_idx].strip()
        if pat.arch.upper() not in ("MIPSBE", "MIPSLE"):
            raise BbwError(
                f"{path}:{start_idx + 1}: pattern {name!r}: unsupported architecture {pat.arch!r}"
            )
        body_lines = block_lines[arch_idx + 1 :]
        seen_sections = set()
        for sec_line, header, body in _split_sections(
            [""] * 0 + body_lines, path
        ):
            # line numbers in errors are relative to the pattern; recompute below
            h = header
            hname = h.split()[0] if h.split() else ""
            arg = h[len(hname) :].strip()
            loc = f"{path}:{start_idx + 1}"
            if hname == "encoding":
                _parse_encoding(pat, body, path, start_idx + 1)
            elif hname == "code":
                try:
                    size = int(arg, 10)
                except ValueError as exc:
                    raise BbwError(f"{loc}: [code] expects byte count, got {arg!r}") from exc
                if size < 0 or size % 4:
                    raise BbwError(f"{loc}: [code {size}] size must be a non-negative multiple of 4")
                words = []
                for raw in body:
                    for tok in raw.split():
                        words.append(_parse_hex_token(tok, loc))
                if len(words) != size // 4:
                    raise BbwError(
                        f"{loc}: [code {size}] declares {size // 4} words but contains {len(words)}"
                    )
                pat.code_words = words
                pat.code_size = size
            elif hname == "disasm":
                pat.disasm = [ln.strip() for ln in body if ln.strip()]
            elif hname == "registers":
                try:
                    count = int(arg, 10)
                except ValueError as exc:
                    raise BbwError(f"{loc}: [registers] expects count, got {arg!r}") from exc
                regs: List[int] = []
                for raw in body:
                    for tok in re.split(r"[,\s]+", raw.strip()):
                        if not tok:
                            continue
                        try:
                            r = int(tok, 10)
                        except ValueError as exc:
                            raise BbwError(f"{loc}: bad register number {tok!r}") from exc
                        if not 0 <= r <= 31:
                            raise BbwError(f"{loc}: register number {r} out of range 0..31")
                        regs.append(r)
                if len(regs) != count:
                    raise BbwError(
                        f"{loc}: [registers {count}] declares {count} registers but found {len(regs)}"
                    )
                pat.registers = regs
            elif hname in ("values", "valuess"):
                try:
                    count = int(arg, 10)
                except ValueError as exc:
                    raise BbwError(f"{loc}: [values] expects count, got {arg!r}") from exc
                vals = []
                for raw in body:
                    if not raw.strip():
                        continue
                    vals.append(_parse_values(raw, loc))
                if len(vals) != count:
                    raise BbwError(
                        f"{loc}: [{hname} {count}] declares {count} values but found {len(vals)}"
                    )
                pat.values = vals
            else:
                raise BbwError(
                    f"{loc}: bad section name {hname!r}, one of 'bbname' 'encoding' "
                    "'code' 'disasm' 'registers' 'values' required"
                )
            seen_sections.add(hname)
        missing = [
            s for s in ("encoding", "code", "registers") if s not in seen_sections
        ]
        if missing:
            raise BbwError(
                f"{path}:{start_idx + 1}: pattern {name!r} is missing required section(s): "
                + ", ".join(missing)
            )
        if not pat.registers:
            # A pattern without registers is technically expressible, but the
            # canonical register indices used by instructions need a table.
            pat.registers = []
        result.patterns.append(pat)
    return result


def parse_bbw(path: str) -> BbwFile:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError as exc:
        raise BbwError(f"could not read {path}: {exc}") from exc
    return parse_bbw_text(text, path)


def format_bbw(bbw: BbwFile) -> str:
    """Serialize back to BBW text (useful for round-trip tests/debugging)."""
    out: List[str] = []
    for p in bbw.patterns:
        out.append(f"[bbname {p.name}]")
        out.append(p.arch)
        out.append("[encoding]")
        pre = ""
        if p.preconditions:
            pre = "[" + ";".join(f"{c.lhs}{c.op}{c.rhs}" for c in p.preconditions) + "]"
        fields = ";".join(f.text for f in p.fields)
        out.append(pre + fields + ";")
        out.append(f"[code {p.code_size}]")
        for w in p.code_words:
            out.append(f"{w:x}")
        out.append("[disasm]")
        out.extend(p.disasm)
        out.append(f"[registers {len(p.registers)}]")
        out.append(",".join(str(r) for r in p.registers))
        out.append(f"[values {len(p.values)}]")
        for v in p.values:
            out.append(f"{{{v.offset},{v.type},{v.address:x}}}")
        out.append("")
    return "\n".join(out)


def encode_extension_word(
    pattern: Pattern,
    reg_overrides: Optional[Dict[int, int]] = None,
    value_overrides: Optional[Dict[int, int]] = None,
) -> int:
    """Encode a BBW extension instruction word from field values.

    ``reg_overrides`` maps a canonical register slot index (the ``N`` in
    ``rN``) to the physical MIPS register number to place in the field.
    ``value_overrides`` similarly maps ``vN`` indices to immediate values.
    Field values default to the concrete values from the pattern.
    """
    reg_overrides = reg_overrides or {}
    value_overrides = value_overrides or {}
    word = 0
    for fld in pattern.fields:
        if fld.kind == "c":
            val = int(fld.value)
        elif fld.kind == "r":
            idx = int(fld.value)
            if idx in reg_overrides:
                val = reg_overrides[idx]
            elif idx < len(pattern.registers):
                val = pattern.registers[idx]
            else:
                raise BbwError(f"pattern {pattern.name!r}: no register value for r{idx}")
        else:
            idx = int(fld.value)
            if idx in value_overrides:
                val = value_overrides[idx]
            elif idx < len(pattern.values):
                val = pattern.values[idx].address
            else:
                val = 0
        mask = (1 << fld.width) - 1
        word |= (int(val) & mask) << fld.pos
    return word & 0xFFFFFFFF
