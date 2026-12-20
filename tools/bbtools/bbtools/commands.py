"""Implementations of the bbtools-ng command-line tools."""
from __future__ import annotations

import os
import sys
import tempfile
from typing import Dict, List, Optional, Sequence, Tuple

from .bbs import (BbsBlock, BbsError, BbsFile, block_from_code, concat,
                  make_hash, merge, uniq)
from .bbw import (BbwError, BbwFile, BbwPattern, parse_block_from_bytes)
from .cfg import Block, discover_blocks
from .image import Image, ImageError
from .mips import MASK32, decode, disassemble_word, swap32, u32
from .prof import apply_profile
from .rewrite import (find_pattern_match, match_bbs, rewrite_bbs_image,
                      rewrite_image)


def die(msg: str, code: int = 2) -> int:
    print(msg, file=sys.stderr)
    return code


def atomic_write(path: str, data: bytes) -> None:
    d = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".bbtools.", dir=d)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _take_arg(argv: List[str], i: int, opt: str) -> Tuple[str, int]:
    if i + 1 >= len(argv):
        raise ValueError(f"option {opt} requires an argument")
    return argv[i + 1], i + 2


def _parse_hex(s: str) -> int:
    return int(s, 16)


# --------------------------------------------------------------------- bbfind
BBFIND_USAGE = (
    "Usage: bbfind [-c[n]] [-p] [-d] [-z] [-T hexAddr] [-v Flags] "
    "[-s symbolsFileName] [-b BasicBlocksFileName] [-m MacroFile] "
    "InFile [OutFile]\n"
    " -p branch analysis (basic blocks).\n"
    " -d disassembly.\n"
    " -s <file> create a textual symbols file.\n"
    " -b <file> create the basic block file (BBS).\n"
    " -m <file> match BBW patterns and rewrite matching blocks.\n"
    " -T <hexAddr> load/relocate image base address.\n"
    " -v <hexFlags> verbose flags.\n"
)


