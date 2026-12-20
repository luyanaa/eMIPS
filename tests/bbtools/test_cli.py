import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "bbtools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bbtools.bbs import BbsBlock, BbsFile, block_from_code, make_hash
from bbtools.bbw import (BbwFile, Encoding, EncodingField, parse_block_from_bytes)
from bbtools.cfg import discover_blocks
from bbtools.image import Image
from mm_fixtures import mmchain_image

TOOLS = ROOT / "tools" / "bbtools"


def run_tool(tool, args, cwd=ROOT):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(TOOLS) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run([sys.executable, "-m", "bbtools", tool] + [str(a) for a in args],
                          cwd=str(cwd), env=env, capture_output=True, text=True)


def run_wrapper(tool, args):
    return subprocess.run([str(TOOLS / tool)] + [str(a) for a in args],
                          cwd=str(ROOT), capture_output=True, text=True)


class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t1_elf, cls.t1_bin = mmchain_image("t1")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_bbfind_bbs_dump_symbols_disasm(self):
        bbs = self.d / "t1.bbs"
        syms = self.d / "t1.sym"
        r = run_tool("bbfind", ["-p", "-d", "-s", syms, "-b", bbs, self.t1_elf])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("BBStart 80000000", r.stdout)
        self.assertIn("lw", r.stdout)
        self.assertTrue(syms.exists())
        self.assertIn("start", syms.read_text())
        loaded = BbsFile.load(str(bbs))
        self.assertEqual(len(loaded.blocks), 2)
        b = loaded.blocks[0]
        self.assertEqual(b.address, 0x80000000)
        self.assertEqual(b.offset, 0)
        self.assertEqual(b.size, 76)
        self.assertEqual(b.laddr, 0x80000000)
        self.assertEqual(b.code[:4], bytes.fromhex("8c10004c"))
        self.assertEqual(b.hash, make_hash(b.code))
        r2 = run_tool("bbdump", [bbs])
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("Stats: nBlocks: 2", r2.stdout)
        self.assertIn("Hash", r2.stdout)
        self.assertIn("beq", r2.stdout)

    def test_bbfind_m_patches_raw_block(self):
        patts = ROOT / "tb" / "bbtools" / "patts.bbw"
        p = BbwFile.load(str(patts)).patterns[0]
        original = p.code_bytes()
        src = self.d / "in.bin"
        dst = self.d / "out.bin"
        src.write_bytes(original)
        r = run_tool("bbfind", ["-m", patts, src, dst])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Will rewrite 1 matching basic blocks", r.stdout)
        patched = dst.read_bytes()
        self.assertEqual(len(patched), len(original))
        words = [int.from_bytes(patched[i:i + 4], "big")
                 for i in range(0, len(patched), 4)]
        self.assertEqual(words[0], p.extension_word())
        self.assertEqual(words[1:], [0, 0])
        # input was not modified
        self.assertEqual(src.read_bytes(), original)

    def test_bbfind_m_patches_elf_preserving_layout(self):
        img = Image.load(str(self.t1_elf))
        sec = {s.name: s for s in img.sections}
        cfg = discover_blocks(img)
        blk = cfg.blocks[0]
        pat = parse_block_from_bytes(
            "t1_block", blk.data, blk.addr,
            encoding=Encoding(fields=[EncodingField(26, 6, "c", "011111")]))
        bbw = self.d / "t1.bbw"
        BbwFile([pat]).save(str(bbw))
        out = self.d / "t1.out"
        r = run_tool("bbfind", ["-m", bbw, self.t1_elf, out])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Will rewrite 1 matching basic blocks", r.stdout)
        orig = self.t1_elf.read_bytes()
        patched = out.read_bytes()
        self.assertEqual(len(patched), len(orig))
        text_off = sec[".text"].offset
        text = patched[text_off:text_off + blk.size]
        self.assertEqual(patched[:text_off], orig[:text_off])  # headers untouched
        self.assertEqual(text[:4], (0x1F << 26).to_bytes(4, "big"))
        self.assertEqual(text[4:], b"\x00" * (blk.size - 4))
        self.assertEqual(patched[text_off + blk.size:],
                         orig[text_off + blk.size:])  # remaining layout untouched
        # still a valid ELF at same entry
        img2 = Image.from_elf(patched)
        self.assertEqual(img2.entry, 0x80000000)

    def test_bbrewrite_and_bbmatch(self):
        patts = ROOT / "tb" / "bbtools" / "patts.bbw"
        p = BbwFile.load(str(patts)).patterns[0]
        code = p.code_bytes()
        img_path = self.d / "img.bin"
        img_path.write_bytes(code)
        # Metadata-only BBS (no embedded code); bbrewrite reads the image.
        blk = BbsBlock(offset=0, size=len(code), hash=make_hash(code),
                       srep=1, drep=0, laddr=0x80000000, code=b"")
        bbs_path = self.d / "b.bbs"
        BbsFile([blk]).save(str(bbs_path))
        r = run_tool("bbrewrite", ["-v", patts, bbs_path, img_path])
        self.assertEqual(r.returncode, 0, r.stderr)
        patched = img_path.read_bytes()
        self.assertEqual(len(patched), len(code))
        self.assertEqual(int.from_bytes(patched[:4], "big"), p.extension_word())
        self.assertEqual(patched[4:], b"\x00" * 8)
        # BBS with embedded code matches BBW and -c emits parseable skeleton
        emb = BbsFile([block_from_code(0x80000000, code, base=0x80000000)])
        emb_path = self.d / "emb.bbs"
        emb.save(str(emb_path))
        rm = run_tool("bbmatch", [patts, emb_path])
        self.assertEqual(rm.returncode, 0, rm.stderr)
        self.assertIn("Got 1 matches", rm.stdout)
        rc = run_tool("bbmatch", ["-c", "ignore", emb_path])
        self.assertEqual(rc.returncode, 0, rc.stderr)
        skel = BbwFile.from_bytes(rc.stdout.encode("utf-8"))
        self.assertEqual(len(skel.patterns), 1)
        self.assertTrue(skel.patterns[0].matches_code(code))

    def test_bbfind_wrapper(self):
        out = self.d / "t1.bin"
        r = run_wrapper("bbfind", ["-d", self.t1_elf])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("beq", r.stdout)

    def _make_two_bbs(self):
        c1 = bytes.fromhex("11111111")
        c2 = bytes.fromhex("2222222233333333")
        c3 = bytes.fromhex("44444444")
        b1 = BbsBlock(0x0, 4, make_hash(c1), 1, 5, 0x80000000, c1)
        b2 = BbsBlock(0x10, 8, make_hash(c2), 3, 1, 0x80000000, c2)
        b3 = BbsBlock(0x30, 4, make_hash(c3), 2, 7, 0x80000000, c3)
        a = self.d / "a.bbs"
        b = self.d / "b.bbs"
        BbsFile([b1, b2]).save(str(a))
        # b overlaps b2 with combined counts + new b3
        b2b = BbsBlock(0x10, 8, make_hash(c2), 2, 4, 0x80000000, c2)
        BbsFile([b2b, b3]).save(str(b))
        return a, b, (b1, b2), b3

    def test_sort_select_merge_uniq_cat(self):
        a, b, (b1, b2), b3 = self._make_two_bbs()
        s = self.d / "sorted.bbs"
        r = run_tool("bbsort", ["-size", a, s])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([x.size for x in BbsFile.load(str(s)).blocks], [4, 8])
        sr = self.d / "sorted_rev.bbs"
        r = run_tool("bbsort", ["-r", "-dynamic", a, sr])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([x.drep for x in BbsFile.load(str(sr)).blocks], [5, 1])

        sel = self.d / "sel.bbs"
        r = run_tool("bbselect", ["-size?4", a, sel])
        self.assertEqual(r.returncode, 0, r.stderr)
        blocks = BbsFile.load(str(sel)).blocks
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0].size, 8)
        sel2 = self.d / "sel2.bbs"
        r = run_tool("bbselect", ["-static:1", a, sel2])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(BbsFile.load(str(sel2)).blocks), 1)
        sel3 = self.d / "sel3.bbs"
        r = run_tool("bbselect", ["-hash:" + ".".join(f"{h:x}" for h in b1.hash), a, sel3])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(BbsFile.load(str(sel3)).blocks), 1)
        sel4 = self.d / "sel4.bbs"
        r = run_tool("bbselect", ["-address?80000000", a, sel4])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(BbsFile.load(str(sel4)).blocks), 1)

        mg = self.d / "merge.bbs"
        r = run_tool("bbmerge", ["-v", a, b, mg])
        self.assertEqual(r.returncode, 0, r.stderr)
        mblocks = BbsFile.load(str(mg)).blocks
        self.assertEqual(len(mblocks), 3)
        dup = [x for x in mblocks if x.hash == b2.hash][0]
        self.assertEqual((dup.srep, dup.drep), (5, 5))

        cat = self.d / "cat.bbs"
        r = run_tool("bbcat", ["-v", a, b, cat])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(BbsFile.load(str(cat)).blocks), 4)
        # dst == src1 is supported (read all before write)
        r = run_tool("bbcat", ["-v", a, b, a])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(BbsFile.load(str(a)).blocks), 4)

        u = self.d / "uniq.bbs"
        r = run_tool("bbuniq", ["-V", a, u])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(BbsFile.load(str(u)).blocks), 3)

    def test_bbmatch_skeleton_all_patts_and_three_matches(self):
        patts = ROOT / "tb" / "bbtools" / "patts.bbw"
        bbw = BbwFile.load(str(patts))
        blocks = []
        for i, p in enumerate(bbw.patterns):
            addr = 0x80000000 + i * 0x100
            blocks.append(block_from_code(addr, p.code_bytes(), base=0x80000000))
        bbs_path = self.d / "all.bbs"
        BbsFile(blocks).save(str(bbs_path))
        rc = run_tool("bbmatch", ["-c", "ignore", bbs_path])
        self.assertEqual(rc.returncode, 0, rc.stderr)
        skel = BbwFile.from_bytes(rc.stdout.encode("utf-8"))
        self.assertEqual(len(skel.patterns), 3)
        for sk, orig in zip(skel.patterns, bbw.patterns):
            self.assertEqual(sk.registers, orig.registers, orig.name)
            self.assertEqual(sk.code_words, orig.code_words, orig.name)
            self.assertTrue(sk.matches_code(orig.code_bytes()), orig.name)
        rm = run_tool("bbmatch", [patts, bbs_path])
        self.assertEqual(rm.returncode, 0, rm.stderr)
        self.assertIn("Got 3 matches", rm.stdout)
        for p in bbw.patterns:
            self.assertIn(p.name, rm.stdout)

    def test_bbfind_m_dynamic_rewrite_and_bbrewrite_dynamic(self):
        patts = ROOT / "tb" / "bbtools" / "patts.bbw"
        p = BbwFile.load(str(patts)).patterns[0]
        # lw ra,0x20(sp); jr ra; addiu sp,sp,0x28
        words = [0x8FBF0020, 0x03E00008, 0x27BD0028]
        code = b"".join(w.to_bytes(4, "big") for w in words)
        src = self.d / "dyn.bin"
        dst = self.d / "dyn.out"
        src.write_bytes(code)
        r = run_tool("bbfind", ["-m", patts, src, dst])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Will rewrite 1 matching basic blocks", r.stdout)
        patched = dst.read_bytes()
        self.assertEqual(len(patched), len(code))
        self.assertEqual(int.from_bytes(patched[:4], "big"), 0x7FBF0028)
        self.assertEqual(patched[4:], b"\x00" * 8)
        # bbrewrite with embedded changed candidate code also encodes candidate.
        img = self.d / "dyn2.bin"
        img.write_bytes(code)
        bbs = BbsFile([block_from_code(0x80000000, code, base=0x80000000)])
        bbs_path = self.d / "dyn.bbs"
        bbs.save(str(bbs_path))
        r2 = run_tool("bbrewrite", [patts, bbs_path, img])
        self.assertEqual(r2.returncode, 0, r2.stderr)
        patched2 = img.read_bytes()
        self.assertEqual(int.from_bytes(patched2[:4], "big"), 0x7FBF0028)
        self.assertEqual(patched2[4:], b"\x00" * 8)

    def test_bbsprof(self):
        a, _b, (b1, b2), _b3 = self._make_two_bbs()
        prof = self.d / "prof.txt"
        prof.write_text(f"# counts\n80000010 4\nhash:{b1.hash_string()} 2\nblock:0\n")
        out = self.d / "prof.bbs"
        r = run_tool("bbsprof", ["-v", "-o", out, a, prof])
        self.assertEqual(r.returncode, 0, r.stderr)
        blocks = {x.offset: x for x in BbsFile.load(str(out)).blocks}
        self.assertEqual(blocks[0x10].drep, 1 + 4)
        self.assertEqual(blocks[0x0].drep, 5 + 2 + 1)


if __name__ == "__main__":
    unittest.main()
