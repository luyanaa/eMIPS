import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "bbtools"))

from bbtools.bbs import (BLOCK_SIZE, HEADER_SIZE, MAGIC, VERSION, BbsBlock,
                         BbsError, BbsFile, block_from_code, concat, make_hash,
                         merge, uniq)


class BbsFormatTests(unittest.TestCase):
    def make_bbs(self):
        code1 = bytes.fromhex("8fbf001003e0000827bd0018")
        code2 = bytes.fromhex("0009484000000000")
        blocks = [
            block_from_code(0x80000000, code1, base=0x80000000, srep=2, drep=9),
            BbsBlock(offset=0x20, size=len(code2), hash=make_hash(code2),
                     srep=1, drep=0, laddr=0x80000000, code=code2),
        ]
        return BbsFile(blocks, "MIPSBE", b'{"arch":"MIPSBE"}')

    def test_hash_is_md5_words(self):
        code = b"\x8c\x22\x00\x10"
        d = hashlib.md5(code).digest()
        expected = tuple(int.from_bytes(d[i:i + 4], "big") for i in range(0, 16, 4))
        self.assertEqual(make_hash(code), expected)

    def test_header_and_roundtrip(self):
        bbs = self.make_bbs()
        data = bbs.to_bytes()
        self.assertEqual(data[:8], MAGIC)
        self.assertEqual(len(data) >= HEADER_SIZE + 2 * BLOCK_SIZE, True)
        loaded = BbsFile.from_bytes(data)
        self.assertEqual(loaded.arch, "MIPSBE")
        self.assertEqual(loaded.metadata, bbs.metadata)
        self.assertEqual(len(loaded.blocks), 2)
        for a, b in zip(bbs.blocks, loaded.blocks):
            self.assertEqual(a.offset, b.offset)
            self.assertEqual(a.size, b.size)
            self.assertEqual(a.hash, b.hash)
            self.assertEqual(a.srep, b.srep)
            self.assertEqual(a.drep, b.drep)
            self.assertEqual(a.laddr, b.laddr)
            self.assertEqual(a.code, b.code)
            self.assertEqual(a.address, b.address)
        # deterministic and byte-identical round-trip
        self.assertEqual(loaded.to_bytes(), data)
        loaded.save  # noqa

    def test_no_code_roundtrip(self):
        b = BbsBlock(offset=4, size=8, hash=make_hash(b"abcd1234"),
                     srep=1, drep=3, laddr=0x80000000, code=b"")
        f = BbsFile([b], "MIPSBE", b"meta")
        g = BbsFile.from_bytes(f.to_bytes())
        self.assertEqual(g.blocks[0].code, b"")
        self.assertEqual(g.metadata, b"meta")
        self.assertEqual(g.to_bytes(), f.to_bytes())

    def test_corrupt_rejected(self):
        data = bytearray(self.make_bbs().to_bytes())
        data[0] = ord("X")
        with self.assertRaises(BbsError):
            BbsFile.from_bytes(bytes(data))
        data2 = bytearray(self.make_bbs().to_bytes())
        # truncate
        with self.assertRaises(BbsError):
            BbsFile.from_bytes(bytes(data2[:-5]))

    def test_sort_select_merge_uniq_concat(self):
        bbs = self.make_bbs()
        s = bbs.sorted("size")
        self.assertEqual([b.size for b in s.blocks], sorted(b.size for b in bbs.blocks))
        d = bbs.sorted("dynamic", reverse=True)
        self.assertEqual(d.blocks[0].drep, 9)
        sel = bbs.select(lambda b: b.size > 8)
        self.assertEqual(len(sel.blocks), 1)
        self.assertEqual(sel.blocks[0].size, 12)
        cat = concat(bbs, bbs)
        self.assertEqual(len(cat.blocks), 4)
        merged = merge(bbs, bbs)
        self.assertEqual(len(merged.blocks), 2)
        self.assertEqual(merged.blocks[0].srep, 4)
        self.assertEqual(merged.blocks[0].drep, 18)
        u = uniq(cat)
        self.assertEqual(len(u.blocks), 2)
        # metadata preserved
        self.assertEqual(merged.metadata, bbs.metadata)


if __name__ == "__main__":
    unittest.main()
