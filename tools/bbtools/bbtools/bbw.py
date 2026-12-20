"""BBW (Basic Block Wizard/pattern) text parser, serializer and matcher.

Syntax (recovered from tb/bbtools/patts.bbw and bbw.dll strings):

    [bbname NAME]
    MIPSBE
    [encoding]
    [<precond>]b26.6:c011111;b21.5:r1;b16.5:r2;b0.16:v1;
    [code N]                 N bytes, N/4 hex words in byte-swapped (LE-int) form
    W
    ...
    [disasm]
    mnemonic<TAB>operands
    ...
    [registers K]
    r0,r1,...
    [values K] | [valuess K]
    {offset,type,value}
    ...

Notes:
* [code] words are stored as little-endian integer representations of the
  big-endian MIPS instruction words: 0x1000228c -> bytes 8c 22 00 10 ->
  BE instruction 0x8c220010 (lw r2,0x10(r1)).
* Symbolic register indices in [code] (and encoding rN references) index the
  [registers] table, which holds actual MIPS register numbers.
* [values] entries are {offset,type,value}; offset/type are decimal and the
  value/address is hexadecimal (matching bbw.dll's "{%d,%d,%x}").  Encoding
  vN references values[N].value.
* Precondition operators are '=', '<', '>', '!' and support simple +/- terms
  (e.g. [r1=r2+1;v1=v0+8]).  They constrain the [registers]/[values] tables.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from .mips import (MASK32, decode, instruction_registers, register_field_shifts,
                   remap_registers, swap32)


class BbwError(Exception):
    pass


@dataclass
class ValueEntry:
    offset: int
    type: int
    value: int

    def serialize(self) -> str:
        return f"{{{self.offset},{self.type},{self.value:x}}}"


@dataclass
class EncodingField:
    pos: int
    width: int
    kind: str  # 'c', 'r', 'v'
    const_bits: Optional[str] = None
    index: Optional[int] = None

    def serialize(self) -> str:
        if self.kind == "c":
            return f"b{self.pos}.{self.width}:c{self.const_bits}"
        return f"b{self.pos}.{self.width}:{self.kind}{self.index}"

    def resolve(self, registers: Sequence[int], values: Sequence[ValueEntry]) -> int:
        if self.kind == "c":
            return int(self.const_bits or "0", 2)
        if self.kind == "r":
            if self.index is None or not (0 <= self.index < len(registers)):
                raise BbwError(f"bad register index r{self.index}")
            return registers[self.index]
        if self.kind == "v":
            if self.index is None or not (0 <= self.index < len(values)):
                raise BbwError(f"bad value index v{self.index}")
            return values[self.index].value
        raise BbwError(f"bad substitution kind {self.kind!r}")


@dataclass
class Term:
    sign: int  # +1 or -1
    kind: str  # 'const', 'r', 'v'
    value: int


@dataclass
class Relation:
    raw: str
    lhs_kind: str
    lhs_index: int
    op: str
    rhs: List[Term]


_REL_RE = re.compile(r"^\s*([rv])(\d+)\s*(==|=|!=|!|<=|>=|<|>)\s*(.+?)\s*$")
_TERM_RE = re.compile(r"^([+-]?)\s*(?:([rv])(\d+)|(0x[0-9a-fA-F]+|\d+))$")


def parse_relation(text: str) -> Relation:
    m = _REL_RE.match(text)
    if not m:
        raise BbwError(f"Bad operator, must be one of '=' '<' '>' '!' ({text!r})")
    lhs_kind, lhs_idx, op, rhs_text = m.group(1), int(m.group(2)), m.group(3), m.group(4)
    terms: List[Term] = []
    # split on + or - that starts a term
    pieces = re.findall(r"[+-]?[^+-]+", rhs_text.replace(" ", ""))
    for p in pieces:
        tm = _TERM_RE.match(p)
        if not tm:
            raise BbwError(f"bad precondition expression {text!r}")
        sign = -1 if tm.group(1) == "-" else 1
        if tm.group(2):
            terms.append(Term(sign, tm.group(2), int(tm.group(3))))
        else:
            terms.append(Term(sign, "const", int(tm.group(4), 0)))
    if not terms:
        raise BbwError(f"empty precondition rhs {text!r}")
    return Relation(text.strip(), lhs_kind, lhs_idx, op, terms)


def eval_relation(rel: Relation, registers: Sequence[int],
                  values: Sequence[ValueEntry]) -> bool:
    def lookup(kind: str, idx: int) -> int:
        if kind == "r":
            if not (0 <= idx < len(registers)):
                raise BbwError(f"Bad register index r{idx}")
            return registers[idx]
        if not (0 <= idx < len(values)):
            raise BbwError(f"Bad value index v{idx}")
        return values[idx].value
    lhs = lookup(rel.lhs_kind, rel.lhs_index)
    rhs = 0
    for t in rel.rhs:
        v = t.value if t.kind == "const" else lookup(t.kind, t.value)
        rhs += t.sign * v
    if rel.op in ("=", "=="):
        return lhs == rhs
    if rel.op in ("!", "!="):
        return lhs != rhs
    if rel.op == "<":
        return lhs < rhs
    if rel.op == ">":
        return lhs > rhs
    if rel.op == "<=":
        return lhs <= rhs
    if rel.op == ">=":
        return lhs >= rhs
    raise BbwError(f"bad operator {rel.op}")


@dataclass
class Encoding:
    precond_raw: Optional[str] = None
    relations: List[Relation] = field(default_factory=list)
    fields: List[EncodingField] = field(default_factory=list)

    def serialize(self) -> str:
        out = ""
        if self.precond_raw:
            out += "[" + self.precond_raw + "]"
        if self.fields:
            out += ";".join(f.serialize() for f in self.fields) + ";"
        return out

    def validate(self, registers: Sequence[int],
                 values: Sequence[ValueEntry]) -> List[str]:
        errors: List[str] = []
        for rel in self.relations:
            try:
                if not eval_relation(rel, registers, values):
                    errors.append(f"precondition failed: {rel.raw}")
            except BbwError as e:
                errors.append(str(e))
        for f in self.fields:
            if f.kind == "c":
                if f.const_bits is None or len(f.const_bits) != f.width or \
                        any(c not in "01" for c in f.const_bits):
                    errors.append(f"bad constant field {f.serialize()}")
            else:
                try:
                    f.resolve(registers, values)
                except BbwError as e:
                    errors.append(str(e))
        return errors

    def encode(self, registers: Sequence[int],
               values: Sequence[ValueEntry]) -> int:
        word = 0
        for f in self.fields:
            val = f.resolve(registers, values)
            if val < 0:
                raise BbwError(f"negative field value for {f.serialize()}")
            word |= (val & ((1 << f.width) - 1)) << f.pos
        return word & MASK32


@dataclass
class MatchBinding:
    """Candidate bindings for a structural BBW pattern match."""
    pattern: "BbwPattern"
    words: List[int]              # candidate concrete BE instruction words
    registers: List[int]          # candidate actual MIPS regs, positional r0..
    values: List[ValueEntry]      # candidate values, same offsets/types as pattern

    def encode_extension(self) -> int:
        fields = self.pattern.encoding.fields
        for f in fields:
            if f.kind == "c":
                if (f.const_bits is None or len(f.const_bits) != f.width or
                        any(c not in "01" for c in f.const_bits)):
                    raise BbwError(f"bad constant field {f.serialize()}")
            else:
                # resolve() validates the rN/vN index and reads candidate table
                f.resolve(self.registers, self.values)
        return self.pattern.encoding.encode(self.registers, self.values)


def canonicalize_words(words_be: Sequence[int]) -> Tuple[List[int], List[int]]:
    """Canonicalize concrete BE words into first-use symbolic register form.

    Registers are collected in instruction field order rs(21), rt(16), rd(11)
    across words, always starting with register 0.  Returns (register_table,
    symbolic_words) where symbolic register fields are indices into the table.
    """
    regs: List[int] = [0]
    seen = {0}
    for w in words_be:
        w &= MASK32
        for shift in register_field_shifts(w):
            r = (w >> shift) & 0x1F
            if r not in seen:
                seen.add(r)
                regs.append(r)
    index_of = {r: i for i, r in enumerate(regs)}
    symbolic = [remap_registers(w & MASK32, lambda r: index_of[r])
                for w in words_be]
    return regs, symbolic


def _relation_symbols(rel: Relation) -> set:
    syms = {(rel.lhs_kind, rel.lhs_index)}
    for t in rel.rhs:
        if t.kind in ("r", "v"):
            syms.add((t.kind, t.value))
    return syms


@dataclass
class BbwPattern:
    name: str
    arch: str = "MIPSBE"
    encoding: Encoding = field(default_factory=Encoding)
    code_words: List[int] = field(default_factory=list)  # LE-int repr
    disasm: List[str] = field(default_factory=list)
    registers: List[int] = field(default_factory=list)
    values: List[ValueEntry] = field(default_factory=list)
    values_keyword: Optional[str] = None
    trailing_blanks: int = 0

    # ------------------------------------------------------------- semantics
    def symbolic_words(self) -> List[int]:
        """Pattern code words as BE symbolic instruction words (indices as rN)."""
        return [swap32(w) for w in self.code_words]

    def resolved_words(self) -> List[int]:
        """Return big-endian MIPS instruction words with symbolic regs mapped."""
        out = []
        for w in self.code_words:
            be = swap32(w)
            if not self.registers:
                out.append(be)
                continue
            def map_reg(sym: int) -> int:
                if not (0 <= sym < len(self.registers)):
                    raise BbwError(f"Bad register index r{sym}")
                return self.registers[sym]
            out.append(remap_registers(be, map_reg))
        return out

    def code_bytes(self) -> bytes:
        return b"".join(w.to_bytes(4, "big") for w in self.resolved_words())

    def validate(self) -> List[str]:
        errors = self.encoding.validate(self.registers, self.values)
        if len(self.disasm) and len(self.disasm) != len(self.code_words):
            errors.append("disasm line count differs from code word count")
        return errors

    def extension_word(self) -> int:
        errors = self.validate()
        if errors:
            raise BbwError("; ".join(errors))
        return self.encoding.encode(self.registers, self.values)

    def dynamic_symbols(self) -> set:
        """Symbols that vary at runtime under M2V's extension semantics.

        Encoded rN/vN fields are dynamic; equality preconditions propagate
        dynamic-ness to affine-linked symbols (e.g. v1=v0+8).
        """
        dyn = set()
        for f in self.encoding.fields:
            if f.kind in ("r", "v") and f.index is not None:
                dyn.add((f.kind, f.index))
        changed = True
        while changed:
            changed = False
            for rel in self.encoding.relations:
                if rel.op not in ("=", "=="):
                    continue
                syms = _relation_symbols(rel)
                if syms & dyn and not syms <= dyn:
                    dyn |= syms
                    changed = True
        return dyn

    def match_words(self, words_be: Sequence[int]) -> Optional[MatchBinding]:
        """Structural match of concrete BE words against this pattern."""
        words = [w & MASK32 for w in words_be]
        if len(words) != len(self.code_words):
            return None
        pat_sym = self.symbolic_words()
        cand_regs, cand_sym = canonicalize_words(words)
        # Value entries mask the 16-bit immediate at their byte offset.
        val_offsets = {v.offset for v in self.values}
        for idx, (pw, cw) in enumerate(zip(pat_sym, cand_sym)):
            off = idx * 4
            if off in val_offsets:
                if (pw & 0xFFFF0000) != (cw & 0xFFFF0000):
                    return None
            elif pw != cw:
                return None
        if len(cand_regs) != len(self.registers):
            return None
        cand_values: List[ValueEntry] = []
        for v in self.values:
            if v.offset % 4 or v.offset // 4 >= len(words):
                return None
            imm = words[v.offset // 4] & 0xFFFF
            cand_values.append(ValueEntry(v.offset, v.type, imm))
        # All preconditions are required to hold for the candidate bindings.
        for rel in self.encoding.relations:
            try:
                if not eval_relation(rel, cand_regs, cand_values):
                    return None
            except BbwError:
                return None
        # Non-dynamic symbols stay fixed to the pattern table constants.
        dyn = self.dynamic_symbols()
        for i, r in enumerate(self.registers):
            if ("r", i) not in dyn and cand_regs[i] != r:
                return None
        for i, v in enumerate(self.values):
            if ("v", i) not in dyn and cand_values[i].value != v.value:
                return None
        binding = MatchBinding(self, words, cand_regs, cand_values)
        try:
            binding.encode_extension()
        except BbwError:
            return None
        return binding

    def matches_words(self, words_be: Sequence[int]) -> bool:
        return self.match_words(words_be) is not None

    def matches_code(self, code: bytes) -> bool:
        if len(code) % 4:
            return False
        words = [int.from_bytes(code[i:i + 4], "big")
                 for i in range(0, len(code), 4)]
        return self.matches_words(words)

    def serialize(self) -> str:
        lines: List[str] = []
        lines.append(f"[bbname {self.name}]")
        lines.append(self.arch)
        lines.append("[encoding]")
        lines.append(self.encoding.serialize())
        lines.append(f"[code {len(self.code_words) * 4}]")
        for w in self.code_words:
            lines.append(f"{w & MASK32:x}")
        lines.append("[disasm]")
        lines.extend(self.disasm)
        lines.append(f"[registers {len(self.registers)}]")
        lines.append(",".join(str(r) for r in self.registers))
        if self.values_keyword or self.values:
            kw = self.values_keyword or "values"
            lines.append(f"[{kw} {len(self.values)}]")
            for v in self.values:
                lines.append(v.serialize())
        return "\n".join(lines)


@dataclass
class BbwFile:
    patterns: List[BbwPattern] = field(default_factory=list)
    newline: str = "\r\n"

    def to_text(self) -> str:
        out = ""
        for p in self.patterns:
            out += p.serialize().replace("\n", self.newline)
            out += self.newline
            if p.trailing_blanks:
                out += self.newline * p.trailing_blanks
        return out

    def to_bytes(self) -> bytes:
        return self.to_text().encode("utf-8")

    @classmethod
    def from_bytes(cls, data: bytes) -> "BbwFile":
        nl = "\r\n" if b"\r\n" in data else "\n"
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as e:
            raise BbwError(f"BBW file is not UTF-8/ASCII: {e}")
        return cls(parse_patterns(text, nl), nl)

    @classmethod
    def load(cls, path: str) -> "BbwFile":
        with open(path, "rb") as f:
            return cls.from_bytes(f.read())

    def save(self, path: str) -> None:
        with open(path, "wb") as f:
            f.write(self.to_bytes())


def parse_encoding_line(line: str) -> Encoding:
    line = line.strip()
    precond_raw: Optional[str] = None
    if line.startswith("["):
        end = line.find("]")
        if end < 0:
            raise BbwError("unterminated precondition")
        precond_raw = line[1:end].strip()
        line = line[end + 1:]
    fields: List[EncodingField] = []
    for part in line.split(";"):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^b(\d+)\.(\d+):([crv])(.*)$", part)
        if not m:
            if "." not in part:
                raise BbwError("Incorrect bitfield specification, missing '.'?")
            raise BbwError(f"bad encoding field {part!r}")
        pos, width = int(m.group(1)), int(m.group(2))
        kind, rest = m.group(3), m.group(4).strip()
        if width <= 0 or pos < 0 or pos + width > 32:
            raise BbwError(f"Bad bitfield size in {part!r}")
        if kind == "c":
            if not rest or any(c not in "01" for c in rest):
                raise BbwError(f"bad constant bit field {part!r}")
            fields.append(EncodingField(pos, width, "c", const_bits=rest))
        elif kind in ("r", "v"):
            if not rest.isdigit():
                raise BbwError(f"bad {'register' if kind == 'r' else 'value'} index {part!r}")
            fields.append(EncodingField(pos, width, kind, index=int(rest)))
    relations: List[Relation] = []
    if precond_raw:
        for expr in precond_raw.split(";"):
            if expr.strip():
                relations.append(parse_relation(expr))
    return Encoding(precond_raw, relations, fields)


def parse_patterns(text: str, newline: str = "\r\n") -> List[BbwPattern]:
    raw_lines = text.split("\n")
    lines = [ln[:-1] if ln.endswith("\r") else ln for ln in raw_lines]
    # remove a single final empty line artifact from split
    patterns: List[BbwPattern] = []
    i = 0
    n = len(lines)

    def skip_blanks(pos: int) -> Tuple[int, int]:
        count = 0
        while pos < n and lines[pos].strip() == "":
            count += 1
            pos += 1
        return pos, count

    i, _ = skip_blanks(i)
    while i < n:
        line = lines[i].strip()
        if not line.startswith("[bbname"):
            raise BbwError(f"First section must be the 'bbname' one. Got {line!r}")
        if not line.endswith("]"):
            raise BbwError("malformed [bbname] header")
        name = line[len("[bbname"):-1].strip()
        pat = BbwPattern(name=name)
        i += 1
        if i >= n:
            raise BbwError("missing architecture line")
        pat.arch = lines[i].strip()
        if not pat.arch:
            raise BbwError("Bad architecture name, newline missing?")
        i += 1
        seen_sections = set()
        while i < n:
            line = lines[i].strip()
            if line == "":
                break
            if line.startswith("[bbname"):
                break
            if not line.startswith("["):
                raise BbwError(f"Section expected, missing '[' at {line!r}")
            end = line.find("]")
            if end < 0:
                raise BbwError(f"malformed section header {line!r}")
            header = line[1:end].strip()
            parts = header.split()
            sec = parts[0] if parts else ""
            arg = parts[1] if len(parts) > 1 else None
            i += 1
            if sec == "encoding":
                if i >= n:
                    raise BbwError("missing encoding line")
                pat.encoding = parse_encoding_line(lines[i])
                i += 1
                seen_sections.add("encoding")
            elif sec == "code":
                count_bytes = int(arg, 0) if arg is not None else 0
                if count_bytes % 4:
                    raise BbwError("Bad code constant, size is not a multiple of 4")
                nwords = count_bytes // 4
                words: List[int] = []
                for _ in range(nwords):
                    if i >= n:
                        raise BbwError("Bad code constant, newline missing?")
                    tok = lines[i].strip()
                    i += 1
                    try:
                        words.append(int(tok, 16) & MASK32)
                    except ValueError:
                        raise BbwError(f"Bad code constant {tok!r}")
                pat.code_words = words
                seen_sections.add("code")
            elif sec == "disasm":
                count = len(pat.code_words) if pat.code_words else None
                dis: List[str] = []
                if count is not None:
                    for _ in range(count):
                        if i < n:
                            dis.append(lines[i])
                            i += 1
                else:
                    while i < n and not lines[i].strip().startswith("["):
                        dis.append(lines[i])
                        i += 1
                pat.disasm = dis
                seen_sections.add("disasm")
            elif sec == "registers":
                count = int(arg, 0) if arg is not None else 0
                regs: List[int] = []
                while len(regs) < count and i < n:
                    tok_line = lines[i].strip()
                    i += 1
                    if not tok_line:
                        continue
                    for t in tok_line.replace(" ", ",").split(","):
                        t = t.strip()
                        if not t:
                            continue
                        try:
                            regs.append(int(t, 0))
                        except ValueError:
                            raise BbwError(f"Bad register number, missing ',' or ' '? {t!r}")
                pat.registers = regs[:count]
                seen_sections.add("registers")
            elif sec in ("values", "valuess"):
                count = int(arg, 0) if arg is not None else 0
                vals: List[ValueEntry] = []
                for _ in range(count):
                    if i >= n:
                        raise BbwError("Bad value, '{' expected.")
                    tok_line = lines[i].strip()
                    i += 1
                    if not tok_line.startswith("{") or not tok_line.endswith("}"):
                        raise BbwError("Bad value, '{' expected.")
                    body = tok_line[1:-1].split(",")
                    if len(body) != 3:
                        raise BbwError("Bad value.offset, missing ','?")
                    try:
                        def _dec(tok: str) -> int:
                            return int(tok, 0) if tok.lower().startswith(
                                ("0x", "-0x", "+0x")) else int(tok, 10)
                        vals.append(ValueEntry(_dec(body[0].strip()),
                                               _dec(body[1].strip()),
                                               int(body[2].strip(), 16)))
                    except ValueError:
                        raise BbwError(f"Bad value triple {tok_line!r}")
                pat.values = vals
                pat.values_keyword = sec
                seen_sections.add("values")
            else:
                raise BbwError(
                    "Bad section name, one of 'bbname' 'encoding' 'code' "
                    "'disasm' 'registers' 'values' required.")
        # count trailing blank lines before next bbname / EOF
        start_blank = i
        i, blanks = skip_blanks(i)
        # A trailing single empty line from split is not a blank line unless
        # another bbname follows.
        if i >= n:
            # split() leaves one empty string after a final newline
            if blanks and raw_lines and raw_lines[-1] == "":
                blanks = max(0, blanks - 1)
        pat.trailing_blanks = blanks
        patterns.append(pat)
    return patterns


def parse_block_from_bytes(name: str, code: bytes, addr: int = 0,
                           encoding: Optional[Encoding] = None) -> BbwPattern:
    """Build a BBW pattern skeleton from raw big-endian block code bytes."""
    if len(code) % 4:
        raise BbwError("block code size is not a multiple of 4")
    raw_words = [int.from_bytes(code[i:i + 4], "big")
                 for i in range(0, len(code), 4)]
    # Original bbmatch -c register table ordering: first-use scan in
    # instruction field order rs(21), rt(16), rd(11), starting with r0.
    used: List[int] = [0]
    seen_regs = {0}
    for w in raw_words:
        for shift in register_field_shifts(w):
            r = (w >> shift) & 0x1F
            if r not in seen_regs:
                seen_regs.add(r)
                used.append(r)
    index_of = {r: i for i, r in enumerate(used)}
    sym_words_be = [remap_registers(w, lambda r: index_of[r])
                    for w in raw_words]
    sym_words = [swap32(w) for w in sym_words_be]
    if encoding is None:
        encoding = Encoding(fields=[EncodingField(26, 6, "c", const_bits="000000")])
    disasm = [decode(w, addr + 4 * i).text()
              for i, w in enumerate(sym_words_be)]
    return BbwPattern(
        name=name,
        arch="MIPSBE",
        encoding=encoding,
        code_words=sym_words,
        disasm=disasm,
        registers=used,
        values=[],
        values_keyword=None,
        trailing_blanks=1,
    )


def parse_bbw_file(path: str) -> BbwFile:
    return BbwFile.load(path)


def records_for_disasm(disasm_lines: Sequence[str]) -> List[int]:
    """Return instruction words from BBW code lines (kept for API parity)."""
    return []
