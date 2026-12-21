#!/usr/bin/env python3
"""Verify the GDS-derived SRAM abstract against the real macro GDS.

Static, deterministic checks backing the `sanitize_sram_lef` routing abstract
used by run_asic_top.py.  They are a fast pre-check only; the authoritative
signoff remains flat full-GDS KLayout DRC + Netgen LVS of the top level.

Checks:
  1. The abstract macro SIZE equals the flattened real GDS bounding box.
  2. Every signal pin pad in the abstract exists as an exact same-layer
     rectangle in the flattened GDS.
  3. Every vdd/gnd pin rectangle and every full-width met3 power stripe used
     by the PDN hooks exists in the flattened GDS.
  4. Access-corridor clearance: for every signal pin, measure the minimum
     distance between the extruded access wire (pin pad swept through the OBS
     pocket out to the macro edge) and any other-layer-matched *foreign* GDS
     metal inside the pocket region.  Must be >= 300 nm so the legal wire
     cannot violate same-layer spacing against the macro internals.
  5. Optionally (--def): parse a routed DEF and check every regular wire/via
     segment inside each SRAM macro bbox against the flattened GDS: overlaps
     with foreign metal are errors; overlaps with same-net metal (the pin the
     net connects to) are expected/allowed.

The GDS flattening is a pure-python hierarchical rectangle flattener; runtime
is dominated by the ~2M-rectangle SRAM array (~1-2 minutes).

Stdlib only.
"""

from __future__ import annotations

import argparse
import math
import pickle
import re
import struct
import sys
import time
from collections import defaultdict
from pathlib import Path

SRAM_MACRO = "sram_1rw1r_32_256_8_sky130"
LAYERS = {"met1": (68, 20), "met2": (69, 20), "met3": (70, 20), "met4": (71, 20)}
LAYER_WIDTH_NM = {"met1": 140, "met2": 140, "met3": 300, "met4": 300, "met5": 1600}
MIN_SAME_LAYER_SPACING_NM = 300

# Must match run_asic_top.py pocket margins.
SRAM_OBS_MX4 = 400
SRAM_OBS_MY4 = 300
SRAM_OBS_MX3 = 300
SRAM_OBS_MY3 = 400


# ---------------------------------------------------------------------------
# GDS parsing / flattening (same minimal engine as run_asic_top.py)
# ---------------------------------------------------------------------------