def cmd_bbfind(argv: List[str]) -> int:
    if any(a in ("-h", "--help") for a in argv):
        print(BBFIND_USAGE, end="")
        return 0
    opts = {"canon": None, "p": False, "d": False, "z": False, "C": False,
            "T": None, "v": 0, "s": None, "b": None, "m": None, "P": None}
    pos: List[str] = []
    i = 0
    try:
        while i < len(argv):
            a = argv[i]
            if a == "--":
                pos.extend(argv[i + 1:])
                break
            if a.startswith("-") and a != "-" and len(a) > 1:
                if a in ("-p", "-d", "-z", "-C"):
                    opts[a[1]] = True
                    i += 1
                elif a.startswith("-c"):
                    opts["canon"] = a[2:] if len(a) > 2 else "1"
                    i += 1
                elif a == "-T":
                    v, i = _take_arg(argv, i, a)
                    opts["T"] = _parse_hex(v)
                elif a == "-v":
                    v, i = _take_arg(argv, i, a)
                    opts["v"] = int(v, 16)
                elif a == "-s":
                    opts["s"], i = _take_arg(argv, i, a)
                elif a == "-b":
                    opts["b"], i = _take_arg(argv, i, a)
                elif a == "-m":
                    opts["m"], i = _take_arg(argv, i, a)
                elif a.startswith("-P"):
                    opts["P"] = a[2:] if len(a) > 2 else (_take_arg(argv, i, a)[0] if i + 1 < len(argv) else None)
                    i += 2 if len(a) == 2 else 1
                else:
                    print(f"Unknown option '-{a[1]}'", file=sys.stderr)
                    print(BBFIND_USAGE, end="", file=sys.stderr)
                    return 2
            else:
                pos.append(a)
                i += 1
    except ValueError as e:
        return die(str(e))
    if not pos:
        print(BBFIND_USAGE, end="", file=sys.stderr)
        return 2
    infile = pos[0]
    outfile = pos[1] if len(pos) > 1 else None
    try:
        image = Image.load(infile, base=opts["T"])
    except (ImageError, OSError) as e:
        return die(f"LoadImage failed: {e}", 1)

    need_cfg = opts["p"] or opts["b"] or opts["m"]
    cfg = discover_blocks(image) if need_cfg else None

    if opts["d"]:
        for start, data in image.executable_bytes():
            for off in range(0, len(data) - len(data) % 4, 4):
                w = u32(data, off)
                addr = (start + off) & MASK32
                print(f"{addr:08x}: {w:08x}  {disassemble_word(w, addr)}")
        if not image.sections and not image.is_elf:
            pass

    if opts["s"]:
        try:
            with open(opts["s"], "w", encoding="utf-8") as f:
                f.write(image.symbol_text())
        except OSError as e:
            return die(f"could not write symbols file {opts['s']}: {e}", 1)

    if opts["p"] and cfg is not None:
        print(f"Basic blocks: {len(cfg.blocks)} (entry 0x{cfg.entry:08x})")
        for blk in cfg.blocks:
            succ = blk.successors()
            stext = ",".join(f"0x{s:08x}" for s in succ)
            print(f"BBStart {blk.addr:08x} size {blk.size} successors [{stext}]")

    if opts["b"]:
        if cfg is None:
            cfg = discover_blocks(image)
        incoming: Dict[int, int] = {b.addr: 0 for b in cfg.blocks}
        for b in cfg.blocks:
            for s in b.successors():
                if s in incoming:
                    incoming[s] += 1
        blocks: List[BbsBlock] = []
        for b in cfg.blocks:
            srep = incoming.get(b.addr, 0) or 1
            blocks.append(block_from_code(b.addr, b.data, base=image.base,
                                          srep=srep, drep=0))
        meta = {
            "generator": "bbtools-ng",
            "source": os.path.basename(infile),
            "entry": f"0x{image.entry:08x}",
            "arch": image.architecture,
            "canon": opts["canon"],
        }
        bbs = BbsFile(blocks, "MIPSBE", b"")
        bbs.set_metadata_json(meta)
        try:
            bbs.save(opts["b"])
        except OSError as e:
            return die(f"could not write BBS file {opts['b']}: {e}", 1)

    if opts["m"]:
        try:
            bbw = BbwFile.load(opts["m"])
        except (BbwError, OSError) as e:
            return die(f"ReadBbw failed: {e}", 1)
        # Match against CFG blocks (before any rewrite).
        cfg = discover_blocks(image)
        matches = rewrite_image(image, bbw.patterns)
        print(f"Will rewrite {len(matches)} matching basic blocks")
        if opts["v"]:
            for m in matches:
                print(f"  rewrite 0x{m.addr:08x} size {m.size} "
                      f"pattern {m.pattern} -> 0x{m.extension_word:08x}")

    if outfile is not None:
        try:
            data = image.to_bytes()
            atomic_write(outfile, data)
        except (ImageError, OSError) as e:
            return die(f"could not write output image {outfile}: {e}", 1)

    if not (opts["p"] or opts["d"] or opts["b"] or opts["s"] or opts["m"]) \
            and outfile is None:
        print(f"Image {infile}: arch {image.architecture} base 0x{image.base:08x} "
              f"entry 0x{image.entry:08x} segments {len(image.segments)} "
              f"symbols {len(image.symbols)}")
    return 0


# --------------------------------------------------------------------- bbdump
def cmd_bbdump(argv: List[str]) -> int:
    if any(a in ("-h", "--help") for a in argv):
        print("Usage: bbdump BasicBlocksFileName [SymbolsFileName]")
        return 0
    pos = [a for a in argv if not a.startswith("-")]
    if not pos:
        return die("Usage: bbdump BasicBlocksFileName [SymbolsFileName]")
    try:
        bbs = BbsFile.load(pos[0])
    except (BbsError, OSError) as e:
        return die(f"ReadBbs failed: {e}", 1)
    out = bbs.dump()
    if len(pos) > 1:
        try:
            with open(pos[1], "r", encoding="utf-8") as f:
                syms = [ln.strip() for ln in f if ln.strip()]
            out += f"Symbols: {len(syms)} loaded from {pos[1]}\n"
        except OSError as e:
            return die(f"could not read symbols file: {e}", 1)
    sys.stdout.write(out)
    return 0


# --------------------------------------------------------------------- bbsort
BBSORT_USAGE = (
    "Usage: bbsort [-v] [-r] [-hash|-size|-static|-dynamic|-offset] "
    "SourceBbs [DestBbs]\n")


