import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "bbtools"))

from bbtools.bbw import (BbwError, BbwFile, Encoding, EncodingField,
                         parse_block_from_bytes, parse_encoding_line, parse_relation)


class BbwGoldenTests(unittest.TestCase):
    def setUp(self):
        self.path = ROOT / "tb" / "bbtools" / "patts.bbw"
        self.raw = self.path.read_bytes()
        self.bbw = BbwFile.from_bytes(self.raw)

    def test_golden_roundtrip_exact(self):
        self.assertEqual(self.bbw.newline, "\r\n")
        self.assertEqual(self.bbw.to_bytes(), self.raw)
        # parse again from serialized output
        again = BbwFile.from_bytes(self.bbw.to_bytes())
        self.assertEqual(again.to_bytes(), self.raw)

    def test_three_patterns(self):
        names = [p.name for p in self.bbw.patterns]
        self.assertEqual(names, ["return", "__ull_div", "R_DrawColumnLoop_c"])
        counts = [len(p.code_words) for p in self.bbw.patterns]
        self.assertEqual(counts, [3, 12, 11])
        self.assertEqual([p.arch for p in self.bbw.patterns], ["MIPSBE"] * 3)
        self.assertEqual(self.bbw.patterns[0].registers, [0, 29, 31])
        self.assertEqual(self.bbw.patterns[1].registers, [0, 9, 8, 11, 4, 5, 6])
        self.assertEqual(len(self.bbw.patterns[0].values), 2)
        self.assertEqual(len(self.bbw.patterns[1].values), 1)
        self.assertEqual(self.bbw.patterns[1].values[0].offset, 40)
        self.assertEqual(self.bbw.patterns[1].values[0].type, 11)
        self.assertEqual(self.bbw.patterns[1].values[0].value, 5)
        self.assertEqual(self.bbw.patterns[1].values_keyword, "valuess")
        self.assertEqual(self.bbw.patterns[2].values_keyword, None)
        self.assertEqual(self.bbw.patterns[0].trailing_blanks, 1)
        self.assertEqual(self.bbw.patterns[1].trailing_blanks, 2)
        for p in self.bbw.patterns:
            self.assertEqual(p.validate(), [])

    def test_code_words_are_byteswapped(self):
        p = self.bbw.patterns[0]
        # [code] 1000228c -> big-endian MIPS 8c220010
        self.assertEqual(p.code_words[0], 0x1000228C)
        self.assertEqual(p.code_words[1], 0x08004000)
        self.assertEqual(p.resolved_words(), [
            0x8FBF0010,  # lw r31,0x10(r29)
            0x03E00008,  # jr r31
            0x27BD0018,  # addiu r29,r29,0x18
        ])
        # __ull_div first word resolves symbolic r1 -> r9
        q = self.bbw.patterns[1]
        self.assertEqual(q.resolved_words()[0], 0x00094840)
        # R_DrawColumnLoop sra r2,r1,16 with r1->7, r2->2
        r = self.bbw.patterns[2]
        self.assertEqual(r.resolved_words()[0], 0x00071403)

    def test_extension_encoding(self):
        p = self.bbw.patterns[0]
        self.assertEqual(p.extension_word(), 0x7FBF0018)
        self.assertEqual(self.bbw.patterns[1].extension_word(), 0x78880005)
        self.assertEqual(self.bbw.patterns[2].extension_word(), 0x75434240)
        enc = p.encoding
        self.assertEqual(enc.precond_raw, "v1=v0+8")
        self.assertEqual(len(enc.fields), 4)
        self.assertEqual(enc.fields[0].kind, "c")
        self.assertEqual(enc.fields[0].const_bits, "011111")
        self.assertEqual(enc.fields[1].kind, "r")
        self.assertEqual(enc.fields[1].index, 1)

    def test_precondition_validation(self):
        p = self.bbw.patterns[0]
        p.registers[1] = 30  # breaks r? / value relation still values hold
        # v1=v0+8 relies on values only; break values instead
        p.values[1].value = 0x19
        errs = p.validate()
        self.assertTrue(any("precondition failed" in e for e in errs))
        q = self.bbw.patterns[1]
        q.registers[1] = 10  # r1=r2+1 should fail (r2=8)
        self.assertTrue(any("precondition failed" in e for e in q.validate()))
        with self.assertRaises(BbwError):
            q.extension_word()

    def test_pattern_matching(self):
        p = self.bbw.patterns[0]
        code = p.code_bytes()
        self.assertEqual(len(code), 12)
        self.assertTrue(p.matches_code(code))
        self.assertFalse(p.matches_code(b"\x00" * 12))
        self.assertFalse(self.bbw.patterns[1].matches_code(code))

    def test_skeleton_from_block_matches(self):
        p = self.bbw.patterns[0]
        sk = parse_block_from_bytes("skel", p.code_bytes(), 0x80000000)
        self.assertEqual(sk.registers, [0, 29, 31])
        self.assertTrue(sk.matches_code(p.code_bytes()))
        # generated skeleton serializes to valid BBW text
        f = BbwFile([sk], newline="\r\n")
        reparsed = BbwFile.from_bytes(f.to_bytes())
        self.assertTrue(reparsed.patterns[0].matches_code(p.code_bytes()))
        self.assertIn("blk", parse_block_from_bytes("blk_0", p.code_bytes()).name)

    def test_syntax_errors(self):
        with self.assertRaises(BbwError):
            parse_encoding_line("b40.4:c0000")
        with self.assertRaises(BbwError):
            parse_relation("r1%r2")
        with self.assertRaises(BbwError):
            BbwFile.from_bytes(b"MIPSBE\r\n")

    def test_first_use_register_ordering_all_patterns(self):
        # Original bbmatch -c ordering: first-use scan rs,rt,rd starting with 0.
        for p in self.bbw.patterns:
            sk = parse_block_from_bytes("skel", p.code_bytes(), 0x80000000)
            self.assertEqual(sk.registers, p.registers, p.name)
            self.assertEqual(sk.code_words, p.code_words, p.name)
            self.assertTrue(sk.matches_code(p.code_bytes()), p.name)
        # Regression: R_DrawColumnLoop is not sorted lexicographically.
        r = self.bbw.patterns[2]
        self.assertEqual(r.registers, [0, 7, 2, 6, 5, 10, 3, 4, 8, 9])

    def test_structural_matching_changed_registers_and_values(self):
        p = self.bbw.patterns[0]
        # lw r5,0x20(r4); jr r5; addiu r4,r4,0x28
        words = [0x8C850020, 0x00A00008, 0x24840028]
        b = p.match_words(words)
        self.assertIsNotNone(b)
        self.assertEqual(b.registers, [0, 4, 5])
        self.assertEqual([v.value for v in b.values], [0x20, 0x28])
        self.assertEqual(b.encode_extension(),
                         (0x1F << 26) | (4 << 21) | (5 << 16) | 0x28)
        # Original registers, changed values linked by v1 = v0 + 8.
        words2 = [0x8FBF0020, 0x03E00008, 0x27BD0028]
        b2 = p.match_words(words2)
        self.assertIsNotNone(b2)
        self.assertEqual(b2.encode_extension(), 0x7FBF0028)
        # Equivalent original pattern still encodes its own table.
        self.assertEqual(p.extension_word(), 0x7FBF0018)

    def test_structural_matching_ull_div_changed(self):
        q = self.bbw.patterns[1]
        from bbtools.mips import remap_registers
        # New register table still satisfies r1=r2+1, r5=r4+1, r6=r5+1;
        # unencoded/unlinked r3 stays fixed to 11.
        cand_regs = [0, 10, 9, 11, 15, 16, 17]
        words = [remap_registers(w, lambda i: cand_regs[i])
                 for w in q.symbolic_words()]
        # Dynamic value v0 at byte offset 40 (branch immediate) changes 5 -> 7.
        words[10] = (words[10] & 0xFFFF0000) | 7
        b = q.match_words(words)
        self.assertIsNotNone(b)
        self.assertEqual(b.registers, cand_regs)
        self.assertEqual(b.values[0].value, 7)
        self.assertEqual(b.encode_extension(),
                         (0x1E << 26) | (15 << 21) | (9 << 16) | 7)

    def test_structural_matching_failures(self):
        p = self.bbw.patterns[0]
        # Violated value precondition v1 = v0 + 8.
        self.assertIsNone(p.match_words([0x8FBF0020, 0x03E00008, 0x27BD0030]))
        # Unencoded/unlinked immediate must match exactly (R_Draw has no values).
        r = self.bbw.patterns[2]
        rw = list(r.resolved_words())
        self.assertIsNotNone(r.match_words(rw))
        rw[0] ^= 0x00000001  # change non-value immediate/shamt bits
        self.assertIsNone(r.match_words(rw))
        # __ull_div fixed register r3 must remain 11.
        q = self.bbw.patterns[1]
        from bbtools.mips import remap_registers
        bad_regs = [0, 10, 9, 12, 15, 16, 17]
        bad = [remap_registers(w, lambda i: bad_regs[i])
               for w in q.symbolic_words()]
        bad[10] = (bad[10] & 0xFFFF0000) | 7
        self.assertIsNone(q.match_words(bad))
        # Violated register precondition r6 = r5 + 1.
        bad_regs2 = [0, 10, 9, 11, 15, 16, 18]
        bad2 = [remap_registers(w, lambda i: bad_regs2[i])
                for w in q.symbolic_words()]
        bad2[10] = (bad2[10] & 0xFFFF0000) | 7
        self.assertIsNone(q.match_words(bad2))

    def test_dynamic_rewrite_candidate_extension(self):
        from bbtools.rewrite import match_block_code, rewritten_block
        p = self.bbw.patterns[0]
        words = [0x8FBF0020, 0x03E00008, 0x27BD0028]
        code = b"".join(w.to_bytes(4, "big") for w in words)
        m = match_block_code([p], code)
        self.assertIsNotNone(m)
        pat, new = m
        self.assertIs(pat, p)
        self.assertEqual(int.from_bytes(new[:4], "big"), 0x7FBF0028)
        self.assertEqual(new[4:], b"\x00" * 8)
        # Binding-based rewritten_block matches match_block_code result.
        b = p.match_words(words)
        self.assertEqual(rewritten_block(p, b), new)


if __name__ == "__main__":
    unittest.main()
