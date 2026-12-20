"""MIPS-I (big endian) instruction decoding, disassembly and bit helpers.

The eMIPS baseline is MIPS-I / R3000, big endian.  This module intentionally
only depends on the Python standard library and covers the instructions that
occur in the eMIPS test binaries (tb/*.bin, tb/t*, tb/bbtools/patts.bbw), plus
the rest of the common MIPS-I integer instruction set.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Sequence, Tuple

MASK32 = 0xFFFFFFFF

# Register ABI names (used as a secondary helper only; disassembly uses rN so
# it matches the BBW sample files).
REG_NAMES = [
    "zero", "at", "v0", "v1", "a0", "a1", "a2", "a3",
    "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7",
    "s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7",
    "t8", "t9", "k0", "k1", "gp", "sp", "fp", "ra",
]

R_FUNCTS = {
    0x00: ("sll", "shift"),
    0x02: ("srl", "shift"),
    0x03: ("sra", "shift"),
    0x04: ("sllv", "shiftv"),
    0x06: ("srlv", "shiftv"),
    0x07: ("srav", "shiftv"),
    0x08: ("jr", "jr"),
    0x09: ("jalr", "jalr"),
    0x0C: ("syscall", "syscall"),
    0x0D: ("break", "break"),
    0x0F: ("sync", "sync"),
    0x10: ("mfhi", "rd"),
    0x11: ("mthi", "rs"),
    0x12: ("mflo", "rd"),
    0x13: ("mtlo", "rs"),
    0x18: ("mult", "rsrt"),
    0x19: ("multu", "rsrt"),
    0x1A: ("div", "rsrt"),
    0x1B: ("divu", "rsrt"),
    0x20: ("add", "rd_rs_rt"),
    0x21: ("addu", "rd_rs_rt"),
    0x22: ("sub", "rd_rs_rt"),
    0x23: ("subu", "rd_rs_rt"),
    0x24: ("and", "rd_rs_rt"),
    0x25: ("or", "rd_rs_rt"),
    0x26: ("xor", "rd_rs_rt"),
    0x27: ("nor", "rd_rs_rt"),
    0x2A: ("slt", "rd_rs_rt"),
    0x2B: ("sltu", "rd_rs_rt"),
    0x30: ("tge", "rsrt"),
    0x31: ("tgeu", "rsrt"),
    0x32: ("tlt", "rsrt"),
    0x33: ("tltu", "rsrt"),
    0x34: ("teq", "rsrt"),
    0x36: ("tne", "rsrt"),
}

I_OPCODES = {
    0x01: "regimm",
    0x02: "j",
    0x03: "jal",
    0x04: "beq",
    0x05: "bne",
    0x06: "blez",
    0x07: "bgtz",
    0x08: "addi",
    0x09: "addiu",
    0x0A: "slti",
    0x0B: "sltiu",
    0x0C: "andi",
    0x0D: "ori",
    0x0E: "xori",
    0x0F: "lui",
    0x20: "lb",
    0x21: "lh",
    0x22: "lwl",
    0x23: "lw",
    0x24: "lbu",
    0x25: "lhu",
    0x26: "lwr",
    0x28: "sb",
    0x29: "sh",
    0x2A: "swl",
    0x2B: "sw",
    0x2C: "sdl",
    0x2D: "sdr",
    0x2E: "swr",
    0x2F: "cache",
    0x30: "ll",
    0x31: "lwc1",
    0x32: "lwc2",
    0x33: "pref",
    0x38: "sc",
    0x39: "swc1",
    0x3A: "swc2",
    0x3B: "swc3",
}

REG_IMM_OPCODES = {0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E}
LOADS = {0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x30, 0x31, 0x32}
STORES = {0x28, 0x29, 0x2A, 0x2B, 0x2C, 0x2D, 0x2E, 0x38, 0x39, 0x3A, 0x3B}
BRANCH_OPS = {0x01, 0x04, 0x05, 0x06, 0x07}
JUMP_OPS = {0x02, 0x03}
REG_I_OPS = {0x04, 0x05} | REG_IMM_OPCODES | LOADS | STORES

REGIMM_NAMES = {
    0x00: "bltz", 0x01: "bgez", 0x02: "bltzl", 0x03: "bgezl",
    0x08: "tgei", 0x09: "tgeiu", 0x0A: "tlti", 0x0B: "tltiu",
    0x0C: "teqi", 0x0E: "tnei",
    0x10: "bltzal", 0x11: "bgezal", 0x12: "bltzall", 0x13: "bgezall",
}


def swap32(word: int) -> int:
    """Byte-swap a 32-bit word (the BBW [code] representation is LE-int)."""
    word &= MASK32
    return ((word & 0xFF) << 24) | ((word & 0xFF00) << 8) | \
           ((word >> 8) & 0xFF00) | ((word >> 24) & 0xFF)


def u32(data: bytes, offset: int = 0, endian: str = "big") -> int:
    return int.from_bytes(data[offset:offset + 4], endian)


def pack_words(words: Iterable[int], endian: str = "big") -> bytes:
    return b"".join(int(w & MASK32).to_bytes(4, endian) for w in words)


def sign_extend(value: int, bits: int) -> int:
    sign = 1 << (bits - 1)
    return (value & (sign - 1)) - (value & sign)


@dataclass(frozen=True)
class Decoded:
    word: int
    opcode: int
    rs: int
    rt: int
    rd: int
    shamt: int
    funct: int
    imm: int
    simm: int
    mnemonic: str
    operands: str
    kind: str  # r, i, j, branch, jump, jr, syscall, unknown
    branch_target: int | None = None
    dest_reg: int | None = None
    uses_delay_slot: bool = False

    def text(self) -> str:
        return f"{self.mnemonic}\t{self.operands}" if self.operands else self.mnemonic


def _reg(n: int) -> str:
    return f"r{n & 31}"


def decode(word: int, pc: int = 0) -> Decoded:
    word &= MASK32
    op = (word >> 26) & 0x3F
    rs = (word >> 21) & 0x1F
    rt = (word >> 16) & 0x1F
    rd = (word >> 11) & 0x1F
    shamt = (word >> 6) & 0x1F
    funct = word & 0x3F
    imm = word & 0xFFFF
    simm = sign_extend(imm, 16)

    def mk(mnem, ops, kind, target=None, dest=None, delay=False):
        return Decoded(word, op, rs, rt, rd, shamt, funct, imm, simm,
                       mnem, ops, kind, target, dest, delay)

    if op == 0:
        if word == 0:
            return mk("nop", "", "r")
        if funct not in R_FUNCTS:
            return mk(".word", f"0x{word:08x}", "unknown")
        mnem, fmt = R_FUNCTS[funct]
        target = None
        delay = False
        dest = None
        kind = "r"
        if fmt == "shift":
            ops = f"{_reg(rd)},{_reg(rt)},{shamt}"
            dest = rd
        elif fmt == "shiftv":
            ops = f"{_reg(rd)},{_reg(rt)},{_reg(rs)}"
            dest = rd
        elif fmt == "jr":
            ops = _reg(rs)
            kind = "jr"
            delay = True
            target = None
        elif fmt == "jalr":
            if rd:
                ops = f"{_reg(rd)},{_reg(rs)}"
            else:
                ops = _reg(rs)
            kind = "jr"
            delay = True
            dest = rd if rd else 31
        elif fmt == "syscall" or fmt == "break":
            ops = f"0x{(word >> 6) & 0xFFFFF:x}" if ((word >> 6) & 0xFFFFF) else ""
            kind = fmt
        elif fmt == "sync":
            ops = f"0x{shamt:x}" if shamt else ""
            kind = "r"
        elif fmt == "rd":
            ops = _reg(rd)
            dest = rd
        elif fmt == "rs":
            ops = _reg(rs)
        elif fmt == "rsrt":
            ops = f"{_reg(rs)},{_reg(rt)}"
        else:  # rd_rs_rt
            ops = f"{_reg(rd)},{_reg(rs)},{_reg(rt)}"
            dest = rd
        d = mk(mnem, ops, "r" if kind == "r" and not delay else kind,
               target=target, dest=dest, delay=delay)
        return d

    if op == 0x1C:  # SPECIAL2
        special2 = {
            0x02: "mul", 0x00: "madd", 0x01: "maddu", 0x04: "msub",
            0x05: "msubu", 0x20: "clz", 0x21: "clo",
        }
        mnem = special2.get(funct, ".word")
        if mnem == ".word":
            return mk(".word", f"0x{word:08x}", "unknown")
        if mnem in ("clz", "clo"):
            return mk(mnem, f"{_reg(rd)},{_reg(rs)}", "r", dest=rd)
        if mnem == "mul":
            return mk(mnem, f"{_reg(rd)},{_reg(rs)},{_reg(rt)}", "r", dest=rd)
        return mk(mnem, f"{_reg(rs)},{_reg(rt)}", "r")

    if op in (0x1D, 0x1E, 0x1F):
        # eMIPS extension opcode space / SPECIAL3.  Keep it visible as ext.
        return mk("ext", f"0x{word:08x}", "unknown")

    if op == 0x1F:
        return mk(".word", f"0x{word:08x}", "unknown")

    if op in (0x02, 0x03):
        index = word & 0x03FFFFFF
        target = ((pc + 4) & 0xF0000000) | (index << 2)
        mnem = I_OPCODES[op]
        return mk(mnem, f"0x{target:08x}", "jump", target=target, delay=True)

    if op == 0x01:
        sub = rt
        mnem = REGIMM_NAMES.get(sub, ".word")
        if mnem == ".word":
            return mk(".word", f"0x{word:08x}", "unknown")
        target = (pc + 4 + simm * 4) & MASK32
        if mnem.startswith("b"):
            return mk(mnem, f"{_reg(rs)},{target:x}", "branch",
                      target=target, delay=True)
        return mk(mnem, f"{_reg(rs)},{simm}", "i")

    if op in (0x04, 0x05):
        target = (pc + 4 + simm * 4) & MASK32
        return mk(I_OPCODES[op], f"{_reg(rs)},{_reg(rt)},{target:x}",
                  "branch", target=target, delay=True)

    if op in (0x06, 0x07):
        target = (pc + 4 + simm * 4) & MASK32
        return mk(I_OPCODES[op], f"{_reg(rs)},{target:x}", "branch",
                  target=target, delay=True)

    if op == 0x0F:  # lui
        return mk("lui", f"{_reg(rt)},0x{imm:x}", "i", dest=rt)

    if op in REG_IMM_OPCODES:
        mnem = I_OPCODES[op]
        if op in (0x0C, 0x0D, 0x0E):  # unsigned logical immediates
            immtext = f"0x{imm:x}"
        else:
            immtext = f"0x{imm:x}" if simm >= 0 else f"-0x{-simm:x}"
        return mk(mnem, f"{_reg(rt)},{_reg(rs)},{immtext}", "i", dest=rt)

    if op in LOADS or op in STORES or op in (0x2F, 0x33):
        mnem = I_OPCODES.get(op, "op")
        dest = rt if op in LOADS else None
        return mk(mnem, f"{_reg(rt)},{imm:x}({_reg(rs)})", "i", dest=dest)

    if op in (0x10, 0x11, 0x12, 0x13):
        cop = {0x10: "cop0", 0x11: "cop1", 0x12: "cop2", 0x13: "cop3"}[op]
        return mk(cop, f"0x{word:08x}", "unknown")

    if op == 0x1F:
        return mk(".word", f"0x{word:08x}", "unknown")

    return mk(".word", f"0x{word:08x}", "unknown")


def disassemble_word(word: int, pc: int = 0) -> str:
    return decode(word, pc).text()


def disassemble_bytes(data: bytes, base_addr: int = 0) -> List[str]:
    lines = []
    for off in range(0, len(data) - (len(data) % 4), 4):
        w = u32(data, off)
        lines.append(disassemble_word(w, base_addr + off))
    return lines


def register_field_shifts(word: int) -> Sequence[int]:
    """Return bit shifts of fields that hold MIPS register numbers."""
    op = (word >> 26) & 0x3F
    if op == 0:
        return (21, 16, 11)  # rs, rt, rd
    if op == 1:
        return (21,)
    if op in (2, 3):
        return ()
    if op in (4, 5):
        return (21, 16)
    if op in (6, 7):
        return (21,)
    if op == 0x0F:
        return (16,)
    if op in LOADS or op in STORES:
        return (21, 16)
    if op in REG_IMM_OPCODES:
        return (21, 16)
    if op == 0x1C:
        return (11, 21, 16)
    # conservative default for coprocessor / unknown instructions
    return ()


def remap_registers(word: int, fn) -> int:
    """Rewrite register-number fields using fn(regno) -> new_regno."""
    out = word & MASK32
    for shift in register_field_shifts(word):
        old = (word >> shift) & 0x1F
        new = int(fn(old)) & 0x1F
        out = (out & ~(0x1F << shift)) | (new << shift)
    return out


def instruction_registers(word: int) -> List[int]:
    """Return the register numbers referenced by an instruction."""
    return [(word >> s) & 0x1F for s in register_field_shifts(word)]


def decode_block(words: Sequence[int], base_addr: int = 0) -> List[Decoded]:
    return [decode(w, (base_addr + 4 * i) & MASK32)
            for i, w in enumerate(words)]
