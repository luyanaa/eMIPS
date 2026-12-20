"""BBW pattern -> compiled symbol table + micro-op FSM description.

The compiler lowers each BBW basic block into a self-contained micro-op
program suitable for conservative multi-cycle execution on the eMIPS
extension interface.  It is a real MIPS-I subset compiler: immediate and
register ALU operations, shifts, loads/stores, static/indirect branches, jump
delay slots, and self-loops inside a basic block are supported.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .bbw import BbwFile, Pattern, parse_bbw
from .mips import DecodedInsn, decode
from .sched import MicroOp, ResourceUse, Schedule, get_scheduler


# Number of wait increments after GR before sampling RDREG*DATA.  The
# register-file read path in TISA has several pipeline stages; 6 increments
# matches the conservative MMLite read wait (5 registered-GR increments plus
# the latch cycle) and avoids sampling stale port data.
REG_READ_WAIT_STATES = 6


class CompileError(Exception):
    def __init__(self, message: str, *, pattern: str = "", offset: Optional[int] = None):
        super().__init__(message)
        self.pattern = pattern
        self.offset = offset


@dataclass
class Branch:
    cond: Optional[str]  # None means unconditional
    actions: List[Tuple[str, str]]
    next: str


@dataclass
class FsState:
    name: str
    branches: List[Branch] = field(default_factory=list)
    default_actions: List[Tuple[str, str]] = field(default_factory=list)
    default_next: Optional[str] = None
    rdregs: Optional[List[str]] = None  # 4 combinational RDREG expressions
    mem: Optional[Dict[str, str]] = None


@dataclass
class SymVar:
    key: str
    kind: str  # 'r' or 'v'
    index: int
    wire: str
    width: int
    expr: str
    encoded: bool
    anchor: Optional[str] = None
    delta: int = 0
    const: Optional[int] = None
    field_pos: Optional[int] = None


@dataclass
class WireDecl:
    width: int
    name: str
    expr: str


@dataclass
class BlockPlan:
    index: int
    pattern: Pattern
    words: List[int]
    decoded: List[DecodedInsn]
    fields: list
    fixed_mask: int
    fixed_value: int
    opcode: int
    sym_vars: List[SymVar]
    wires: List[WireDecl]
    read_groups: List[List[int]]
    write_groups: List[List[int]]
    dirty_regs: List[int]
    zero_regs: Set[int]
    states: List[FsState]
    start_state: str
    microops: List[MicroOp]
    schedule: Schedule
    max_regs: int
    notes: List[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.pattern.name

    @property
    def code_size(self) -> int:
        return len(self.words) * 4

    def sym_by_key(self) -> Dict[str, SymVar]:
        return {s.key: s for s in self.sym_vars}


def _hex32(v: int) -> str:
    return f"32'h{v & 0xFFFFFFFF:08x}"


def _hex5(v: int) -> str:
    return f"5'd{v & 0x1F}"


def _sign16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def _parse_affine(text: str) -> Tuple[Optional[str], int]:
    """Parse a simple affine expression ``rN + K`` / ``vN - K``."""
    s = text.strip()
    if not s:
        raise ValueError("empty pre-condition expression")
    var: Optional[str] = None
    off = 0
    for m in re.finditer(r"([+-]?)\s*([^+-]+)", s):
        sign = -1 if m.group(1) == "-" else 1
        term = m.group(2).strip()
        if not term:
            continue
        if re.fullmatch(r"[rv]\d+", term):
            if var is not None:
                raise ValueError(f"unsupported multi-variable expression {text!r}")
            var = term
        else:
            off += sign * int(term, 0)
    return var, off


class _BlockCompiler:
    def __init__(self, pattern: Pattern, word_index: int, reg_by_phys: Dict[int, int]):
        self.pat = pattern
        self.bi = word_index
        self.prefix = f"b{word_index}_"
        self.N = len(pattern.registers)
        self.M = len(pattern.values)
        self.words = pattern.mips_words()
        self.decoded = [decode(w) for w in self.words]
        self.offset_to_index = {i * 4: i for i in range(len(self.words))}
        self.reg_by_phys = reg_by_phys
        self.wires: List[WireDecl] = []
        self.sym: Dict[str, SymVar] = {}
        self.fixed_mask = 0
        self.fixed_value = 0
        self.opcode = 0
        self.zero_regs: Set[int] = set()
        self.dirty: Set[int] = set()
        self.states: List[FsState] = []
        self.state_names: Set[str] = set()
        self._pcnext_labels: Optional[Tuple[str, str]] = None
        self.microops: List[MicroOp] = []
        self.notes: List[str] = []
        self.values_by_offset: Dict[int, int] = {}
        for idx, v in enumerate(pattern.values):
            self.values_by_offset.setdefault(v.offset, idx)
        self._build_symbols()

    # ------------------------------------------------------------------ symbols
    def _build_symbols(self) -> None:
        pat = self.pat
        all_keys: List[str] = [f"r{i}" for i in range(self.N)] + [
            f"v{i}" for i in range(self.M)
        ]
        all_set = set(all_keys)

        encoded: Dict[str, object] = {}
        for fld in pat.fields:
            if fld.kind == "c":
                mask = ((1 << fld.width) - 1) << fld.pos
                self.fixed_mask |= mask
                self.fixed_value |= (int(fld.value) << fld.pos) & mask
            elif fld.kind == "r":
                key = f"r{fld.value}"
                if int(fld.value) >= self.N:
                    raise CompileError(
                        f"pattern {pat.name!r}: register r{fld.value} in encoding is out of range "
                        f"(pattern has {self.N} registers)",
                        pattern=pat.name,
                    )
                if fld.width != 5:
                    raise CompileError(
                        f"pattern {pat.name!r}: register field {fld.text!r} has width {fld.width}, "
                        "only 5-bit register fields are supported",
                        pattern=pat.name,
                    )
                if key in encoded:
                    raise CompileError(
                        f"pattern {pat.name!r}: register {key} is encoded more than once",
                        pattern=pat.name,
                    )
                encoded[key] = fld
            elif fld.kind == "v":
                key = f"v{fld.value}"
                if int(fld.value) >= self.M:
                    raise CompileError(
                        f"pattern {pat.name!r}: value v{fld.value} in encoding is out of range "
                        f"(pattern has {self.M} values)",
                        pattern=pat.name,
                    )
                if fld.width > 32:
                    raise CompileError(
                        f"pattern {pat.name!r}: value field {fld.text!r} is wider than 32 bits",
                        pattern=pat.name,
                    )
                if key in encoded:
                    raise CompileError(
                        f"pattern {pat.name!r}: value {key} is encoded more than once",
                        pattern=pat.name,
                    )
                encoded[key] = fld
        # MIPS extension opcode field lives at bits 31:26.
        self.opcode = (self.fixed_value >> 26) & 0x3F

        # Build affine equality graph and constant assignments.
        graph: Dict[str, List[Tuple[str, int]]] = {k: [] for k in all_keys}
        const_hints: Dict[str, int] = {}
        for pre in pat.preconditions:
            try:
                lv, loff = _parse_affine(pre.lhs)
                rv, roff = _parse_affine(pre.rhs)
            except ValueError as exc:
                raise CompileError(
                    f"pattern {pat.name!r}: bad pre-condition "
                    f"{pre.lhs}{pre.op}{pre.rhs}: {exc}",
                    pattern=pat.name,
                ) from exc
            for key, label in ((lv, pre.lhs), (rv, pre.rhs)):
                if key is not None and key not in all_set:
                    kind = key[0]
                    raise CompileError(
                        f"pattern {pat.name!r}: pre-condition variable {label!r} is out of range",
                        pattern=pat.name,
                    )
            if pre.op != "=":
                # Relational pre-conditions constrain pattern matching; they
                # are recorded but do not provide a compile-time affine value.
                self.notes.append(
                    f"pre-condition {pre.lhs}{pre.op}{pre.rhs} treated as match-time constraint"
                )
                continue
            if lv is not None and rv is not None:
                if lv == rv:
                    if loff != roff:
                        self.notes.append(
                            f"inconsistent self pre-condition {pre.lhs}={pre.rhs} ignored"
                        )
                    continue
                delta = roff - loff  # lv = rv + delta
                graph[lv].append((rv, delta))
                graph[rv].append((lv, -delta))
            elif lv is not None:
                const_hints[lv] = roff - loff
            elif rv is not None:
                const_hints[rv] = loff - roff

        # Resolve each symbol to an encoded field, an affine offset from an
        # encoded field, a pre-condition constant, or the concrete BBW value.
        # Resolve encoded anchors first so affine derivations can refer to them.
        ordered_keys = [k for k in all_keys if k in encoded] + [
            k for k in all_keys if k not in encoded
        ]
        for key in ordered_keys:
            kind = key[0]
            index = int(key[1:])
            if kind == "r":
                width = 5
                concrete = pat.registers[index]
                wire = f"{self.prefix}preg_{index}"
                const_expr = _hex5(concrete)
            else:
                width = 16
                concrete = pat.values[index].address if index < len(pat.values) else 0
                wire = f"{self.prefix}val_{index}"
                const_expr = _hex32(concrete & 0xFFFF)

            if key in encoded:
                fld = encoded[key]
                if kind == "r":
                    expr = f"instr_blk[{fld.pos} +: 5]"
                    self.wires.append(WireDecl(5, wire, expr))
                else:
                    w = int(fld.width)
                    width = w
                    sl = (
                        f"instr_blk[{fld.pos}]"
                        if w == 1
                        else f"instr_blk[{fld.pos} +: {w}]"
                    )
                    expr = sl if w >= 32 else "{{%d{1'b0}}, %s}" % (32 - w, sl)
                    self.wires.append(WireDecl(32, wire, expr))
                self.sym[key] = SymVar(
                    key=key,
                    kind=kind,
                    index=index,
                    wire=wire,
                    width=width,
                    expr=expr,
                    encoded=True,
                    anchor=key,
                    delta=0,
                    field_pos=int(fld.pos),
                )
                continue

            # Search the affine graph for an encoded anchor.
            found: Optional[Tuple[str, int]] = None
            queue: List[Tuple[str, int]] = [(key, 0)]
            visited = {key}
            while queue and found is None:
                cur, off = queue.pop(0)
                for nxt, delta in graph.get(cur, []):
                    if nxt in visited:
                        continue
                    noff = off + delta  # key = cur + off = nxt + (off + delta)
                    if nxt in encoded:
                        found = (nxt, noff)
                        break
                    visited.add(nxt)
                    queue.append((nxt, noff))
            if found is not None:
                anchor_key, delta = found
                anchor = self.sym[anchor_key]
                if kind == "r":
                    width = 5
                    if delta == 0:
                        expr = anchor.wire
                    else:
                        expr = f"({anchor.wire} + 5'd{delta & 0x1F})"
                    self.wires.append(WireDecl(5, wire, expr))
                    # A derived dynamic register is $zero only if all
                    # reachable anchors are known zero; keep the concrete
                    # zero-register marking for constant components only.
                else:
                    width = anchor.width
                    mask = (1 << width) - 1
                    if delta == 0:
                        expr = anchor.wire
                    else:
                        expr = (
                            f"({anchor.wire} + 32'h{delta & 0xFFFFFFFF:08x}) "
                            f"& 32'h{mask:08x}"
                        )
                    self.wires.append(WireDecl(32, wire, expr))
                self.sym[key] = SymVar(
                    key=key,
                    kind=kind,
                    index=index,
                    wire=wire,
                    width=width,
                    expr=expr,
                    encoded=False,
                    anchor=anchor_key,
                    delta=delta,
                )
                continue

            if key in const_hints:
                val = const_hints[key]
                const_expr = _hex5(val) if kind == "r" else _hex32(val & 0xFFFF)
            elif kind == "r":
                val = concrete
            else:
                val = concrete
            self.wires.append(WireDecl(width, wire, const_expr))
            self.sym[key] = SymVar(
                key=key,
                kind=kind,
                index=index,
                wire=wire,
                width=width,
                expr=const_expr,
                encoded=False,
                const=val,
            )
            if kind == "r" and ((val if key in const_hints else concrete) & 0x1F) == 0:
                self.zero_regs.add(index)

    # --------------------------------------------------------------- utilities
    def _new_state(
        self,
        suffix: str,
        *,
        branches: Optional[List[Branch]] = None,
        default_actions: Optional[List[Tuple[str, str]]] = None,
        default_next: Optional[str] = None,
        rdregs: Optional[List[str]] = None,
        mem: Optional[Dict[str, str]] = None,
    ) -> FsState:
        name = suffix if suffix.startswith(self.prefix) else f"{self.prefix}{suffix}"
        if name in self.state_names:
            raise CompileError(f"internal duplicate state {name}", pattern=self.pat.name)
        self.state_names.add(name)
        st = FsState(
            name=name,
            branches=branches or [],
            default_actions=default_actions or [],
            default_next=default_next,
            rdregs=rdregs,
            mem=mem,
        )
        self.states.append(st)
        return st

    def _uncond(self, suffix: str, actions: List[Tuple[str, str]], nxt: str, **kw) -> FsState:
        return self._new_state(
            suffix,
            branches=[Branch(None, actions, nxt)],
            default_next=nxt,
            **kw,
        )

    def _reg_operand(self, k: int, offset: Optional[int] = None) -> str:
        if k < 0 or k >= self.N:
            raise CompileError(
                f"pattern {self.pat.name!r}: instruction register index r{k} is out of range "
                f"(pattern has {self.N} registers)",
                pattern=self.pat.name,
                offset=offset,
            )
        if k in self.zero_regs:
            return "32'd0"
        return f"t{k}"

    def _imm_expr(self, insn: DecodedInsn, offset: int, signed: bool) -> str:
        vidx = self.values_by_offset.get(offset)
        if vidx is not None:
            sv = self.sym.get(f"v{vidx}")
            if sv is None:
                raise CompileError(
                    f"pattern {self.pat.name!r}: no symbol for value v{vidx}",
                    pattern=self.pat.name,
                    offset=offset,
                )
            w = sv.wire
            if signed:
                return "{{16{%s[15]}}, %s[15:0]}" % (w, w)
            return "{16'b0, %s[15:0]}" % w
        raw = insn.imm & 0xFFFF
        val = _sign16(raw) if signed else raw
        return _hex32(val)

    def _link_reg_index(self, offset: int) -> int:
        """Find canonical register index mapped to physical $31."""
        for idx in range(self.N):
            sv = self.sym[f"r{idx}"]
            if sv.encoded:
                if self.pat.registers[idx] == 31:
                    # Only safe if the encoded field cannot vary; an encoded
                    # register could be any physical register at runtime.
                    raise CompileError(
                        f"pattern {self.pat.name!r}: link register $31 is runtime-encoded; "
                        "jal/jalr/bltzal/bgezal with dynamic $31 is not supported",
                        pattern=self.pat.name,
                        offset=offset,
                    )
                continue
            if sv.const is not None:
                if (int(sv.const) & 0x1F) == 31:
                    return idx
            elif self.pat.registers[idx] == 31:
                # Derived dynamic register that happened to be $31 in the
                # sample pattern cannot be assumed to be $31 at runtime.
                raise CompileError(
                    f"pattern {self.pat.name!r}: link register $31 is derived dynamically; "
                    "cannot synthesize link write",
                    pattern=self.pat.name,
                    offset=offset,
                )
        raise CompileError(
            f"pattern {self.pat.name!r}: instruction links via $31 but pattern registers "
            f"{self.pat.registers} do not contain a constant $31",
            pattern=self.pat.name,
            offset=offset,
        )

    def _dirty_write(self, k: int, expr: str, actions: List[Tuple[str, str]], offset: int) -> None:
        if k < 0 or k >= self.N:
            raise CompileError(
                f"pattern {self.pat.name!r}: destination register r{k} is out of range",
                pattern=self.pat.name,
                offset=offset,
            )
        if k in self.zero_regs:
            # Reads-through as zero; disable its wire if not already constant 0
            return
        self.dirty.add(k)
        actions.append((f"t{k}", expr))

    def _load_wires(self, offset: int) -> None:
        # Lazily declared helper wires use the shared global mem_addr_r.
        names = {w.name for w in self.wires}
        helper = [
            (
                f"{self.prefix}load_byte",
                32,
                "((MDATA_IN >> (8 * (2'd3 - mem_addr_r[1:0]))) & 32'h000000ff)",
            ),
            (
                f"{self.prefix}load_sext_byte",
                32,
                "{{24{%sload_byte[7]}}, %sload_byte[7:0]}"
                % (self.prefix, self.prefix),
            ),
            (
                f"{self.prefix}load_half",
                32,
                "(mem_addr_r[1] ? {16'b0, MDATA_IN[15:0]} : {16'b0, MDATA_IN[31:16]})",
            ),
            (
                f"{self.prefix}load_sext_half",
                32,
                "{{16{%sload_half[15]}}, %sload_half[15:0]}"
                % (self.prefix, self.prefix),
            ),
        ]
        for name, width, expr in helper:
            if name not in names:
                self.wires.append(WireDecl(width, name, expr))

    # -------------------------------------------------------------- FSM build
    def compile(self, scheduler_name: str = "sequential") -> BlockPlan:
        pat = self.pat
        if not self.words:
            raise CompileError(f"pattern {pat.name!r}: empty code block", pattern=pat.name)
        # Validate register indices used in every instruction before building.
        for idx, (insn, off) in enumerate(zip(self.decoded, range(0, len(self.words) * 4, 4))):
            if insn.kind == "unsupported":
                raise CompileError(
                    f"pattern {pat.name!r}: unsupported MIPS instruction {insn.mnemonic!r} "
                    f"at byte offset 0x{off:x} (word 0x{insn.word:08x})",
                    pattern=pat.name,
                    offset=off,
                )

        # Identify branches and delay slots.
        branch_indices: Set[int] = set()
        for i, insn in enumerate(self.decoded):
            if insn.kind in ("branch", "branch_regimm", "jump_imm", "jump_imm_link", "jump_reg", "jump_reg_link"):
                branch_indices.add(i)
        delay_after: Dict[int, int] = {}  # branch index -> delay slot index
        delayed_by: Dict[int, int] = {}  # delay slot index -> branch index
        for i in branch_indices:
            if i + 1 < len(self.decoded):
                if (i + 1) in branch_indices:
                    raise CompileError(
                        f"pattern {pat.name!r}: branch at offset 0x{i * 4:x} is directly followed "
                        "by another branch (illegal delay slot)",
                        pattern=pat.name,
                        offset=i * 4,
                    )
                delay_after[i] = i + 1
                delayed_by[i + 1] = i

        def entry(idx: int) -> str:
            return f"{self.prefix}ins{idx}"

        def commit_label(branch_idx: int) -> str:
            return f"{self.prefix}ins{branch_idx}_commit"

        end_label = f"{self.prefix}end"

        # Plan read/write groups.
        read_regs = [k for k in range(self.N) if k not in self.zero_regs]
        read_groups = [read_regs[i : i + 4] for i in range(0, len(read_regs), 4)]

        # We need dirty set before emitting writeback; pre-scan writes.
        for insn in self.decoded:
            if insn.kind in ("alu", "shift_imm", "shift_var"):
                k = insn.rd
                if k < self.N and k not in self.zero_regs:
                    self.dirty.add(k)
            elif insn.kind == "alu_imm":
                k = insn.rt
                if k < self.N and k not in self.zero_regs:
                    self.dirty.add(k)
            elif insn.kind == "load":
                k = insn.rt
                if k < self.N and k not in self.zero_regs:
                    self.dirty.add(k)
            elif insn.kind == "hilo_read":
                k = insn.rd
                if k < self.N and k not in self.zero_regs:
                    self.dirty.add(k)
            elif insn.kind == "jump_reg_link":
                k = insn.rd
                if k < self.N and k not in self.zero_regs:
                    self.dirty.add(k)
            elif insn.kind in ("jump_imm_link",):
                # Validate/find link index below; add now if possible.
                pass
            elif insn.kind == "branch_regimm":
                if insn.mnemonic in ("bltzal", "bgezal"):
                    pass
        # Validate link register availability eagerly for link instructions.
        for i, insn in enumerate(self.decoded):
            off = i * 4
            if insn.kind in ("jump_imm_link",):
                self.dirty.add(self._link_reg_index(off))
            elif insn.kind == "branch_regimm" and insn.mnemonic in ("bltzal", "bgezal"):
                self.dirty.add(self._link_reg_index(off))

        dirty_list = sorted(self.dirty)
        write_groups = [dirty_list[i : i + 2] for i in range(0, len(dirty_list), 2)]

        # Register initialization / read setup states.
        start_label = f"{self.prefix}start"
        start_actions: List[Tuple[str, str]] = []
        for k in sorted(self.zero_regs):
            start_actions.append((f"t{k}", "32'd0"))
        first_exec = entry(0)
        # Chain read groups before first instruction.
        next_after_reads = first_exec
        read_state_plan: List[Tuple[str, List[int], str]] = []
        for gi in range(len(read_groups) - 1, -1, -1):
            grp = read_groups[gi]
            wait_name = f"{self.prefix}read{gi}_wait"
            set_name = f"{self.prefix}read{gi}_set"
            read_state_plan.append((set_name, grp, wait_name))
            next_after_reads = set_name
        read_state_plan.reverse()
        self._uncond("start", start_actions, next_after_reads)

        # Emit read states in forward order.
        for gi, (set_name, grp, wait_name) in enumerate(read_state_plan):
            next_set = (
                read_state_plan[gi + 1][0] if gi + 1 < len(read_state_plan) else first_exec
            )
            exprs = [f"{self.prefix}preg_{k}" for k in grp]
            while len(exprs) < 4:
                exprs.append("5'd0")
            set_actions = [("rdcnt_r", "3'd0")]
            self._uncond(f"read{gi}_set", set_actions, wait_name, rdregs=exprs)
            latch_actions = []
            for slot, k in enumerate(grp):
                latch_actions.append((f"t{k}", f"RDREG{slot + 1}DATA"))
            wait = self._new_state(
                f"read{gi}_wait",
                branches=[
                    Branch(
                        f"GR && (rdcnt_r == 3'd{REG_READ_WAIT_STATES})",
                        latch_actions + [("rdcnt_r", "3'd0")],
                        next_set,
                    ),
                    Branch(
                        "GR",
                        [("rdcnt_r", "rdcnt_r + 3'd1")],
                        wait_name,
                    ),
                ],
                default_next=wait_name,
                rdregs=exprs,
            )
            # _new_state already registered; use wait_name variable only.

        # Emit instruction states.
        for i, (insn, off) in enumerate(zip(self.decoded, range(0, len(self.words) * 4, 4))):
            is_branch = i in branch_indices
            if i in delayed_by:
                successor = commit_label(delayed_by[i])
            elif i + 1 < len(self.decoded):
                successor = entry(i + 1)
            else:
                successor = end_label

            if is_branch:
                next_after = entry(i + 1) if i in delay_after else commit_label(i)
                self._emit_branch(i, insn, off, next_after, commit_label(i), end_label, delay_after, delayed_by)
            elif insn.kind == "load":
                self._emit_load(i, insn, off, successor)
            elif insn.kind == "store":
                self._emit_store(i, insn, off, successor)
            elif insn.kind == "hilo_mul":
                self._emit_mul(i, insn, off, successor)
            elif insn.kind == "hilo_div":
                self._emit_div(i, insn, off, successor)
            elif insn.kind == "hilo_write":
                actions = []
                src = self._reg_operand(insn.rs, off)
                if insn.mnemonic == "mthi":
                    actions.append(("hi_r", src))
                else:
                    actions.append(("lo_r", src))
                self._uncond(f"ins{i}", actions, successor)
            else:
                self._emit_alu_or_hilo_read(i, insn, off, successor)

            # Schedule metadata (one micro-op per MIPS instruction).
            reads: List[int] = []
            writes: Optional[int] = None
            mem = insn.kind in ("load", "store")
            if insn.kind in ("alu", "shift_var", "alu_imm"):
                reads = [insn.rs, insn.rt]
                writes = insn.rd if insn.kind == "alu" or insn.kind.startswith("shift") else insn.rt
            elif insn.kind == "shift_imm":
                reads = [insn.rt]
                writes = insn.rd
            elif insn.kind in ("load", "store"):
                reads = [insn.rs] + ([insn.rt] if insn.kind == "store" else [])
                writes = insn.rt if insn.kind == "load" else None
            elif insn.kind in ("branch", "branch_regimm"):
                reads = [insn.rs, insn.rt]
            elif insn.kind in ("jump_reg", "jump_reg_link"):
                reads = [insn.rs]
                writes = insn.rd if insn.kind == "jump_reg_link" else None
            elif insn.kind == "hilo_read":
                writes = insn.rd
            elif insn.kind in ("hilo_write", "hilo_mul", "hilo_div"):
                reads = [insn.rs, insn.rt]
            deps = (self.microops[-1].name,) if self.microops else ()
            self.microops.append(
                MicroOp(
                    name=f"ins{i}_{insn.mnemonic}",
                    kind=insn.kind,
                    deps=deps,
                    resource=ResourceUse(
                        read_regs=tuple(r for r in reads if r < self.N),
                        write_reg=writes,
                        uses_memory=mem,
                        is_control=is_branch,
                    ),
                    latency=1,
                    note=f"byte offset 0x{off:x}",
                )
            )

        # Branch commit states.
        for i in sorted(branch_indices):
            self._emit_commit(i, commit_label(i), end_label, delay_after)

        # End of block / writeback.
        end_next = f"{self.prefix}end_next"
        if write_groups:
            self._emit_writeback(write_groups, f"{self.prefix}wait_done")
            end_next = f"{self.prefix}wb0_arm"
        else:
            end_next = f"{self.prefix}wait_done"
        self._uncond("end", [], end_next)

        # Shared wait_done state: wait for write-buffer drain then finish.
        wait_done = self._new_state(
            "wait_done",
            branches=[
                Branch(
                    "GR && REGEMPTY && EXTNOP_MA",
                    [("dne_r", "1'b1")],
                    f"{self.prefix}done",
                )
            ],
            default_next=f"{self.prefix}wait_done",
        )
        self._new_state(
            "done",
            branches=[
                Branch(
                    "~en_r",
                    [],
                    "S_IDLE",
                )
            ],
            default_next=f"{self.prefix}done",
        )

        # Schedule and build plan.
        sched = get_scheduler(scheduler_name)
        schedule = sched.schedule(self.microops, pat.name)
        plan = BlockPlan(
            index=self.bi,
            pattern=pat,
            words=self.words,
            decoded=self.decoded,
            fields=pat.fields,
            fixed_mask=self.fixed_mask,
            fixed_value=self.fixed_value,
            opcode=self.opcode,
            sym_vars=[self.sym[k] for k in sorted(self.sym.keys())],
            wires=self.wires,
            read_groups=read_groups,
            write_groups=write_groups,
            dirty_regs=dirty_list,
            zero_regs=set(self.zero_regs),
            states=self.states,
            start_state=start_label,
            microops=self.microops,
            schedule=schedule,
            max_regs=max(1, self.N),
            notes=self.notes,
        )
        return plan

    # ------------------------------------------------------------ instructions
    def _emit_alu_or_hilo_read(
        self, i: int, insn: DecodedInsn, off: int, successor: str
    ) -> None:
        actions: List[Tuple[str, str]] = []
        if insn.mnemonic == "nop":
            self._uncond(f"ins{i}", [], successor)
            return
        if insn.kind == "hilo_read":
            dest = self._reg_operand(insn.rd, off)
            src = "hi_r" if insn.mnemonic == "mfhi" else "lo_r"
            if insn.rd not in self.zero_regs:
                self._dirty_write(insn.rd, src, actions, off)
            self._uncond(f"ins{i}", actions, successor)
            return
        if insn.kind == "shift_imm":
            val = self._reg_operand(insn.rt, off)
            sh = f"5'd{insn.sa & 31}"
            if insn.mnemonic == "sll":
                expr = f"({val} << {sh})"
            elif insn.mnemonic == "srl":
                expr = f"({val} >> {sh})"
            else:
                expr = f"($signed({val}) >>> {sh})"
            self._dirty_write(insn.rd, expr, actions, off)
        elif insn.kind == "shift_var":
            a = self._reg_operand(insn.rt, off)
            b = self._reg_operand(insn.rs, off)
            sh = f"({b}[4:0])" if b != "32'd0" else "5'd0"
            if insn.mnemonic == "sllv":
                expr = f"({a} << {sh})"
            elif insn.mnemonic == "srlv":
                expr = f"({a} >> {sh})"
            else:
                expr = f"($signed({a}) >>> {sh})"
            self._dirty_write(insn.rd, expr, actions, off)
        elif insn.kind == "alu":
            a = self._reg_operand(insn.rs, off)
            b = self._reg_operand(insn.rt, off)
            if insn.mnemonic in ("add", "addu"):
                expr = f"({a} + {b})"
            elif insn.mnemonic in ("sub", "subu"):
                expr = f"({a} - {b})"
            elif insn.mnemonic == "and":
                expr = f"({a} & {b})"
            elif insn.mnemonic == "or":
                expr = f"({a} | {b})"
            elif insn.mnemonic == "xor":
                expr = f"({a} ^ {b})"
            elif insn.mnemonic == "nor":
                expr = f"(~({a} | {b}))"
            elif insn.mnemonic == "slt":
                expr = f"($signed({a}) < $signed({b})) ? 32'd1 : 32'd0"
            elif insn.mnemonic == "sltu":
                expr = f"({a} < {b}) ? 32'd1 : 32'd0"
            else:  # pragma: no cover
                raise CompileError(
                    f"pattern {self.pat.name!r}: unsupported ALU op {insn.mnemonic!r}",
                    pattern=self.pat.name,
                    offset=off,
                )
            self._dirty_write(insn.rd, expr, actions, off)
        elif insn.kind == "alu_imm":
            a = self._reg_operand(insn.rs, off)
            simm = self._imm_expr(insn, off, signed=True)
            zimm = self._imm_expr(insn, off, signed=False)
            if insn.mnemonic in ("addi", "addiu"):
                expr = f"({a} + {simm})"
            elif insn.mnemonic == "slti":
                expr = f"($signed({a}) < $signed({simm})) ? 32'd1 : 32'd0"
            elif insn.mnemonic == "sltiu":
                expr = f"({a} < {simm}) ? 32'd1 : 32'd0"
            elif insn.mnemonic == "andi":
                expr = f"({a} & {zimm})"
            elif insn.mnemonic == "ori":
                expr = f"({a} | {zimm})"
            elif insn.mnemonic == "xori":
                expr = f"({a} ^ {zimm})"
            elif insn.mnemonic == "lui":
                expr = f"({zimm} << 16)"
            else:  # pragma: no cover
                raise CompileError(
                    f"pattern {self.pat.name!r}: unsupported immediate op {insn.mnemonic!r}",
                    pattern=self.pat.name,
                    offset=off,
                )
            self._dirty_write(insn.rt, expr, actions, off)
        else:  # pragma: no cover
            raise CompileError(
                f"pattern {self.pat.name!r}: unsupported instruction {insn.mnemonic!r}",
                pattern=self.pat.name,
                offset=off,
            )
        self._uncond(f"ins{i}", actions, successor)

    def _emit_load(self, i: int, insn: DecodedInsn, off: int, successor: str) -> None:
        base = self._reg_operand(insn.rs, off)
        imm = self._imm_expr(insn, off, signed=True)
        addr = f"({base} + {imm})"
        self._uncond(f"ins{i}", [("mem_addr_r", addr)], f"{self.prefix}ins{i}_req")
        size = {"lb": 1, "lbu": 1, "lh": 2, "lhu": 2, "lw": 4}[insn.mnemonic]
        mem = {
            "addr": "mem_addr_r",
            "wdata": "32'd0",
            "oe": "1'b1",
            "we": "1'b0",
            "bls": "1'b1" if size == 1 else "1'b0",
            "hls": "1'b1" if size == 2 else "1'b0",
        }
        req_name = f"{self.prefix}ins{i}_req"
        self._new_state(
            req_name,
            branches=[
                Branch("GR && (pclkcnt == 2'b10)", [], f"{self.prefix}ins{i}_wlow")
            ],
            default_next=req_name,
            mem=mem,
        )
        wlow_name = f"{self.prefix}ins{i}_wlow"
        self._new_state(
            wlow_name,
            branches=[
                Branch("~MDATA_VLD_IN", [], f"{self.prefix}ins{i}_wvld")
            ],
            default_next=wlow_name,
        )
        self._load_wires(off)
        if insn.mnemonic == "lw":
            load_expr = "MDATA_IN"
        elif insn.mnemonic == "lbu":
            load_expr = f"{self.prefix}load_byte"
        elif insn.mnemonic == "lb":
            load_expr = f"{self.prefix}load_sext_byte"
        elif insn.mnemonic == "lhu":
            load_expr = f"{self.prefix}load_half"
        elif insn.mnemonic == "lh":
            load_expr = f"{self.prefix}load_sext_half"
        else:  # pragma: no cover
            load_expr = "MDATA_IN"
        actions: List[Tuple[str, str]] = []
        if insn.rt not in self.zero_regs:
            self._dirty_write(insn.rt, load_expr, actions, off)
        wvld_name = f"{self.prefix}ins{i}_wvld"
        self._new_state(
            wvld_name,
            branches=[Branch("MDATA_VLD_IN", actions, successor)],
            default_next=wvld_name,
        )

    def _emit_store(self, i: int, insn: DecodedInsn, off: int, successor: str) -> None:
        base = self._reg_operand(insn.rs, off)
        imm = self._imm_expr(insn, off, signed=True)
        addr = f"({base} + {imm})"
        self._uncond(f"ins{i}", [("mem_addr_r", addr)], f"{self.prefix}ins{i}_data")
        data = self._reg_operand(insn.rt, off)
        if insn.mnemonic == "sw":
            wdata_expr = data
        elif insn.mnemonic == "sb":
            wdata_expr = (
                f"(({data} & 32'h000000ff) << (8 * (2'd3 - mem_addr_r[1:0])))"
            )
        elif insn.mnemonic == "sh":
            wdata_expr = (
                f"(mem_addr_r[1] ? ({data} & 32'h0000ffff) : "
                f"(({data} & 32'h0000ffff) << 16))"
            )
        else:  # pragma: no cover
            raise CompileError(
                f"pattern {self.pat.name!r}: unsupported store {insn.mnemonic!r}",
                pattern=self.pat.name,
                offset=off,
            )
        data_name = f"{self.prefix}ins{i}_data"
        self._uncond(data_name, [("mem_wdata_r", wdata_expr)], f"{self.prefix}ins{i}_req")
        size = {"sb": 1, "sh": 2, "sw": 4}[insn.mnemonic]
        mem = {
            "addr": "mem_addr_r",
            "wdata": "mem_wdata_r",
            "oe": "1'b0",
            "we": "1'b1",
            "bls": "1'b1" if size == 1 else "1'b0",
            "hls": "1'b1" if size == 2 else "1'b0",
        }
        req_name = f"{self.prefix}ins{i}_req"
        self._new_state(
            req_name,
            branches=[
                Branch("GR && (pclkcnt == 2'b10)", [], f"{self.prefix}ins{i}_wlow")
            ],
            default_next=req_name,
            mem=mem,
        )
        wlow_name = f"{self.prefix}ins{i}_wlow"
        self._new_state(
            wlow_name,
            branches=[
                Branch("~MDATA_VLD_IN", [], f"{self.prefix}ins{i}_wvld")
            ],
            default_next=wlow_name,
        )
        wvld_name = f"{self.prefix}ins{i}_wvld"
        self._new_state(
            wvld_name,
            branches=[Branch("MDATA_VLD_IN", [], successor)],
            default_next=wvld_name,
        )

    def _emit_mul(self, i: int, insn: DecodedInsn, off: int, successor: str) -> None:
        a = self._reg_operand(insn.rs, off)
        b = self._reg_operand(insn.rt, off)
        prod = f"{self.prefix}prod_{i}"
        if insn.mnemonic == "mult":
            rhs = f"($signed({a}) * $signed({b}))"
            self.wires.append(WireDecl(64, prod, rhs))
        else:
            rhs = f"({{32'b0, {a}}} * {{32'b0, {b}}})"
            self.wires.append(WireDecl(64, prod, rhs))
        actions = [
            ("hi_r", f"{prod}[63:32]"),
            ("lo_r", f"{prod}[31:0]"),
        ]
        self._uncond(f"ins{i}", actions, successor)

    def _emit_div(self, i: int, insn: DecodedInsn, off: int, successor: str) -> None:
        a = self._reg_operand(insn.rs, off)
        b = self._reg_operand(insn.rt, off)
        q = f"{self.prefix}quot_{i}"
        r = f"{self.prefix}rem_{i}"
        if insn.mnemonic == "div":
            qrhs = f"(({b} == 32'd0) ? 32'd0 : $signed({a}) / $signed({b}))"
            rrhs = f"(({b} == 32'd0) ? 32'd0 : $signed({a}) % $signed({b}))"
        else:
            qrhs = f"(({b} == 32'd0) ? 32'd0 : {a} / {b})"
            rrhs = f"(({b} == 32'd0) ? 32'd0 : {a} % {b})"
        self.wires.append(WireDecl(32, q, qrhs))
        self.wires.append(WireDecl(32, r, rrhs))
        self._uncond(f"ins{i}", [("lo_r", q), ("hi_r", r)], successor)

    def _emit_branch(
        self,
        i: int,
        insn: DecodedInsn,
        off: int,
        next_after: str,
        commit_name: str,
        end_label: str,
        delay_after: Dict[int, int],
        delayed_by: Dict[int, int],
    ) -> None:
        actions: List[Tuple[str, str]] = []
        internal_target: Optional[str] = None
        always_taken = False
        if insn.kind in ("branch", "branch_regimm"):
            a = self._reg_operand(insn.rs, off)
            b = self._reg_operand(insn.rt, off)
            if insn.mnemonic == "beq":
                cond = f"({a} == {b})"
            elif insn.mnemonic == "bne":
                cond = f"({a} != {b})"
            elif insn.mnemonic == "blez":
                cond = f"($signed({a}) <= 32'sd0)"
            elif insn.mnemonic == "bgtz":
                cond = f"($signed({a}) > 32'sd0)"
            elif insn.mnemonic == "bltz":
                cond = f"($signed({a}) < 32'sd0)"
            elif insn.mnemonic == "bgez":
                cond = f"($signed({a}) >= 32'sd0)"
            elif insn.mnemonic == "bltzal":
                cond = f"($signed({a}) < 32'sd0)"
            elif insn.mnemonic == "bgezal":
                cond = f"($signed({a}) >= 32'sd0)"
            else:  # pragma: no cover
                raise CompileError(
                    f"pattern {self.pat.name!r}: unsupported branch {insn.mnemonic!r}",
                    pattern=self.pat.name,
                    offset=off,
                )
            if insn.mnemonic in ("bltzal", "bgezal"):
                link_k = self._link_reg_index(off)
                self._dirty_write(link_k, f"(pc_blk + {_hex32(off + 8)})", actions, off)
            target_rel = off + 4 + insn.branch_rel_bytes
            target_abs = f"(pc_blk + {_hex32(target_rel)})"
            actions.append(("br_taken_r", cond))
            actions.append(("cjmpadd_r", target_abs))
            if 0 <= target_rel < len(self.words) * 4 and target_rel % 4 == 0:
                ti = self.offset_to_index.get(target_rel)
                if ti is not None:
                    internal_target = f"{self.prefix}ins{ti}"
        elif insn.kind in ("jump_imm", "jump_imm_link"):
            always_taken = True
            upper = f"((pc_blk + {_hex32(off + 4)}) & 32'hf0000000)"
            lower = f"32'h{(insn.target << 2) & 0xFFFFFFFF:08x}"
            actions.append(("br_taken_r", "1'b1"))
            actions.append(("cjmpadd_r", f"({upper} | {lower})"))
            if insn.mnemonic == "jal":
                link_k = self._link_reg_index(off)
                self._dirty_write(link_k, f"(pc_blk + {_hex32(off + 8)})", actions, off)
        elif insn.kind in ("jump_reg", "jump_reg_link"):
            always_taken = True
            target = self._reg_operand(insn.rs, off)
            actions.append(("br_taken_r", "1'b1"))
            actions.append(("cjmpadd_r", target))
            if insn.mnemonic == "jalr":
                link_k = insn.rd
                if link_k not in self.zero_regs:
                    self._dirty_write(
                        link_k, f"(pc_blk + {_hex32(off + 8)})", actions, off
                    )
        else:  # pragma: no cover
            raise CompileError(
                f"pattern {self.pat.name!r}: unsupported control flow {insn.mnemonic!r}",
                pattern=self.pat.name,
                offset=off,
            )

        # Remember target classification for the commit state.
        setattr(self, f"_branch_internal_{i}", internal_target)
        self._uncond(f"ins{i}", actions, next_after)
        # Ensure commit state is created after instructions/commit pass; the
        # commit emitter uses this attribute.

    def _emit_commit(
        self,
        i: int,
        commit_name: str,
        end_label: str,
        delay_after: Dict[int, int],
    ) -> None:
        # Fallthrough target after branch+delay slot.
        delay_idx = delay_after.get(i)
        fall_idx = (delay_idx + 1) if delay_idx is not None else (i + 1)
        if delay_idx is not None and fall_idx < len(self.decoded):
            fall = f"{self.prefix}ins{fall_idx}"
        else:
            fall = end_label
        internal_target = getattr(self, f"_branch_internal_{i}", None)
        if internal_target is not None:
            self._new_state(
                f"ins{i}_commit",
                branches=[Branch("br_taken_r", [], internal_target)],
                default_next=fall,
            )
        else:
            pc_raise, pc_hold = self._ensure_pcnext(end_label)
            self._new_state(
                f"ins{i}_commit",
                branches=[Branch("br_taken_r", [], pc_raise)],
                default_next=fall,
            )

    def _ensure_pcnext(self, end_label: str) -> Tuple[str, str]:
        if self._pcnext_labels is not None:
            return self._pcnext_labels
        raise_label = f"{self.prefix}pc_raise"
        hold_label = f"{self.prefix}pc_hold"
        self._pcnext_labels = (raise_label, hold_label)
        # Create states now; commit states refer to these labels later.
        self._new_state(
            raise_label,
            branches=[
                Branch("GR && (pclkcnt == 2'b10)", [("pcnext_r", "1'b1")], hold_label)
            ],
            default_next=raise_label,
        )
        self._new_state(
            hold_label,
            branches=[
                Branch("GR && (pclkcnt == 2'b01)", [("pcnext_r", "1'b0")], end_label)
            ],
            default_next=hold_label,
        )
        return self._pcnext_labels

    def _emit_writeback(self, write_groups: List[List[int]], wait_done: str) -> None:
        for gi, grp in enumerate(write_groups):
            wait_name = f"{self.prefix}wb{gi}_wait"
            clear_name = f"{self.prefix}wb{gi}_clear"
            arm_actions: List[Tuple[str, str]] = []
            arm_actions.append(("wrreg1_r", f"{self.prefix}preg_{grp[0]}"))
            arm_actions.append(("wrdata1_r", f"t{grp[0]}"))
            arm_actions.append(("wrvalid1_r", "1'b1"))
            if len(grp) > 1:
                arm_actions.append(("wrreg2_r", f"{self.prefix}preg_{grp[1]}"))
                arm_actions.append(("wrdata2_r", f"t{grp[1]}"))
                arm_actions.append(("wrvalid2_r", "1'b1"))
            else:
                arm_actions.append(("wrreg2_r", "5'd0"))
                arm_actions.append(("wrdata2_r", "32'd0"))
                arm_actions.append(("wrvalid2_r", "1'b0"))
            next_after_clear = (
                f"{self.prefix}wb{gi + 1}_arm"
                if gi + 1 < len(write_groups)
                else wait_done
            )
            self._uncond(f"wb{gi}_arm", arm_actions, wait_name)
            self._new_state(
                wait_name,
                branches=[
                    Branch(
                        "GR && REGRDY && ~REGFULL",
                        [
                            ("regwrite1_r", "wrvalid1_r"),
                            ("regwrite2_r", "wrvalid2_r"),
                        ],
                        clear_name,
                    )
                ],
                default_next=wait_name,
            )
            self._uncond(
                f"wb{gi}_clear",
                [("regwrite1_r", "1'b0"), ("regwrite2_r", "1'b0")],
                next_after_clear,
            )


def compile_pattern(pattern: Pattern, index: int, scheduler_name: str = "sequential", reg_by_phys: Optional[Dict[int, int]] = None) -> BlockPlan:
    comp = _BlockCompiler(pattern, index, reg_by_phys or {})
    return comp.compile(scheduler_name)


def compile_file(bbw: BbwFile, scheduler_name: str = "sequential") -> List[BlockPlan]:
    plans: List[BlockPlan] = []
    for idx, pat in enumerate(bbw.patterns):
        plans.append(compile_pattern(pat, idx, scheduler_name))
    return plans
