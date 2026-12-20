"""MIPS-I subset decoder used by m2v-ng.

The decoder is intentionally independent of any external disassembler.  It
decodes the standard MIPS-I instruction layout used by BBW patterns after the
BBW word byte-swap is undone.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class DecodedInsn:
    word: int
    op: int
    rs: int
    rt: int
    rd: int
    sa: int
    funct: int
    imm: int
    target: int
    mnemonic: str
    kind: str  # alu, shift, load, store, branch, jump, regimm, hilo, unsupported

    @property
    def imm_signed(self) -> int:
        v = self.imm & 0xFFFF
        return v - 0x10000 if v & 0x8000 else v

    @property
    def branch_rel_bytes(self) -> int:
        return self.imm_signed * 4


_R_FUNCTS = {
    0x00: ("sll", "shift_imm"),
    0x02: ("srl", "shift_imm"),
    0x03: ("sra", "shift_imm"),
    0x04: ("sllv", "shift_var"),
    0x06: ("srlv", "shift_var"),
    0x07: ("srav", "shift_var"),
    0x08: ("jr", "jump_reg"),
    0x09: ("jalr", "jump_reg_link"),
    0x0C: ("syscall", "unsupported"),
    0x0D: ("break", "unsupported"),
    0x10: ("mfhi", "hilo_read"),
    0x11: ("mthi", "hilo_write"),
    0x12: ("mflo", "hilo_read"),
    0x13: ("mtlo", "hilo_write"),
    0x18: ("mult", "hilo_mul"),
    0x19: ("multu", "hilo_mul"),
    0x1A: ("div", "hilo_div"),
    0x1B: ("divu", "hilo_div"),
    0x20: ("add", "alu"),
    0x21: ("addu", "alu"),
    0x22: ("sub", "alu"),
    0x23: ("subu", "alu"),
    0x24: ("and", "alu"),
    0x25: ("or", "alu"),
    0x26: ("xor", "alu"),
    0x27: ("nor", "alu"),
    0x2A: ("slt", "alu"),
    0x2B: ("sltu", "alu"),
}

_I_KINDS = {
    0x04: ("beq", "branch"),
    0x05: ("bne", "branch"),
    0x06: ("blez", "branch"),
    0x07: ("bgtz", "branch"),
    0x08: ("addi", "alu_imm"),
    0x09: ("addiu", "alu_imm"),
    0x0A: ("slti", "alu_imm"),
    0x0B: ("sltiu", "alu_imm"),
    0x0C: ("andi", "alu_imm"),
    0x0D: ("ori", "alu_imm"),
    0x0E: ("xori", "alu_imm"),
    0x0F: ("lui", "alu_imm"),
    0x20: ("lb", "load"),
    0x21: ("lh", "load"),
    0x22: ("lwl", "unsupported"),
    0x23: ("lw", "load"),
    0x24: ("lbu", "load"),
    0x25: ("lhu", "load"),
    0x26: ("lwr", "unsupported"),
    0x28: ("sb", "store"),
    0x29: ("sh", "store"),
    0x2A: ("swl", "unsupported"),
    0x2B: ("sw", "store"),
    0x2E: ("swr", "unsupported"),
}

_REGIMM = {
    0x00: ("bltz", False),
    0x01: ("bgez", False),
    0x10: ("bltzal", True),
    0x11: ("bgezal", True),
}


def decode(word: int) -> DecodedInsn:
    word &= 0xFFFFFFFF
    op = (word >> 26) & 0x3F
    rs = (word >> 21) & 0x1F
    rt = (word >> 16) & 0x1F
    rd = (word >> 11) & 0x1F
    sa = (word >> 6) & 0x1F
    funct = word & 0x3F
    imm = word & 0xFFFF
    target = word & 0x03FFFFFF

    if op == 0x00:
        if funct in _R_FUNCTS:
            name, kind = _R_FUNCTS[funct]
        else:
            name, kind = f"special_{funct:02x}", "unsupported"
    elif op == 0x01:
        if rt in _REGIMM:
            name, _link = _REGIMM[rt]
            kind = "branch_regimm"
        else:
            name, kind = f"regimm_{rt:02x}", "unsupported"
    elif op == 0x02:
        name, kind = "j", "jump_imm"
    elif op == 0x03:
        name, kind = "jal", "jump_imm_link"
    elif op == 0x1C:
        name, kind = "special2", "unsupported"
    elif op == 0x1F:
        name, kind = "special3", "unsupported"
    elif op in _I_KINDS:
        name, kind = _I_KINDS[op]
    else:
        name, kind = f"op_{op:02x}", "unsupported"
    return DecodedInsn(word, op, rs, rt, rd, sa, funct, imm, target, name, kind)


def disassemble_word(word: int) -> str:
    d = decode(word)
    if d.kind in ("unsupported",):
        return f".word 0x{d.word:08x}          # unsupported {d.mnemonic}"
    if d.kind in ("branch", "branch_regimm"):
        return f"{d.mnemonic} r{d.rs},r{d.rt},0x{d.branch_rel_bytes:x}"
    if d.kind.startswith("jump_imm"):
        return f"{d.mnemonic} 0x{d.target << 2:x}"
    if d.kind == "jump_reg":
        return f"jr r{d.rs}"
    if d.kind == "jump_reg_link":
        return f"jalr r{d.rd},r{d.rs}"
    if d.kind == "load":
        return f"{d.mnemonic} r{d.rt},0x{d.imm:x}(r{d.rs})"
    if d.kind == "store":
        return f"{d.mnemonic} r{d.rt},0x{d.imm:x}(r{d.rs})"
    if d.kind == "shift_imm":
        return f"{d.mnemonic} r{d.rd},r{d.rt},0x{d.sa:x}"
    if d.kind == "shift_var":
        return f"{d.mnemonic} r{d.rd},r{d.rt},r{d.rs}"
    if d.kind == "alu":
        return f"{d.mnemonic} r{d.rd},r{d.rs},r{d.rt}"
    if d.kind == "alu_imm":
        return f"{d.mnemonic} r{d.rt},r{d.rs},0x{d.imm:x}"
    if d.kind == "hilo_read":
        return f"{d.mnemonic} r{d.rd}"
    if d.kind in ("hilo_write", "hilo_mul", "hilo_div"):
        return f"{d.mnemonic} r{d.rs},r{d.rt}"
    return d.mnemonic