def parse_gds(path: Path) -> dict[str, dict]:
    def _real8(b: bytes) -> float:
        sign = -1 if (b[0] & 0x80) else 1
        exp = (b[0] & 0x7F) - 64
        mant = int.from_bytes(b[1:8], "big") / float(1 << 56)
        return sign * mant * (16.0**exp)

    data = path.read_bytes()
    cells: dict[str, dict] = {}
    cur = None
    elem = None
    i = 0
    n = len(data)
    while i < n:
        ln, rt = struct.unpack_from(">HBB", data, i)[:2]
        payload = data[i + 4 : i + ln]
        i += ln
        if rt == 0x05:
            elem = None
        elif rt == 0x06:
            cur = {"elems": []}
            cells[payload.rstrip(b"\0").decode("ascii", errors="replace")] = cur
        elif rt == 0x07:
            cur = None
        elif rt in (0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x2D):
            elem = {"kind": rt, "layer": 0, "dt": 0, "xy": [], "sname": None,
                    "strans": 0, "mag": 1.0, "angle": 0.0, "width": 0, "colrow": None}
        elif rt == 0x0D and elem is not None:
            elem["layer"] = struct.unpack(">h", payload)[0]
        elif rt in (0x0E, 0x2E) and elem is not None:
            elem["dt"] = struct.unpack(">h", payload)[0]
        elif rt == 0x0F and elem is not None:
            elem["width"] = struct.unpack(">i", payload)[0]
        elif rt == 0x10 and elem is not None:
            vals = struct.unpack(">%di" % (len(payload) // 4), payload)
            elem["xy"] = [(vals[j], vals[j + 1]) for j in range(0, len(vals), 2)]
        elif rt == 0x12 and elem is not None:
            elem["sname"] = payload.rstrip(b"\0").decode("ascii", errors="replace")
        elif rt == 0x13 and elem is not None:
            elem["colrow"] = struct.unpack(">hh", payload)
        elif rt == 0x1A and elem is not None:
            elem["strans"] = struct.unpack(">H", payload)[0]
        elif rt == 0x1B and elem is not None:
            elem["mag"] = _real8(payload)
        elif rt == 0x1C and elem is not None:
            elem["angle"] = _real8(payload)
        elif rt == 0x11:
            if cur is not None and elem is not None:
                cur["elems"].append(elem)
            elem = None
        elif rt == 0x04:
            break
    return cells


def elem_matrix(e: dict) -> tuple:
    tx, ty = e["xy"][0] if e["xy"] else (0.0, 0.0)
    m = e["mag"] or 1.0
    rad = math.radians(e["angle"])
    ca = round(math.cos(rad), 12)
    sa = round(math.sin(rad), 12)
    if e["strans"] & 0x8000:
        a, b, c, d = m * ca, m * sa, m * sa, -m * ca
    else:
        a, b, c, d = m * ca, -m * sa, m * sa, m * ca
    return (a, b, c, d, float(tx), float(ty))


def compose(A: tuple, B: tuple) -> tuple:
    a1, b1, c1, d1, tx1, ty1 = A
    a2, b2, c2, d2, tx2, ty2 = B
    return (a1 * a2 + b1 * c2, a1 * b2 + b1 * d2,
            c1 * a2 + d1 * c2, c1 * b2 + d1 * d2,
            a1 * tx2 + b1 * ty2 + tx1, c1 * tx2 + d1 * ty2 + ty1)


def transform_rect(M: tuple, x1: float, y1: float, x2: float, y2: float) -> tuple:
    a, b, c, d, tx, ty = M
    xs, ys = [], []
    for x, y in ((x1, y1), (x1, y2), (x2, y1), (x2, y2)):
        xs.append(a * x + b * y + tx)
        ys.append(c * x + d * y + ty)
    return (min(xs), min(ys), max(xs), max(ys))


def flatten_gds(gds_path: Path, cell: str) -> dict[tuple, list]:
    """Hierarchically flatten all BOUNDARY rectangles of the top cell.

    Returns {(layer, dt): [(x1,y1,x2,y2)nm, ...]}.
    """
    cells = parse_gds(gds_path)
    for c in cells.values():
        c["bounds"] = []
        c["refs"] = []
        for e in c["elems"]:
            if e["kind"] == 0x08:
                xs = [p[0] for p in e["xy"]]
                ys = [p[1] for p in e["xy"]]
                c["bounds"].append((e["layer"], e["dt"], min(xs), min(ys), max(xs), max(ys)))
            elif e["kind"] == 0x0A:
                c["refs"].append((e["sname"], elem_matrix(e)))
            elif e["kind"] == 0x0B:
                # AREF: expand lattice anchor bboxes conservatively
                cols, rows = e["colrow"] or (1, 1)
                pts = e["xy"]
                if len(pts) >= 3 and (cols, rows) != (1, 1):
                    # lattice vectors
                    colv = ((pts[1][0] - pts[0][0]) / cols, (pts[1][1] - pts[0][1]) / cols)
                    rowv = ((pts[2][0] - pts[0][0]) / rows, (pts[2][1] - pts[0][1]) / rows)
                    base = elem_matrix(e)
                    ox, oy = pts[0][0], pts[0][1]
                    for ci in range(cols):
                        for ri in range(rows):
                            dx = colv[0] * ci + rowv[0] * ri
                            dy = colv[1] * ci + rowv[1] * ri
                            m = (base[0], base[1], base[2], base[3], base[4] + dx, base[5] + dy)
                            c["refs"].append((e["sname"], m))
                else:
                    c["refs"].append((e["sname"], elem_matrix(e)))
    flat: dict[tuple, list] = defaultdict(list)
    I = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)

    def walk(name, M):
        c = cells[name]
        for (l, dt, x1, y1, x2, y2) in c["bounds"]:
            flat[(l, dt)].append(tuple(round(v) for v in transform_rect(M, x1, y1, x2, y2)))
        for (sn, Mloc) in c["refs"]:
            walk(sn, compose(M, Mloc))

    walk(cell, I)
    return dict(flat)


# ---------------------------------------------------------------------------
# LEF parsing helpers
# ---------------------------------------------------------------------------

def parse_lef_pins(lef_text: str, macro: str) -> dict[str, list]:
    mi = lef_text.index(f"MACRO {macro}")
    me = lef_text.index(f"END    {macro}")
    body = lef_text[mi:me]
    pbody = body[:body.index("\n   OBS\n")] if "\n   OBS\n" in body else body
    lm = {"met1": (68, 20), "met2": (69, 20), "met3": (70, 20), "met4": (71, 20)}
    pins: dict[str, list] = {}
    for m in re.finditer(r"(?ms)^\s*PIN\s+(\S+)\s*$(.*?)^\s*END\s+\1\s*$", pbody):
        name, ptext = m.group(1), m.group(2)
        cur_layer = None
        rects = []
        for kind, val in re.findall(r"(?m)^\s*(LAYER|RECT)\s+([^;]+);", ptext):
            if kind == "LAYER":
                cur_layer = val.strip()
            else:
                x1, y1, x2, y2 = (float(v) for v in val.split())
                if cur_layer in lm:
                    rects.append((cur_layer, (round(min(x1, x2) * 1000), round(min(y1, y2) * 1000),
                                             round(max(x1, x2) * 1000), round(max(y1, y2) * 1000))))
        pins[name] = rects
    return pins


class SpatialIndex:
    def __init__(self, rects: list, cell: int = 5000):
        self.rects = rects
        self.cell = cell
        idx = defaultdict(list)
        for i, r in enumerate(rects):
            for gx in range(r[0] // cell, r[2] // cell + 1):
                for gy in range(r[1] // cell, r[3] // cell + 1):
                    idx[(gx, gy)].append(i)
        self.idx = idx

    def query(self, x1, y1, x2, y2):
        ids = set()
        c = self.cell
        for gx in range(x1 // c, x2 // c + 1):
            for gy in range(y1 // c, y2 // c + 1):
                ids.update(self.idx.get((gx, gy), ()))
        out = []
        for i in ids:
            r = self.rects[i]
            if r[2] > x1 and r[0] < x2 and r[3] > y1 and r[1] < y2:
                out.append(r)
        return out


def build(flat: dict) -> dict:
    """Return spatial indexes and per-layer rect lists for drawing layers."""
    out = {}
    for name, key in LAYERS.items():
        rects = flat.get(key, [])
        out[name] = SpatialIndex(rects)
    return out


def touch(a, b) -> bool:
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


def same_layer_component(idx: SpatialIndex, seed: tuple, pad: int = 250000) -> set:
    """All same-layer rects connected (touching) to the seed rect."""
    cand = set(idx.query(seed[0] - pad, seed[1] - pad, seed[2] + pad, seed[3] + pad))
    comp = set()
    stack = [seed]
    while stack:
        a = stack.pop()
        if a in comp:
            continue
        comp.add(a)
        for b in cand:
            if b not in comp and touch(a, b):
                stack.append(b)
    return comp


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def pockets_for_pin(name: str, lay: str, pad: tuple, width: int, height: int) -> tuple:
    X1, Y1, X2, Y2 = pad
    if lay == "met4":
        if Y1 < 1000:
            p = (X1 - SRAM_OBS_MX4, 0, X2 + SRAM_OBS_MX4, Y2 + SRAM_OBS_MY4)
        else:
            p = (X1 - SRAM_OBS_MX4, Y1 - SRAM_OBS_MY4, X2 + SRAM_OBS_MX4, height)
    else:
        if X1 < 1000:
            p = (0, Y1 - SRAM_OBS_MY3, X2 + SRAM_OBS_MX3, Y2 + SRAM_OBS_MY3)
        else:
            p = (X1 - SRAM_OBS_MX3, Y1 - SRAM_OBS_MY3, width, Y2 + SRAM_OBS_MY3)
    return (max(0, p[0]), max(0, p[1]), min(width, p[2]), min(height, p[3]))


def access_channel(lay: str, pad: tuple, width: int, height: int) -> tuple:
    """The legal top-level access wire region: pad swept out to the edge."""
    X1, Y1, X2, Y2 = pad
    if lay == "met4":
        if Y1 < 1000:
            return (X1, 0, X2, Y2)
        return (X1, Y1, X2, height)
    if X1 < 1000:
        return (0, Y1, X2, Y2)
    return (X1, Y1, width, Y2)


def dist_rects(a, b) -> int:
    dx = max(b[0] - a[2], a[0] - b[2], 0)
    dy = max(b[1] - a[3], a[1] - b[3], 0)
    return int(round(math.hypot(dx, dy)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lef", type=Path, required=True, help="abstract SRAM LEF (from sanitize_sram_lef)")
    ap.add_argument("--gds", type=Path, required=True, help="real SRAM macro GDS")
    ap.add_argument("--def", dest="routed_def", type=Path, default=None,
                    help="optional routed top DEF to check inside SRAM bboxes")
    ap.add_argument("--cache", type=Path, default=None,
                    help="pickle cache for the flattened GDS")
    args = ap.parse_args(argv)

    t0 = time.time()
    if args.cache and args.cache.is_file():
        flat = pickle.loads(args.cache.read_bytes())
        print(f"loaded flattened GDS cache {args.cache} ({time.time() - t0:.1f}s)")
    else:
        flat = flatten_gds(args.gds, SRAM_MACRO)
        print(f"flattened GDS in {time.time() - t0:.1f}s")
        if args.cache:
            args.cache.write_bytes(pickle.dumps(flat))

    errors = []
    warnings = []

    # Overall GDS bbox
    allx1, ally1, allx2, ally2 = [], [], [], []
    for key in LAYERS.values():
        for r in flat.get(key, []):
            allx1.append(r[0]); ally1.append(r[1]); allx2.append(r[2]); ally2.append(r[3])
    gds_bb = (min(allx1), min(ally1), max(allx2), max(ally2))
    width, height = gds_bb[2] - gds_bb[0], gds_bb[3] - gds_bb[1]

    lef_text = args.lef.read_text()
    size = re.search(r"(?m)^\s*SIZE\s+([0-9.]+)\s+BY\s+([0-9.]+)\s*;", lef_text)
    if not size:
        errors.append("no SIZE in abstract LEF")
    else:
        sw, sh = round(float(size.group(1)) * 1000), round(float(size.group(2)) * 1000)
        if (sw, sh) != (width, height):
            errors.append(f"abstract SIZE {(sw, sh)} != flattened GDS bbox {(width, height)}")
        else:
            print(f"[ok] SIZE matches flattened GDS bbox: {width}x{height} nm")
    if gds_bb[:2] != (0, 0):
        warnings.append(f"GDS bbox origin is {gds_bb[:2]}, not (0,0)")

    spatial = build(flat)
    flat_sets = {name: set(flat.get(key, [])) for name, key in LAYERS.items()}
    pins = parse_lef_pins(lef_text, SRAM_MACRO)
    sig = {n: rs for n, rs in pins.items() if n not in ("vdd", "gnd")}

    # 2. signal pin pads exist exactly in GDS
    missing = []
    for n, rs in sig.items():
        if len(rs) != 1:
            errors.append(f"pin {n}: unexpected {len(rs)} shapes in abstract")
            continue
        lay, r = rs[0]
        if r not in flat_sets[lay]:
            missing.append((n, lay, r))
    if missing:
        errors.append(f"{len(missing)} signal pin pads missing in GDS, e.g. {missing[:3]}")
    else:
        print(f"[ok] all {len(sig)} signal pin pads exist exactly in flattened GDS")

    # 3. power pin rects + hook stripes exist in GDS
    bad_power = 0
    stripes: dict[str, list] = {"vdd": [], "gnd": []}
    for pin in ("vdd", "gnd"):
        for lay, r in pins.get(pin, []):
            if r not in flat_sets[lay]:
                hits = spatial[lay].query(*r)
                cover = [h for h in hits if h[0] <= r[0] and h[1] <= r[1] and h[2] >= r[2] and h[3] >= r[3]]
                if not cover:
                    part = hits
                    if part:
                        warnings.append(f"{pin} {lay} rect {r} only partially covered by GDS ({len(part)} overlaps)")
                    else:
                        errors.append(f"{pin} {lay} rect {r} has no GDS metal at all")
                    bad_power += 1
            if lay == "met3" and r[0] <= 10 and (r[2] - r[0]) >= 300000 and abs((r[3] - r[1]) - 380) < 20:
                stripes[pin].append(r)
    for pin in ("vdd", "gnd"):
        miss = [r for r in stripes[pin] if r not in flat_sets["met3"]]
        if miss:
            errors.append(f"{pin}: {len(miss)} full-width met3 hook stripes missing in GDS, e.g. {miss[:2]}")
    if not bad_power:
        print(f"[ok] vdd/gnd pin rects verified in GDS "
              f"({len(pins.get('vdd', []))} + {len(pins.get('gnd', []))} rects); "
              f"hook stripes vdd={len(stripes['vdd'])} gnd={len(stripes['gnd'])} all exact")

    # 4. access-corridor clearance vs foreign metal
    worst = {}
    corridor_fail = []
    for n, rs in sorted(sig.items()):
        lay, pad = rs[0]
        comp = same_layer_component(spatial[lay], pad)
        pocket = pockets_for_pin(n, lay, pad, width, height)
        chan = access_channel(lay, pad, width, height)
        idx = spatial[lay]
        # search region: pocket inflated by 400 nm (max relevant spacing)
        x1, y1, x2, y2 = pocket
        hits = idx.query(x1 - 450, y1 - 450, x2 + 450, y2 + 450)
        best = 10**9
        best_r = None
        for h in hits:
            if h in comp:
                continue
            d = dist_rects(chan, h)
            if d < best:
                best = d
                best_r = h
        worst[n] = (lay, best, best_r)
        if best < MIN_SAME_LAYER_SPACING_NM:
            corridor_fail.append((n, lay, best, best_r))
    if corridor_fail:
        errors.append(f"{len(corridor_fail)} pins have foreign metal closer than "
                      f"{MIN_SAME_LAYER_SPACING_NM} nm to the access wire, e.g. {corridor_fail[:5]}")
    else:
        gmin = min(v[1] for v in worst.values())
        byside = defaultdict(lambda: 10**9)
        for n, (lay, d, _r) in worst.items():
            X1, Y1, X2, Y2 = sig[n][0][1]
            side = ("bottom" if lay == "met4" and Y1 < 1000 else
                    "top" if lay == "met4" else
                    "left" if X1 < 1000 else "right")
            byside[side] = min(byside[side], d)
        print(f"[ok] access-corridor clearance >= {MIN_SAME_LAYER_SPACING_NM} nm for all pins "
              f"(min {gmin} nm; per side: {dict(byside)})")

    # 5. optional routed DEF check
    if args.routed_def:
        def_errors = check_routed_def(args.routed_def, spatial, sig, width, height)
        errors.extend(def_errors)
        if not def_errors:
            print("[ok] routed DEF: no foreign-metal overlap inside SRAM bboxes")

    if warnings:
        for w in warnings[:10]:
            print(f"[warn] {w}")
        if len(warnings) > 10:
            print(f"[warn] ... {len(warnings) - 10} more")
    print(f"verification done in {time.time() - t0:.1f}s")
    if errors:
        for e in errors[:20]:
            print(f"[FAIL] {e}")
        return 1
    print("PASS: SRAM abstract verified against GDS")
    return 0


def check_routed_def(def_path: Path, spatial: dict, sig: dict, width: int, height: int) -> list:
    """Check regular net wires/vias inside SRAM macro bboxes of a routed DEF.

    Finds all placed SRAM instances, then every wire segment/via intersecting
    each bbox, and reports overlaps with foreign (non-connected-component) GDS
    metal on the same layer.
    """
    text = def_path.read_text()
    errors = []
    # instances
    insts = []
    comp_sec = re.search(r"(?ms)^COMPONENTS\s+\d+\s*;.*?^END COMPONENTS", text)
    if not comp_sec:
        return ["no COMPONENTS section in DEF"]
    for m in re.finditer(
        rf"-\s+(\S+)\s+{re.escape(SRAM_MACRO)}\s+.*?(?:FIXED|PLACED|COVER)\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*(\w+)",
        comp_sec.group(0),
    ):
        insts.append((m.group(1), int(m.group(2)), int(m.group(3))))
    if not insts:
        return [f"no placed {SRAM_MACRO} instances found in DEF"]
    # per-pin same-net components (local coords), lazily
    comp_cache: dict[str, set] = {}

    def pin_comp(pin: str, lay: str, pad: tuple) -> set:
        if pin not in comp_cache:
            comp_cache[pin] = same_layer_component(spatial[lay], pad)
        return comp_cache[pin]

    # parse the DEF VIAS table: name -> {lower, upper, rows, cols, cutsize, cutspacing}
    # entries look like:
    #   - via4_5_... + VIARULE M3M4_PR + CUTSIZE 200 200 + LAYERS met3 via3 met4
    #     + CUTSPACING 200 200 + ENCLOSURE 90 60 100 65 + ROWCOL 1 4 ;
    vias = {}
    vias_sec = re.search(r"(?ms)^VIAS\s+\d+\s*;.*?^END VIAS", text)
    if vias_sec:
        for vm in re.finditer(
            r"-\s+(\S+)\s+\+\s*VIARULE\s+\S+\s+\+\s*CUTSIZE\s+(\d+)\s+(\d+)\s*"
            r"\+\s*LAYERS\s+(\S+)\s+(\S+)\s+(\S+)\s*"
            r"\+\s*CUTSPACING\s+(\d+)\s+(\d+)\s*"
            r"\+\s*ENCLOSURE\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*"
            r"\+\s*ROWCOL\s+(\d+)\s+(\d+)",
            vias_sec.group(0),
        ):
            (name, cw, ch, lower, _cut, upper, csx, csy, eb_x, eb_y, ea_x, ea_y, rows, cols) = vm.groups()
            cw, ch, csx, csy = int(cw), int(ch), int(csx), int(csy)
            eb_x, eb_y, ea_x, ea_y = int(eb_x), int(eb_y), int(ea_x), int(ea_y)
            rows, cols = int(rows), int(cols)
            # total metal extent per layer: cut pitch is center-to-center, then
            # one cut plus (n-1) pitches, plus enclosure on both sides
            ex = cw + (cols - 1) * csx
            ey = ch + (rows - 1) * csy
            vias[name] = {
                "lower": lower,
                "upper": upper,
                "lower_hw": ((ex + 2 * eb_x) // 2, (ey + 2 * eb_y) // 2),
                "upper_hw": ((ex + 2 * ea_x) // 2, (ey + 2 * ea_y) // 2),
            }
    # fixed vias that may appear without a DEF viarule entry (rare); fall back
    # to the canonical sky130 single-cut enclosures (nm, half widths)
    fixed_vias = {
        "M1M2_PR": {"lower": "met1", "upper": "met2", "lower_hw": (165, 165), "upper_hw": (165, 165)},
        "M2M3_PR": {"lower": "met2", "upper": "met3", "lower_hw": (185, 140), "upper_hw": (165, 165)},
        "M3M4_PR": {"lower": "met3", "upper": "met4", "lower_hw": (160, 190), "upper_hw": (165, 165)},
        "M3M4_PR_R": {"lower": "met3", "upper": "met4", "lower_hw": (160, 190), "upper_hw": (165, 165)},
        "M3M4_PR_M": {"lower": "met3", "upper": "met4", "lower_hw": (160, 190), "upper_hw": (165, 165)},
        "M4M5_PR": {"lower": "met4", "upper": "met5", "lower_hw": (590, 590), "upper_hw": (710, 710)},
    }

    def via_shapes(vname: str, x: int, y: int):
        """Return [(layer, rect)] lower/upper enclosure rectangles at (x,y)."""
        info = vias.get(vname) or fixed_vias.get(vname)
        if info is None:
            return []
        out = []
        for key in ("lower", "upper"):
            hx, hy = info[f"{key}_hw"]
            out.append((info[key], (x - hx, y - hy, x + hx, y + hy)))
        return out

    # parse nets and their wires
    nets_sec = re.search(r"(?ms)^NETS\s+\d+\s*;.*?^END NETS", text)
    if not nets_sec:
        return ["no NETS section in DEF"]
    total = 0
    inside = 0
    for nm in re.finditer(r"(?ms)^\s*-\s+(\S+)\s+(.*?)(?=^\s*-\s+\S+\s+|\Z)", nets_sec.group(0)):
        netname, body = nm.group(1), nm.group(2)
        # all macro pins this net connects to (a net may reach several SRAM pins,
        # e.g. the clock tree net connects clk0/clk1 of every SRAM instance)
        mpins = set()
        for pm in re.finditer(r"\(\s*(\S+)\s+(\S+)\s*\)", body):
            if any(pm.group(1).endswith(i[0]) or pm.group(1) == i[0] for i in insts):
                mpins.add(pm.group(2))
        # gather wire segments and vias per layer
        via_events = []
        for wm in re.finditer(
            r"(?:ROUTED|NEW)\s+(met\d)\s+((?:\(\s*[-0-9*]+\s+[-0-9*]+(?:\s+\d+)?\s*\)\s*(?:M\dM\d\S*\s*)?\s*)+)",
            body,
        ):
            lay = wm.group(1)
            pts_raw = re.findall(
                r"\(\s*([-0-9*]+)\s+([-0-9*]+)(?:\s+\d+)?\s*\)\s*(M\dM\d\S*)?",
                wm.group(2),
            )
            x = y = None
            pts = []
            for xs, ys, vname in pts_raw:
                if xs != "*":
                    x = int(xs)
                if ys != "*":
                    y = int(ys)
                pts.append((x, y))
                if vname:
                    via_events.append((vname, x, y))
            if lay not in spatial:
                # e.g. met5: the SRAM GDS has no met5, so nothing to collide with
                continue
            for a, b in zip(pts, pts[1:]):
                total += 1
                for (inst, ix, iy) in insts:
                    # local coords; DEF wires are flush-end (default), so the
                    # rectangle is exactly half-width in every direction.
                    ax, ay = a[0] - ix, a[1] - iy
                    bx, by = b[0] - ix, b[1] - iy
                    hw = LAYER_WIDTH_NM[lay] // 2
                    # flush-end wires: expand only perpendicular to the segment
                    if ax == bx:  # vertical
                        rx1, rx2 = ax - hw, ax + hw
                        ry1, ry2 = min(ay, by), max(ay, by)
                    elif ay == by:  # horizontal
                        rx1, rx2 = min(ax, bx), max(ax, bx)
                        ry1, ry2 = ay - hw, ay + hw
                    else:  # diagonal (should not occur in detailed routing)
                        rx1 = min(ax, bx) - hw
                        rx2 = max(ax, bx) + hw
                        ry1 = min(ay, by) - hw
                        ry2 = max(ay, by) + hw
                    if not (rx2 > 0 and rx1 < width and ry2 > 0 and ry1 < height):
                        continue
                    inside += 1
                    # same-net allowance: every macro pin this net connects to
                    # (wire segments inside the macro legitimately merge into
                    # the pin pad/stub of their own net)
                    allowed = set()
                    for mpin in mpins:
                        if mpin in sig:
                            play, ppad = sig[mpin][0]
                            if play == lay:
                                allowed |= pin_comp(mpin, play, ppad)
                    hits = spatial[lay].query(rx1, ry1, rx2, ry2)
                    foreign = [h for h in hits if h not in allowed and touch((rx1, ry1, rx2, ry2), h)]
                    if foreign:
                        errors.append(
                            f"net {netname} {lay} wire {a}->{b} in {inst} overlaps foreign GDS metal "
                            f"{foreign[:2]}"
                        )
                        if len(errors) > 20:
                            return errors
                    # spacing check: distance to any foreign metal on the same
                    # layer must stay >= 300 nm (met min spacing)
                    seg = (rx1, ry1, rx2, ry2)
                    near = spatial[lay].query(rx1 - MIN_SAME_LAYER_SPACING_NM, ry1 - MIN_SAME_LAYER_SPACING_NM,
                                              rx2 + MIN_SAME_LAYER_SPACING_NM, ry2 + MIN_SAME_LAYER_SPACING_NM)
                    mind = min((dist_rects(seg, h) for h in near if h not in allowed), default=10**9)
                    if mind < MIN_SAME_LAYER_SPACING_NM:
                        errors.append(
                            f"net {netname} {lay} wire {a}->{b} in {inst} violates spacing to foreign GDS metal "
                            f"(min distance {mind} nm < {MIN_SAME_LAYER_SPACING_NM} nm)"
                        )
                        if len(errors) > 20:
                            return errors
        # check via enclosures inside SRAM bboxes
        for vname, vx, vy in via_events:
            for (inst, ix, iy) in insts:
                lx, ly = vx - ix, vy - iy
                if not (0 <= lx <= width and 0 <= ly <= height):
                    continue
                for vlay, (vx1, vy1, vx2, vy2) in via_shapes(vname, lx, ly):
                    if vlay not in spatial:
                        continue
                    if not (vx2 > 0 and vx1 < width and vy2 > 0 and vy1 < height):
                        continue
                    allowed = set()
                    for mpin in mpins:
                        if mpin in sig:
                            play, ppad = sig[mpin][0]
                            if play == vlay:
                                allowed |= pin_comp(mpin, play, ppad)
                    hits = spatial[vlay].query(vx1, vy1, vx2, vy2)
                    foreign = [h for h in hits if h not in allowed and touch((vx1, vy1, vx2, vy2), h)]
                    if foreign:
                        errors.append(
                            f"net {netname} via {vname} at ({vx},{vy}) in {inst} {vlay} enclosure "
                            f"overlaps foreign GDS metal {foreign[:2]}"
                        )
                        if len(errors) > 20:
                            return errors
                    near = spatial[vlay].query(
                        vx1 - MIN_SAME_LAYER_SPACING_NM, vy1 - MIN_SAME_LAYER_SPACING_NM,
                        vx2 + MIN_SAME_LAYER_SPACING_NM, vy2 + MIN_SAME_LAYER_SPACING_NM)
                    mind = min((dist_rects((vx1, vy1, vx2, vy2), h) for h in near if h not in allowed), default=10**9)
                    if mind < MIN_SAME_LAYER_SPACING_NM:
                        errors.append(
                            f"net {netname} via {vname} at ({vx},{vy}) in {inst} {vlay} enclosure "
                            f"violates spacing to foreign GDS metal ({mind} nm)"
                        )
                        if len(errors) > 20:
                            return errors
    print(f"    DEF check: {inside}/{total} segments inside SRAM bboxes")
    return errors


if __name__ == "__main__":
    sys.exit(main())
