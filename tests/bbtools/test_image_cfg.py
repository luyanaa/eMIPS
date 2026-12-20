import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "bbtools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bbtools.cfg import discover_blocks, discover_raw
from bbtools.image import Image, ImageError
from bbtools.mips import decode, disassemble_word, swap32
from mm_fixtures import mmchain_image


class ImageCfgTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.elf, cls.raw = mmchain_image("t1")

    def test_t1_elf_loading(self):
        img = Image.load(str(self.elf))
        self.assertTrue(img.is_elf)
        self.assertEqual(img.architecture, "MIPSBE")
        self.assertEqual(img.base, 0x80000000)
        self.assertEqual(img.entry, 0x80000000)
        self.assertEqual(len(img.segments), 1)
        sec = {s.name: s for s in img.sections}
        self.assertEqual(sec[".text"].addr, 0x80000000)
        self.assertEqual(sec[".text"].size, 0x50)
        self.assertEqual(sec[".data"].addr, 0x80000050)
        self.assertEqual(sec[".data"].size, 0x18)
        names = {s.name for s in img.symbols}
        self.assertIn("start", names)
        # first instruction
        self.assertEqual(img.read(0x80000000, 4), bytes.fromhex("8c10004c"))
        # code ranges come from .text, not .data
        self.assertEqual(
            img.code_ranges(),
            [(0x80000000, sec[".text"].size, sec[".text"].offset)],
        )
        # to_bytes without patch preserves file
        self.assertEqual(img.to_bytes(), self.elf.read_bytes())

    def test_t1_block_discovery(self):
        img = Image.load(str(self.elf))
        cfg = discover_blocks(img)
        self.assertEqual(len(cfg.blocks), 2)
        blk = cfg.blocks[0]
        self.assertEqual(blk.addr, 0x80000000)
        self.assertEqual(blk.size, 0x4C)
        self.assertEqual(len(blk.words), 19)
        self.assertEqual(blk.words[0], 0x8C10004C)
        self.assertEqual(blk.words[-2], 0x1000FFEE)
        self.assertEqual(blk.words[-1], 0)
        ins = decode(blk.words[0], blk.addr)
        self.assertEqual(ins.mnemonic, "lw")
        self.assertEqual((ins.rt, ins.rs, ins.simm), (16, 0, 0x4C))
        br = decode(blk.words[-2], blk.addr + 0x44)
        self.assertEqual(br.kind, "branch")
        self.assertEqual(br.branch_target, 0x80000000)
        self.assertTrue(br.uses_delay_slot)
        self.assertEqual(cfg.blocks[1].addr, 0x8000004C)

    def test_elf_relocate_base(self):
        img = Image.load(str(self.elf), base=0x4000)
        self.assertEqual(img.base, 0x4000)
        self.assertEqual(img.entry, 0x4000)
        sec = {s.name: s for s in img.sections}
        self.assertEqual(sec[".text"].addr, 0x4000)
        self.assertEqual(img.code_ranges()[0][0], 0x4000)
        cfg = discover_blocks(img)
        self.assertEqual(cfg.blocks[0].addr, 0x4000)
        self.assertLess(cfg.blocks[0].addr - img.base, 0x1000)

    def test_raw_binary_mapping(self):
        data = self.raw.read_bytes()
        img = Image.load(str(self.raw))
        self.assertFalse(img.is_elf)
        self.assertEqual(img.base, 0x80000000)
        self.assertEqual(img.read(0x80000000, 4), data[:4])
        self.assertEqual(img.to_bytes(), data)
        cfg = discover_blocks(img)
        self.assertGreaterEqual(len(cfg.blocks), 1)
        self.assertEqual(cfg.blocks[0].addr, 0x80000000)

    def test_delay_slot_blocks(self):
        # 0x0 addiu r1,r1,1
        # 0x4 beq r0,r0,+2 -> target 0x10
        # 0x8 nop (delay slot)
        # 0xc addiu r2,r2,1
        # 0x10 jr r31
        # 0x14 nop (delay slot)
        words = [0x24210001, 0x10000002, 0x00000000, 0x24420001,
                 0x03E00008, 0x00000000]
        data = b"".join(w.to_bytes(4, "big") for w in words)
        cfg = discover_raw(data, base=0x80000000)
        blocks = {b.addr: b for b in cfg.blocks}
        self.assertIn(0x80000000, blocks)
        self.assertIn(0x8000000C, blocks)
        self.assertIn(0x80000010, blocks)
        # branch block includes delay slot
        self.assertEqual(blocks[0x80000000].size, 12)
        self.assertEqual(blocks[0x80000000].words, words[:3])
        self.assertEqual(blocks[0x8000000C].words, [words[3]])
        # jr block includes delay slot
        self.assertEqual(blocks[0x80000010].words, words[4:])
        succ = blocks[0x80000000].successors()
        self.assertIn(0x8000000C, succ)
        self.assertIn(0x80000010, succ)

    def test_disassembler_common_instructions(self):
        cases = {
            0x00114821: ("addu", "r9,r0,r17"),
            0x24210018: ("addiu", "r1,r1,0x18"),
            0x8C220010: ("lw", "r2,10(r1)"),
            0x08000003: ("j", "0x0000000c"),
            0x03E00008: ("jr", "r31"),
            0x7FBF0018: ("ext", "0x7fbf0018"),
        }
        for word, (mnem, ops) in cases.items():
            d = decode(word, 0)
            self.assertEqual((d.mnemonic, d.operands), (mnem, ops), hex(word))
        self.assertEqual(swap32(0x1000228C), 0x8C220010)

    def test_bad_elf_rejected(self):
        with self.assertRaises(ImageError):
            Image.from_elf(b"\x7fELF" + b"\x00" * 60)


if __name__ == "__main__":
    unittest.main()