def cmd_bbsort(argv: List[str]) -> int:
    if any(a in ("-h", "--help") for a in argv):
        print(BBSORT_USAGE, end="")
        return 0
    verbose = False
    reverse = False
    how = "hash"
    pos: List[str] = []
    for a in argv:
        if a == "-v":
            verbose = True
        elif a == "-r":
            reverse = True
        elif a.startswith("-") and a[1:] in ("hash", "size", "static",
                                              "dynamic", "offset"):
            how = a[1:]
        elif a.startswith("-"):
            return die(f"unknown option {a}\n" + BBSORT_USAGE, 2)
        else:
            pos.append(a)
    if not pos:
        return die(BBSORT_USAGE, 2)
    src = pos[0]
    dst = pos[1] if len(pos) > 1 else src
    try:
        bbs = BbsFile.load(src)
        out = bbs.sorted(how, reverse=reverse)
        out.save(dst)
    except (BbsError, OSError) as e:
        return die(f"bbsort failed: {e}", 1)
    if verbose:
        print(f"Sorting BBS file {src} by {how}"
              f"{' decreasing' if reverse else ''}: {len(out.blocks)} blocks")
    return 0


# ------------------------------------------------------------------- bbselect
def _parse_how(how: str):
    if how.startswith("-"):
        how = how[1:]
    field = None
    for f in ("hash", "size", "static", "dynamic", "address"):
        if how.startswith(f):
            field = f
            rest = how[len(f):]
            break
    if field is None:
        raise ValueError(f"bad selection criterion {how!r}")
    if not rest or rest[0] not in ":?":
        raise ValueError(f"bad selection criterion {how!r}")
    op = rest[0]
    arg = rest[1:]
    if not arg:
        raise ValueError(f"missing selection value in {how!r}")
    if field == "hash":
        parts = arg.split(".")
        if len(parts) != 4:
            raise ValueError("hash selection expects h1.h2.h3.h4")
        value = tuple(int(p, 16) for p in parts)
    elif field == "address":
        value = int(arg, 16)
    else:
        try:
            value = int(arg, 0)
        except ValueError:
            value = int(arg, 16)

    def key(b: BbsBlock):
        if field == "hash":
            return tuple(b.hash)
        if field == "size":
            return b.size
        if field == "static":
            return b.srep
        if field == "dynamic":
            return b.drep
        return b.address

    def pred(b: BbsBlock) -> bool:
        v = key(b)
        if op == ":":
            return v == value
        return v > value
    return field, op, value, pred


