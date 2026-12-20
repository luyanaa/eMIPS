"""Python reference (golden) semantics for compiled m2v-ng blocks.

The model mirrors the generated hardware's architectural contract:
* register values are read at block entry from the dynamically decoded
  physical register numbers (BBW encoding fields + affine preconditions),
* MIPS instructions execute in order with delay-slot and self-loop handling,
* memory is big-endian byte-addressed, with 32-bit aligned reads returned on
  MDATA_IN and lane-positioned full words driven on MDATA_OUT,
* only dirty registers are written back at the end of the block.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .compiler import BlockPlan, SymVar
from .mips import DecodedInsn


class GoldenError(Exception):
    pass


@dataclass
class GoldenResult:
    writes: Dict[int, int] = field(default_factory=dict)
    memory: Dict[int, int] = field(default_factory=dict)
    next_pc: Optional[int] = None
    pcnext: bool = False
    steps: int = 0
    hi: int = 0
    lo: int = 0


def u32(x: int) -> int:
    return x & 0xFFFFFFFF


def s32(x: int) -> int:
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x & 0x80000000 else x


def sext16(x: int) -> int:
    x &= 0xFFFF
    return x - 0x10000 if x & 0x8000 else x


def _runtime_symbols(plan: BlockPlan, instr_word: int) -> Dict[str, int]:
    """Resolve symbolic registers/values from an extension instruction word."""
    encoded: Dict[str, SymVar] = {s.key: s for s in plan.sym_vars if s.encoded}
    cache: Dict[str, int] = {}

    def get(key: str) -> int:
        if key in cache:
            return cache[key]
        sv = next(s for s in plan.sym_vars if s.key == key)
        if sv.encoded:
            pos = sv.field_pos or 0
            width = sv.width if sv.kind == "v" else 5
            val = (instr_word >> pos) & ((1 << width) - 1)
        elif sv.anchor is not None and sv.anchor != key and sv.anchor in encoded:
            base = get(sv.anchor)
            width = 5 if sv.kind == "r" else sv.width
            val = (base + sv.delta) & ((1 << width) - 1)
        elif sv.const is not None:
            val = int(sv.const) & (0x1F if sv.kind == "r" else 0xFFFFFFFF)
            if sv.kind == "v":
                val &= (1 << sv.width) - 1 if sv.width < 32 else 0xFFFFFFFF
        else:
            val = 0
        cache[key] = val
        return val

    return {s.key: get(s.key) for s in plan.sym_vars}


def execute_plan(
    plan: BlockPlan,
    instr_word: int,
    pc: int = 0x1000,
    reg_init: Optional[Dict[int, int]] = None,
    mem_init: Optional[Dict[int, int]] = None,
    *,
    max_steps: int = 100000,
) -> GoldenResult:
    """Execute the block's MIPS semantics for one extension instruction."""
    reg_init = dict(reg_init or {})
    mem = dict(mem_init or {})  # byte address -> byte value
    syms = _runtime_symbols(plan, instr_word)
    N = len(plan.pattern.registers)

    # Canonical temporary registers, initialized from the dynamically decoded
    # physical register numbers (as the generated hardware does).
    temps: List[int] = [0] * N
    for k in range(N):
        if k in plan.zero_regs:
            temps[k] = 0
        else:
            phys = syms[f"r{k}"] & 0x1F
            temps[k] = u32(reg_init.get(phys, 0))

    def reg(k: int, off: int) -> int:
        if k < 0 or k >= N:
            raise GoldenError(f"{plan.name}: register r{k} out of range at offset {off}")
        if k in plan.zero_regs:
            return 0
        return temps[k]

    def setreg(k: int, value: int, off: int) -> None:
        if k < 0 or k >= N:
            raise GoldenError(f"{plan.name}: register r{k} out of range at offset {off}")
        if k in plan.zero_regs:
            return
        temps[k] = u32(value)

    values_by_offset = {}
    for idx, v in enumerate(plan.pattern.values):
        values_by_offset.setdefault(v.offset, idx)

    def imm_raw(insn: DecodedInsn, off: int) -> int:
        vidx = values_by_offset.get(off)
        if vidx is not None:
            return syms.get(f"v{vidx}", insn.imm) & 0xFFFF
        return insn.imm & 0xFFFF

    def imm_signed(insn: DecodedInsn, off: int) -> int:
        return sext16(imm_raw(insn, off))

    def mem_read_word(addr: int) -> int:
        base = addr & ~3
        w = 0
        for i in range(4):
            w = (w << 8) | (mem.get((base + i) & 0xFFFFFFFF, 0) & 0xFF)
        return w

    def mem_write_byte(addr: int, byte: int) -> None:
        mem[addr & 0xFFFFFFFF] = byte & 0xFF

    steps = 0
    hi = 0
    lo = 0
    idx = 0
    pending: Optional[Tuple[bool, Optional[int], int, Optional[int]]] = None
    # pending = (taken, target_abs, branch_idx, internal_target_idx)
    next_pc: Optional[int] = None
    pcnext = False

    branch_indices = {
        i
        for i, insn in enumerate(plan.decoded)
        if insn.kind
        in ("branch", "branch_regimm", "jump_imm", "jump_imm_link", "jump_reg", "jump_reg_link")
    }
    offset_to_index = {i * 4: i for i in range(len(plan.decoded))}
    block_bytes = len(plan.decoded) * 4

    def commit_pending() -> None:
        nonlocal idx, next_pc, pcnext, pending
        assert pending is not None
        taken, target_abs, bidx, target_idx = pending
        pending = None
        if taken:
            if target_idx is not None:
                idx = target_idx
            else:
                next_pc = u32(target_abs or 0)
                pcnext = True
                idx = -1
        else:
            idx = bidx + 2  # skip branch + delay slot

    while 0 <= idx < len(plan.decoded):
        steps += 1
        if steps > max_steps:
            raise GoldenError(f"{plan.name}: exceeded max_steps={max_steps} (possible infinite loop)")
        insn = plan.decoded[idx]
        off = idx * 4
        did_branch = False

        if insn.kind == "alu":
            a = reg(insn.rs, off)
            b = reg(insn.rt, off)
            m = insn.mnemonic
            if m in ("add", "addu"):
                val = a + b
            elif m in ("sub", "subu"):
                val = a - b
            elif m == "and":
                val = a & b
            elif m == "or":
                val = a | b
            elif m == "xor":
                val = a ^ b
            elif m == "nor":
                val = ~(a | b)
            elif m == "slt":
                val = 1 if s32(a) < s32(b) else 0
            elif m == "sltu":
                val = 1 if u32(a) < u32(b) else 0
            else:
                raise GoldenError(f"{plan.name}: unsupported alu {m}")
            setreg(insn.rd, val, off)
        elif insn.kind == "alu_imm":
            a = reg(insn.rs, off)
            simm = imm_signed(insn, off)
            zimm = imm_raw(insn, off)
            m = insn.mnemonic
            if m in ("addi", "addiu"):
                val = a + simm
            elif m == "slti":
                val = 1 if s32(a) < simm else 0
            elif m == "sltiu":
                val = 1 if u32(a) < u32(simm) else 0
            elif m == "andi":
                val = a & zimm
            elif m == "ori":
                val = a | zimm
            elif m == "xori":
                val = a ^ zimm
            elif m == "lui":
                val = zimm << 16
            else:
                raise GoldenError(f"{plan.name}: unsupported alu_imm {m}")
            setreg(insn.rt, val, off)
        elif insn.kind == "shift_imm":
            a = reg(insn.rt, off)
            sh = insn.sa & 31
            if insn.mnemonic == "sll":
                val = a << sh
            elif insn.mnemonic == "srl":
                val = u32(a) >> sh
            elif insn.mnemonic == "sra":
                val = s32(a) >> sh
            else:
                raise GoldenError(f"{plan.name}: unsupported shift {insn.mnemonic}")
            setreg(insn.rd, val, off)
        elif insn.kind == "shift_var":
            a = reg(insn.rt, off)
            sh = reg(insn.rs, off) & 31
            if insn.mnemonic == "sllv":
                val = a << sh
            elif insn.mnemonic == "srlv":
                val = u32(a) >> sh
            elif insn.mnemonic == "srav":
                val = s32(a) >> sh
            else:
                raise GoldenError(f"{plan.name}: unsupported shift {insn.mnemonic}")
            setreg(insn.rd, val, off)
        elif insn.kind == "load":
            base = reg(insn.rs, off)
            addr = u32(base + imm_signed(insn, off))
            word = mem_read_word(addr)
            lane = addr & 3
            m = insn.mnemonic
            if m == "lw":
                val = word
            elif m == "lbu":
                val = (word >> (8 * (3 - lane))) & 0xFF
            elif m == "lb":
                val = sext16(((word >> (8 * (3 - lane))) & 0xFF) << 8) & 0xFF
                b = (word >> (8 * (3 - lane))) & 0xFF
                val = (b - 256) if b & 0x80 else b
            elif m == "lhu":
                val = (word >> 16) & 0xFFFF if lane < 2 else word & 0xFFFF
            elif m == "lh":
                half = (word >> 16) & 0xFFFF if lane < 2 else word & 0xFFFF
                val = half - 0x10000 if half & 0x8000 else half
            else:
                raise GoldenError(f"{plan.name}: unsupported load {m}")
            setreg(insn.rt, val, off)
        elif insn.kind == "store":
            base = reg(insn.rs, off)
            addr = u32(base + imm_signed(insn, off))
            data = reg(insn.rt, off)
            m = insn.mnemonic
            if m == "sw":
                base_a = addr & ~3
                for i in range(4):
                    mem_write_byte(base_a + i, (data >> (8 * (3 - i))) & 0xFF)
            elif m == "sb":
                mem_write_byte(addr, data & 0xFF)
            elif m == "sh":
                base_a = addr & ~3
                if addr & 2:
                    mem_write_byte(base_a + 2, (data >> 8) & 0xFF)
                    mem_write_byte(base_a + 3, data & 0xFF)
                else:
                    mem_write_byte(base_a + 0, (data >> 8) & 0xFF)
                    mem_write_byte(base_a + 1, data & 0xFF)
            else:
                raise GoldenError(f"{plan.name}: unsupported store {m}")
        elif insn.kind == "hilo_read":
            setreg(insn.rd, hi if insn.mnemonic == "mfhi" else lo, off)
        elif insn.kind == "hilo_write":
            if insn.mnemonic == "mthi":
                hi = u32(reg(insn.rs, off))
            else:
                lo = u32(reg(insn.rs, off))
        elif insn.kind == "hilo_mul":
            a = reg(insn.rs, off)
            b = reg(insn.rt, off)
            if insn.mnemonic == "mult":
                prod = (s32(a) * s32(b)) & 0xFFFFFFFFFFFFFFFF
            else:
                prod = (u32(a) * u32(b)) & 0xFFFFFFFFFFFFFFFF
            lo = prod & 0xFFFFFFFF
            hi = (prod >> 32) & 0xFFFFFFFF
        elif insn.kind == "hilo_div":
            a = reg(insn.rs, off)
            b = reg(insn.rt, off)
            if b == 0:
                lo = 0
                hi = 0
            elif insn.mnemonic == "div":
                sa, sb = s32(a), s32(b)
                q = abs(sa) // abs(sb)
                if (sa < 0) ^ (sb < 0):
                    q = -q
                r = sa - q * sb
                lo = u32(q)
                hi = u32(r)
            else:
                ua, ub = u32(a), u32(b)
                lo = ua // ub
                hi = ua % ub
        elif insn.kind in ("branch", "branch_regimm"):
            a = reg(insn.rs, off)
            b = reg(insn.rt, off)
            m = insn.mnemonic
            if m == "beq":
                taken = a == b
            elif m == "bne":
                taken = a != b
            elif m == "blez":
                taken = s32(a) <= 0
            elif m == "bgtz":
                taken = s32(a) > 0
            elif m in ("bltz", "bltzal"):
                taken = s32(a) < 0
            elif m in ("bgez", "bgezal"):
                taken = s32(a) >= 0
            else:
                raise GoldenError(f"{plan.name}: unsupported branch {m}")
            if m in ("bltzal", "bgezal"):
                # link register is constant physical $31 in supported patterns
                link_k = None
                for k in range(N):
                    sv = next(s for s in plan.sym_vars if s.key == f"r{k}")
                    if not sv.encoded and sv.const is not None and (sv.const & 0x1F) == 31:
                        link_k = k
                        break
                if link_k is None:
                    raise GoldenError(f"{plan.name}: cannot locate link $31")
                setreg(link_k, u32(pc + off + 8), off)
            target_rel = off + 4 + imm_signed(insn, off) * 4
            target_abs = u32(pc + target_rel)
            target_idx = offset_to_index.get(target_rel) if 0 <= target_rel < block_bytes else None
            pending = (taken, target_abs, idx, target_idx)
            did_branch = True
        elif insn.kind in ("jump_imm", "jump_imm_link"):
            target_abs = (
                ((pc + off + 4) & 0xF0000000) | ((insn.target << 2) & 0xFFFFFFFF)
            ) & 0xFFFFFFFF
            if insn.mnemonic == "jal":
                link_k = None
                for k in range(N):
                    sv = next(s for s in plan.sym_vars if s.key == f"r{k}")
                    if not sv.encoded and sv.const is not None and (sv.const & 0x1F) == 31:
                        link_k = k
                        break
                if link_k is None:
                    raise GoldenError(f"{plan.name}: cannot locate link $31")
                setreg(link_k, u32(pc + off + 8), off)
            pending = (True, target_abs, idx, None)
            did_branch = True
        elif insn.kind in ("jump_reg", "jump_reg_link"):
            target_abs = u32(reg(insn.rs, off))
            if insn.mnemonic == "jalr":
                setreg(insn.rd, u32(pc + off + 8), off)
            pending = (True, target_abs, idx, None)
            did_branch = True
        else:
            raise GoldenError(f"{plan.name}: unsupported instruction {insn.mnemonic}")

        if did_branch:
            if idx + 1 < len(plan.decoded):
                idx += 1  # execute delay slot; commit_pending on next loop bottom
            else:
                commit_pending()
        else:
            if pending is not None:
                commit_pending()
            else:
                idx += 1

    if next_pc is None:
        # Normal fallthrough to the instruction after the replaced block.
        next_pc = u32(pc + block_bytes)

    writes: Dict[int, int] = {}
    for k in plan.dirty_regs:
        phys = syms[f"r{k}"] & 0x1F
        if phys == 0:
            continue
        writes[phys] = u32(temps[k])
    return GoldenResult(
        writes=writes,
        memory=mem,
        next_pc=next_pc,
        pcnext=pcnext,
        steps=steps,
        hi=hi,
        lo=lo,
    )