def cmd_bbselect(argv: List[str]) -> int:
    if any(a in ("-h", "--help") for a in argv):
        print("Usage: bbselect [-v] [-p<n>] <How> SourceBbs [DestBbs]\n"
              "  -hash:h1.h2.h3.h4 / -hash?h1.h2.h3.h4\n"
              "  -size:n / -size?n\n"
              "  -static:n / -static?n\n"
              "  -dynamic:n / -dynamic?n\n"
              "  -address:h / -address?h")
        return 0
    verbose = False
    pos: List[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "-v":
            verbose = True
            i += 1
        elif a.startswith("-p") and a[2:].isdigit():
            i += 1
        elif a in ("-p",):
            i += 2
        else:
            pos.append(a)
            i += 1
    if len(pos) < 2:
        return die("Usage: bbselect [-v] [-p<n>] <How> SourceBbs [DestBbs]", 2)
    how = pos[0]
    src = pos[1]
    dst = pos[2] if len(pos) > 2 else src
    try:
        field, op, value, pred = _parse_how(how)
        bbs = BbsFile.load(src)
        out = bbs.select(pred)
        out.save(dst)
    except (ValueError, BbsError, OSError) as e:
        return die(f"bbselect failed: {e}", 1)
    if verbose:
        print(f"Selected {len(out.blocks)} of {len(bbs.blocks)} blocks "
              f"by {field}{op}{value}")
    return 0


# ------------------------------------------------------------------ bbcat etc.
def _bbs_pair_operation(argv: List[str], name: str, usage: str, op):
    verbose = False
    vflag = False
    pos: List[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if any(a == h for h in ("-h", "--help")):
            print(usage, end="")
            return 0
        if a == "-v":
            verbose = True
            i += 1
        elif a == "-V":
            vflag = True
            i += 1
        elif a.startswith("-p"):
            i += 2 if len(a) == 2 else 1
        elif a.startswith("-"):
            return die(f"unknown option {a}\n" + usage, 2)
        else:
            pos.append(a)
            i += 1
    return verbose, vflag, pos, None


def cmd_bbcat(argv: List[str]) -> int:
    usage = "Usage: bbcat [-v] SourceBbs1 SourceBbs2 CatBbs\n"
    res = _bbs_pair_operation(argv, "bbcat", usage, None)
    if isinstance(res, int):
        return res
    verbose, _vflag, pos, _ = res
    if len(pos) < 3:
        return die(usage, 2)
    src1, src2, dst = pos[0], pos[1], pos[2]
    try:
        a = BbsFile.load(src1)
        b = BbsFile.load(src2)
        out = concat(a, b)
        out.save(dst)
    except (BbsError, OSError) as e:
        return die(f"bbcat failed: {e}", 1)
    if verbose:
        print(f"Concatenated {len(a.blocks)} + {len(b.blocks)} blocks -> "
              f"{len(out.blocks)} blocks")
    return 0


def cmd_bbmerge(argv: List[str]) -> int:
    usage = "Usage: bbmerge [-v] [-V] [-p<n>] SourceBbs1 SourceBbs2 [MergedBbs]\n"
    res = _bbs_pair_operation(argv, "bbmerge", usage, None)
    if isinstance(res, int):
        return res
    verbose, vflag, pos, _ = res
    if len(pos) < 2:
        return die(usage, 2)
    src1, src2 = pos[0], pos[1]
    dst = pos[2] if len(pos) > 2 else src1
    try:
        a = BbsFile.load(src1)
        b = BbsFile.load(src2)
        out = merge(a, b)
        out.save(dst)
    except (BbsError, OSError) as e:
        return die(f"bbmerge failed: {e}", 1)
    if verbose or vflag:
        print(f"Merged {len(a.blocks)} + {len(b.blocks)} -> "
              f"{len(out.blocks)} unique blocks")
    return 0


def cmd_bbuniq(argv: List[str]) -> int:
    usage = "Usage: bbuniq [-v] [-V] [-p<n>] SourceBbs [DestBbs]\n"
    res = _bbs_pair_operation(argv, "bbuniq", usage, None)
    if isinstance(res, int):
        return res
    verbose, vflag, pos, _ = res
    if not pos:
        return die(usage, 2)
    src = pos[0]
    dst = pos[1] if len(pos) > 1 else src
    try:
        bbs = BbsFile.load(src)
        out = uniq(bbs)
        out.save(dst)
    except (BbsError, OSError) as e:
        return die(f"bbuniq failed: {e}", 1)
    if verbose or vflag:
        print(f"Uniq: {len(bbs.blocks)} -> {len(out.blocks)} blocks")
    return 0


# -------------------------------------------------------------------- bbmatch
def cmd_bbmatch(argv: List[str]) -> int:
    if any(a in ("-h", "--help") for a in argv):
        print("Usage: bbmatch [-v] [-c] PattFilename BBSFilename\n"
              " -c Creates the patterns from BBSFilename into stdout\n"
              " -v makes it verbose")
        return 0
    verbose = False
    create = False
    pos: List[str] = []
    for a in argv:
        if a == "-v":
            verbose = True
        elif a == "-c":
            create = True
        elif a.startswith("-"):
            return die(f"unknown option {a}", 2)
        else:
            pos.append(a)
    if create:
        if not pos:
            return die("Usage: bbmatch [-v] [-c] PattFilename BBSFilename", 2)
        bbs_path = pos[-1]
        try:
            bbs = BbsFile.load(bbs_path)
        except (BbsError, OSError) as e:
            return die(f"ReadBbs failed: {e}", 1)
        out = BbwFile([], newline="\r\n")
        for i, blk in enumerate(bbs.blocks):
            if not blk.code:
                continue
            name = f"blk_{blk.offset:x}"
            out.patterns.append(parse_block_from_bytes(
                name, blk.code, blk.address, encoding=None))
        sys.stdout.write(out.to_text())
        return 0
    if len(pos) < 2:
        return die("Usage: bbmatch [-v] [-c] PattFilename BBSFilename", 2)
    patts_path, bbs_path = pos[0], pos[1]
    try:
        bbw = BbwFile.load(patts_path)
        bbs = BbsFile.load(bbs_path)
    except (BbwError, BbsError, OSError) as e:
        return die(f"load failed: {e}", 1)
    matches = match_bbs(bbw.patterns, bbs)
    for idx, name, offset in matches:
        print(f"Block[{idx}] Off {offset:x} matches pattern {name}")
    print(f"Got {len(matches)} matches")
    if verbose:
        missing = len(bbs.blocks) - len({i for i, _n, _o in matches})
        print(f"Checked {len(bbs.blocks)} blocks, {missing} unmatched")
    return 0


# ------------------------------------------------------------------ bbrewrite
def cmd_bbrewrite(argv: List[str]) -> int:
    if any(a in ("-h", "--help") for a in argv):
        print("Usage: bbrewrite [-v] PattFilename BBSFilename ImageFilename")
        return 0
    verbose = False
    pos: List[str] = []
    for a in argv:
        if a == "-v":
            verbose = True
        elif a.startswith("-"):
            return die(f"unknown option {a}", 2)
        else:
            pos.append(a)
    if len(pos) < 3:
        return die("Usage: bbrewrite [-v] PattFilename BBSFilename ImageFilename", 2)
    patts_path, bbs_path, image_path = pos[0], pos[1], pos[2]
    try:
        bbw = BbwFile.load(patts_path)
        bbs = BbsFile.load(bbs_path)
        with open(image_path, "rb") as f:
            is_elf = f.read(4) == b"\x7fELF"
        base = None
        if not is_elf and bbs.blocks:
            base = bbs.blocks[0].laddr or None
        image = Image.load(image_path, base=base)
    except (BbwError, BbsError, ImageError, OSError) as e:
        return die(f"load failed: {e}", 1)
    matches = rewrite_bbs_image(image, bbs, bbw.patterns)
    print(f"Will rewrite {len(matches)} matching basic blocks")
    if verbose:
        for m in matches:
            print(f"  rewrite 0x{m.addr:08x} size {m.size} "
                  f"pattern {m.pattern} -> 0x{m.extension_word:08x}")
    if matches:
        try:
            data = image.to_bytes()
            atomic_write(image_path, data)
            if verbose:
                print("optimized image")
        except (ImageError, OSError) as e:
            return die(f"could not rewrite image: {e}", 1)
    return 0


# -------------------------------------------------------------------- bbsprof
def cmd_bbsprof(argv: List[str]) -> int:
    if any(a in ("-h", "--help") for a in argv):
        print("Usage: bbsprof [-v] [-o OutBbs] BbsFile [ProfileFile]\n"
              "Profile lines: '<hex-address-or-offset> <count>', "
              "'hash:h0.h1.h2.h3 <count>', 'block:<index> <count>'. "
              "Use '-' for stdin.")
        return 0
    verbose = False
    out_path = None
    pos: List[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "-v":
            verbose = True
            i += 1
        elif a == "-o":
            if i + 1 >= len(argv):
                return die("-o requires an argument")
            out_path = argv[i + 1]
            i += 2
        elif a.startswith("-") and a != "-":
            return die(f"unknown option {a}", 2)
        else:
            pos.append(a)
            i += 1
    if not pos:
        return die("Usage: bbsprof [-v] [-o OutBbs] BbsFile [ProfileFile]", 2)
    bbs_path = pos[0]
    prof_path = pos[1] if len(pos) > 1 else None
    try:
        bbs = BbsFile.load(bbs_path)
    except (BbsError, OSError) as e:
        return die(f"ReadBbs failed: {e}", 1)
    try:
        if prof_path is None or prof_path == "-":
            if prof_path is None and sys.stdin.isatty():
                return die("bbsprof: no profile file and stdin is a terminal")
            text = sys.stdin.read()
        else:
            with open(prof_path, "r", encoding="utf-8") as f:
                text = f.read()
    except OSError as e:
        return die(f"could not read profile: {e}", 1)
    matched = apply_profile(bbs, text)
    dst = out_path or bbs_path
    try:
        bbs.save(dst)
    except OSError as e:
        return die(f"could not write BBS {dst}: {e}", 1)
    if verbose:
        print(f"bbsprof: applied {matched} profile records to {len(bbs.blocks)} blocks")
    return 0


COMMANDS = {
    "bbfind": cmd_bbfind,
    "bbdump": cmd_bbdump,
    "bbsort": cmd_bbsort,
    "bbselect": cmd_bbselect,
    "bbcat": cmd_bbcat,
    "bbmerge": cmd_bbmerge,
    "bbuniq": cmd_bbuniq,
    "bbmatch": cmd_bbmatch,
    "bbrewrite": cmd_bbrewrite,
    "bbsprof": cmd_bbsprof,
}


def dispatch(tool: str, argv: Sequence[str]) -> int:
    fn = COMMANDS.get(tool)
    if fn is None:
        return die(f"bbtools: unknown tool {tool!r}; available: "
                   + ", ".join(sorted(COMMANDS)), 2)
    try:
        return fn(list(argv))
    except KeyboardInterrupt:
        return 130
