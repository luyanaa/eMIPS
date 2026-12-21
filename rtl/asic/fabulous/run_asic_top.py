#!/usr/bin/env python3
"""Run the sky130A LibreLane top-level ASIC flow for FABulous eFPGA_top.

Inputs (expected after FABulous GDS hardening):
  - rtl/asic/fabulous/Fabric/macro/final_views/{lef,gds,...} for the stitched
    `eFPGA` fabric macro (run_gds.sh all);
  - the sky130A PDK SRAM macro views for sram_1rw1r_32_256_8_sky130.

The top wrapper (`Fabric/eFPGA_top.v`) is synthesized with `eFPGA` as a
blackbox and each `BlockRAM_1KB` mapped through `fabulous_sram_macro` to a
sky130 SRAM macro (three instances on the 8x8 fabric), then placed/routed with
LibreLane's Classic flow using explicit `MACROS` entries and manual floorplan
placement for all hard macros.

Default stops at `Magic.StreamOut` (GDS/LEF output); pass `--to <STEP>` to stop
earlier or `--to full` to run the complete Classic flow (DRC/LVS included).

The sky130 SRAM macro views are replaced by a GDS-derived routing abstract
(see `sanitize_sram_lef` / the module-level comment): the installed CIEL LEF
has a wrong SIZE (376.48x446.235 vs. the real 377.1x447.14 um GDS bbox) and
an incomplete detailed OBS with zero met4 shapes, which let top-level routes
cut through the macro interior (1070 KLayout DRC items).  The abstract keeps
the exact, GDS-verified pin pads, corrects SIZE, and models the interior as
solid met1..met4 blockages minus pin-access pockets.

The flow adds a verified SRAM power hook: the sky130 SRAM macro exposes dense
0.38-um met3/met4 power stripes that cannot take a met4-met5 via4 directly.
A post-PDNG Tcl patch extends selected full-width met3 vdd/gnd stripes from
each SRAM macro into the 100-um gap on the left and drops one fixed M3M4_PR
via3 onto each crossing with the matching full-height met4 VPWR/VGND stripes
there (and overlaps 1 um back into the unchanged macro stripe).  Vias are not
tiled: overlapping M3M4_PR enclosures violate via3 cut spacing, and
Magic/KLayout normalize coincident cut geometry differently (false XOR diffs).
PDN violations are therefore errors, not waived.

SPEF extraction and post-PnR MCSTA are enabled using LibreLane 3.0.14's
`extract_parasitics -ext_model_file` RCX script (the Nix OpenROAD build lacks
the newer `set_extraction_rules_file` command used by LibreLane 3.1 only).
The stitched fabric macro still has no characterised liberty timing model and
is black-boxed for STA.

Magic DRC is disabled: full-GDS flat DRC hangs for hours at this size and
maglef-only DRC only checks LEF OBS shapes (spurious violations while missing
real ones).  Signoff relies on flat full-GDS KLayout DRC plus Netgen LVS.

Standard library only; requires the external `librelane` CLI and local PDK.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

from run_synth import (
    BLACKBOX_FILE,
    FAB_DIR,
    FABRIC_FILES,
    PDK_SPECS,
    REPO_ROOT,
    WRAPPER_DIR,
    find_pdk_dir,
    make_pdk_root,
)

SRAM_MACRO = "sram_1rw1r_32_256_8_sky130"
EFPGA_MACRO = "eFPGA"
EFPGA_INSTANCE = "eFPGA_inst"


def lef_macro_size(lef_path: Path, macro_name: str) -> tuple[float, float]:
    """Return (width, height) of a macro from a LEF file."""
    text = lef_path.read_text(errors="ignore")
    match = re.search(rf"(?m)^\s*MACRO\s+{re.escape(macro_name)}\s*$", text)
    if not match:
        raise ValueError(f"MACRO {macro_name!r} not found in {lef_path}")
    size = re.search(
        r"(?m)^\s*SIZE\s+([0-9.]+)\s+BY\s+([0-9.]+)\s*;", text[match.start() :]
    )
    if not size:
        raise ValueError(f"SIZE not found for {macro_name!r} in {lef_path}")
    return float(size.group(1)), float(size.group(2))


def find_fabric_views(
    final_views: Path, macro_name: str
) -> tuple[Path, Path, float, float]:
    """Find LEF/GDS views and dimensions for the stitched fabric macro."""
    lef_dir = final_views / "lef"
    gds_dir = final_views / "gds"
    lefs = sorted(lef_dir.glob("*.lef"))
    gdses = sorted(gds_dir.glob("*.gds"))
    if not lefs:
        raise FileNotFoundError(f"no LEF views under {lef_dir}")
    if not gdses:
        raise FileNotFoundError(f"no GDS views under {gds_dir}")

    lef = next(
        (
            p
            for p in lefs
            if re.search(
                rf"(?m)^\s*MACRO\s+{re.escape(macro_name)}\s*$",
                p.read_text(errors="ignore"),
            )
        ),
        None,
    )
    if lef is None:
        lef = next((p for p in lefs if p.stem == macro_name), lefs[0])
    gds = next((p for p in gdses if p.stem == macro_name), gdses[0])
    # Use the macro name actually present in the selected LEF; some flows
    # emit a top module/macro with a slightly different name.
    hit = re.search(r"(?m)^\s*MACRO\s+(\S+)\s*$", lef.read_text(errors="ignore"))
    actual_name = hit.group(1) if hit else macro_name
    width, height = lef_macro_size(lef, actual_name)
    return lef, gds, width, height


# ---------------------------------------------------------------------------
# GDS-derived SRAM abstract
# ---------------------------------------------------------------------------
#
# The CIEL `sky130_sram_macros` LEF for sram_1rw1r_32_256_8_sky130 is not a
# usable routing abstract for this flow:
#   * its SIZE (376.48 x 446.235 um) does not match the real GDS bbox
#     (377.1 x 447.14 um), so macros are placed on a wrong footprint;
#   * its detailed OBS has zero met4 shapes and stops short of the die edges
#     on met1..met3, so the router freely wires through the macro interior.
#     The merged top GDS then violates DRC inside the SRAMs (measured: 1070
#     KLayout DRC items in the SRAM areas, all router metal vs. internal
#     macro metal).
# The replacement abstract keeps the (GDS-verified) exact pin shapes and the
# vdd/gnd power-pin detail, corrects SIZE to the GDS bbox, and models the
# interior as solid met1..met4 blockages minus narrow access pockets around
# each signal pin.  Pocket margins are the minimum proven to give OpenROAD
# DRT pin access against the wide-metal spacing of the solid blockage
# (met4 vertical/horizontal spacing table jumps 0.3 -> 0.4 um against a
# wide blockage): MX4/MY4=400/300 nm for met4 bottom/top pins and
# MX3/MY3=300/400 nm for met3 left/right pins, verified by a single-macro
# route test of all 121 pins and by scripts/verify_sram_abstract.py against
# the flattened real GDS.  No met5 OBS is added: the SRAM has no met5 in GDS.
#
# The GDS record parsing below is a minimal, stdlib-only GDSII reader used to
# measure the macro bounding box (only; no shape flattening is needed here).

# Pocket margins (nm) around each signal pin pad cut out of the solid OBS.
SRAM_OBS_MX4 = 400  # met4 pins: horizontal clearance to solid blockage wall
SRAM_OBS_MY4 = 300  # met4 pins: extension into the macro (line-end spacing)
SRAM_OBS_MX3 = 300  # met3 pins: extension into the macro (line-end spacing)
SRAM_OBS_MY3 = 400  # met3 pins: vertical clearance to solid blockage wall


def _gds_parse(path: Path) -> dict[str, dict]:
    """Parse a GDSII file into {cell_name: {'bounds', 'refs'}}.

    'bounds' are (layer, dt, x1, y1, x2, y2) of BOUNDARY/PATH/BOX shape
    bounding boxes in the cell's local units (database units, nm here);
    'refs' are (cell_name, transform_matrix) for SREF instances (AREFs are
    expanded to their first+last anchor bbox).  Stdlib only.
    """
    import struct  # local import: only needed for GDS parsing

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
        if ln < 4 or i > n:
            raise ValueError(f"truncated GDS record at {i}: {path}")
        if rt == 0x05:  # BGNSTR
            elem = None
        elif rt == 0x06:  # STRNAME
            name = payload.rstrip(b"\0").decode("ascii", errors="replace")
            cur = {"bounds": [], "refs": []}
            cells[name] = cur
        elif rt == 0x07:  # ENDSTR
            cur = None
        elif rt in (0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x2D):  # BOUNDARY/PATH/SREF/AREF/TEXT/BOX
            elem = {
                "kind": rt,
                "layer": 0,
                "dt": 0,
                "xy": [],
                "sname": None,
                "strans": 0,
                "mag": 1.0,
                "angle": 0.0,
                "width": 0,
                "colrow": None,
            }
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
        elif rt == 0x11:  # ENDEL
            if cur is not None and elem is not None:
                if elem["kind"] in (0x08, 0x09, 0x2D) and elem["xy"]:
                    xs = [p[0] for p in elem["xy"]]
                    ys = [p[1] for p in elem["xy"]]
                    pad = abs(elem["width"]) // 2 if elem["kind"] == 0x09 else 0
                    cur["bounds"].append(
                        (elem["layer"], elem["dt"],
                         min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)
                    )
                elif elem["kind"] in (0x0A, 0x0B) and elem["sname"]:
                    cur["refs"].append((elem["sname"], _gds_elem_matrix(elem), elem))
            elem = None
        elif rt == 0x04:  # ENDLIB
            break
    return cells


def _gds_elem_matrix(elem: dict) -> tuple[float, float, float, float, float, float]:
    """Affine transform (a, b, c, d, tx, ty): (x,y)->(ax+by+tx, cx+dy+ty)."""
    tx, ty = elem["xy"][0] if elem["xy"] else (0.0, 0.0)
    m = elem["mag"] or 1.0
    rad = math.radians(elem["angle"])
    ca = round(math.cos(rad), 12)
    sa = round(math.sin(rad), 12)
    if elem["strans"] & 0x8000:  # reflect about x-axis before rotation
        a, b, c, d = m * ca, m * sa, m * sa, -m * ca
    else:
        a, b, c, d = m * ca, -m * sa, m * sa, m * ca
    return (a, b, c, d, float(tx), float(ty))


def _gds_compose(
    A: tuple, B: tuple
) -> tuple[float, float, float, float, float, float]:
    a1, b1, c1, d1, tx1, ty1 = A
    a2, b2, c2, d2, tx2, ty2 = B
    return (
        a1 * a2 + b1 * c2,
        a1 * b2 + b1 * d2,
        c1 * a2 + d1 * c2,
        c1 * b2 + d1 * d2,
        a1 * tx2 + b1 * ty2 + tx1,
        c1 * tx2 + d1 * ty2 + ty1,
    )


def _gds_transform_rect(M: tuple, x1: float, y1: float, x2: float, y2: float) -> tuple[float, float, float, float]:
    a, b, c, d, tx, ty = M
    xs, ys = [], []
    for x, y in ((x1, y1), (x1, y2), (x2, y1), (x2, y2)):
        xs.append(a * x + b * y + tx)
        ys.append(c * x + d * y + ty)
    return (min(xs), min(ys), max(xs), max(ys))


def gds_cell_bbox(path: Path, cell_name: str) -> tuple[int, int, int, int]:
    """Hierarchical bounding box of a GDS cell in database units (nm)."""
    cells = _gds_parse(path)
    if cell_name not in cells:
        raise ValueError(f"cell {cell_name!r} not found in {path}")
    memo: dict[str, tuple | None] = {}

    def bbox(name: str):
        if name in memo:
            return memo[name]
        c = cells.get(name)
        bb = None
        if c is not None:
            for _l, _dt, x1, y1, x2, y2 in c["bounds"]:
                r = (x1, y1, x2, y2)
                bb = r if bb is None else (
                    min(bb[0], r[0]), min(bb[1], r[1]), max(bb[2], r[2]), max(bb[3], r[3]))
            for sn, M, elem in c["refs"]:
                cb = bbox(sn)
                if cb is None:
                    continue
                if elem.get("colrow"):
                    # AREF: bbox spans first..last replicated origin
                    cols, rows = elem["colrow"]
                    pts = elem["xy"] if len(elem["xy"]) >= 3 else [(0, 0)] * 3
                    # untransformed lattice corners
                    ax = [(pts[0]), pts[1], pts[2]]
                    seen = None
                    for cx in ax:
                        # lattice points given relative; transform each corner bbox
                        lx, ly = cx[0], cx[1]
                        r = _gds_transform_rect(M, cb[0] + lx, cb[1] + ly, cb[2] + lx, cb[3] + ly)
                        seen = r if seen is None else (
                            min(seen[0], r[0]), min(seen[1], r[1]), max(seen[2], r[2]), max(seen[3], r[3]))
                    r = seen
                else:
                    r = _gds_transform_rect(M, *cb)
                if r is not None:
                    bb = r if bb is None else (
                        min(bb[0], r[0]), min(bb[1], r[1]), max(bb[2], r[2]), max(bb[3], r[3]))
        memo[name] = bb
        return bb

    bb = bbox(cell_name)
    if bb is None:
        raise ValueError(f"empty cell bbox for {cell_name!r} in {path}")
    return tuple(round(v) for v in bb)


def _obs_complement(
    bbox: tuple[int, int, int, int], pockets: list[tuple[int, int, int, int]]
) -> list[tuple[int, int, int, int]]:
    """Bbox-minus-pockets as a rectangle cover (x/y guillotine grid)."""
    x1, y1, x2, y2 = bbox
    xs = sorted({x1, x2, *[p[0] for p in pockets], *[p[2] for p in pockets]})
    ys = sorted({y1, y2, *[p[1] for p in pockets], *[p[3] for p in pockets]})
    xs = [v for v in xs if x1 <= v <= x2]
    ys = [v for v in ys if y1 <= v <= y2]
    out = []
    for j in range(len(ys) - 1):
        ya, yb = ys[j], ys[j + 1]
        if yb <= ya:
            continue
        ymid = (ya + yb) / 2.0
        iv = []
        for p in pockets:
            if p[1] < ymid < p[3]:
                iv.append((max(x1, p[0]), min(x2, p[2])))
        iv.sort()
        merged = []
        for a, bnd in iv:
            if bnd <= a:
                continue
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], bnd))
            else:
                merged.append((a, bnd))
        cur = x1
        for a, bnd in merged:
            if a > cur:
                out.append((cur, ya, a, yb))
            cur = max(cur, bnd)
        if cur < x2:
            out.append((cur, ya, x2, yb))
    return out


def sanitize_sram_lef(src: Path, dst: Path, gds: Path) -> Path:
    """Write the GDS-derived routing abstract for the sky130 SRAM macro.

    Keeps the source LEF's exact pin geometry (verified against GDS), fixes
    legacy m1..m5 layer names and the macro SIZE, and replaces the detailed
    but wrong/incomplete OBS with solid met1..met4 blockages minus pin-access
    pockets.  See the module-level comment block for rationale and margins.
    """
    text = src.read_text()
    fixed = re.sub(r"(?m)^(\s*LAYER\s+)m([1-5])(\s*;)", r"\1met\2\3", text)
    leftover = re.findall(r"(?m)^\s*LAYER\s+m[1-5]\s*;", fixed)
    if leftover:
        raise ValueError(f"unmapped legacy LEF layers remain in {src}: {leftover[:3]}")
    if fixed == text:
        raise ValueError(f"expected legacy m1..m5 layers in {src}, none found")

    bx1, by1, bx2, by2 = gds_cell_bbox(gds, SRAM_MACRO)
    if (bx1, by1) != (0, 0):
        raise ValueError(f"{SRAM_MACRO} GDS origin is not (0,0): {(bx1, by1)}")
    width, height = bx2, by2  # nm database units

    # Extract the macro body and its pin section (before OBS).
    mi = fixed.index(f"MACRO {SRAM_MACRO}")
    me = fixed.index(f"END    {SRAM_MACRO}")
    body = fixed[mi:me]
    obs_pos = body.index("\n   OBS\n")
    head = body[:obs_pos]

    # Correct SIZE to the real GDS footprint.
    head, nsub = re.subn(
        r"(?m)^(\s*SIZE\s+)[0-9.]+\s+BY\s+[0-9.]+\s*;",
        lambda m: f"{m.group(1)}{width / 1000.0:.3f} BY {height / 1000.0:.3f} ;",
        head,
    )
    if nsub != 1:
        raise ValueError(f"SIZE line not found in {src}")

    # Parse signal pin pads (single-rect met3/met4 pins; vdd/gnd stay as-is).
    pin_pockets: dict[str, list[tuple[int, int, int, int]]] = {"met3": [], "met4": []}
    npins = 0
    for pm in re.finditer(r"(?ms)^\s*PIN\s+(\S+)\s*$(.*?)^\s*END\s+\1\s*$", head):
        name, ptext = pm.group(1), pm.group(2)
        if name in ("vdd", "gnd"):
            continue
        # Rebuild ordered (layer, rect) pairs from the PORT.
        cur_layer = None
        shapes = []
        for kind, val in re.findall(r"(?m)^\s*(LAYER|RECT)\s+([^;]+);", ptext):
            if kind == "LAYER":
                cur_layer = val.strip()
            else:
                x1, y1, x2, y2 = (float(v) for v in val.split())
                shapes.append((cur_layer, min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)))
        if len(shapes) != 1:
            raise ValueError(f"unexpected pin {name} shape count {len(shapes)} in {src}")
        lay, x1, y1, x2, y2 = shapes[0]
        if lay not in ("met3", "met4"):
            raise ValueError(f"unexpected pin {name} layer {lay} in {src}")
        X1, Y1, X2, Y2 = (round(v * 1000) for v in (x1, y1, x2, y2))
        if lay == "met4":
            if Y1 < 1000:  # bottom edge pin
                p = (X1 - SRAM_OBS_MX4, 0, X2 + SRAM_OBS_MX4, Y2 + SRAM_OBS_MY4)
            else:  # top edge pin
                p = (X1 - SRAM_OBS_MX4, Y1 - SRAM_OBS_MY4, X2 + SRAM_OBS_MX4, height)
        else:
            if X1 < 1000:  # left edge pin
                p = (0, Y1 - SRAM_OBS_MY3, X2 + SRAM_OBS_MX3, Y2 + SRAM_OBS_MY3)
            else:  # right edge pin
                p = (X1 - SRAM_OBS_MX3, Y1 - SRAM_OBS_MY3, width, Y2 + SRAM_OBS_MY3)
        p = (max(0, p[0]), max(0, p[1]), min(width, p[2]), min(height, p[3]))
        pin_pockets[lay].append(p)
        npins += 1
    if npins != 121:
        raise ValueError(f"expected 121 signal pins in {src}, found {npins}")

    bbox = (0, 0, width, height)
    obs_layers: dict[str, list[tuple[int, int, int, int]]] = {
        "met1": [bbox],
        "met2": [bbox],
        "met3": _obs_complement(bbox, pin_pockets["met3"]),
        "met4": _obs_complement(bbox, pin_pockets["met4"]),
    }
    lines = [head.rstrip("\n"), "   OBS"]
    for lay in ("met1", "met2", "met3", "met4"):
        lines.append(f"   LAYER  {lay} ;")
        for x1, y1, x2, y2 in obs_layers[lay]:
            lines.append(
                f"      RECT  {x1 / 1000.0:.3f} {y1 / 1000.0:.3f} {x2 / 1000.0:.3f} {y2 / 1000.0:.3f} ;"
            )
    lines.append("   END")
    newbody = "\n".join(lines) + "\n"
    newtext = fixed[:mi] + newbody + fixed[me:]

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(newtext)
    return dst


def sky130_sram_views(
    pdk_dir: Path, work_dir: Path
) -> tuple[Path, Path, dict[str, list[str]]]:
    root = pdk_dir / "libs.ref" / "sky130_sram_macros"
    lef_src = root / "lef" / f"{SRAM_MACRO}.lef"
    gds = root / "gds" / f"{SRAM_MACRO}.gds"
    lib_dir = root / "lib"
    libs = {
        "*_tt_025C_1v80": [str(lib_dir / f"{SRAM_MACRO}_TT_1p8V_25C.lib")],
        "*_ss_100C_1v60": [str(lib_dir / f"{SRAM_MACRO}_SS_1p8V_25C.lib")],
        "*_ff_n40C_1v95": [str(lib_dir / f"{SRAM_MACRO}_FF_1p8V_25C.lib")],
    }
    for path in [lef_src, gds, *(Path(p) for ps in libs.values() for p in ps)]:
        if not path.is_file():
            raise FileNotFoundError(f"missing sky130 SRAM macro view: {path}")
    lef = sanitize_sram_lef(lef_src, work_dir / f"{SRAM_MACRO}.fixed.lef", gds)
    return lef, gds, libs


def sram_power_strap_rows(
    lef_path: Path, macro_name: str
) -> dict[str, list[tuple[float, float]]]:
    """Return ranked met3 power-stripe candidates for the SRAM PDN hook.

    The OpenRAM sky130 1KB SRAM macro's `vdd`/`gnd` pins contain thousands of
    dense met3/met4 power-grid shapes.  Only full-width horizontal met3 stripes
    that reach the macro's left (x=0) edge are useful for a top-level hook: a
    met3 extension can run from the 100-um gap on the left into the macro edge
    without crossing any other power/ground met4 stripe, and a fixed via3 fits
    on the 0.38-um stripe (via4 on met4 would not).  All such stripes are
    returned in a spread-first order (farthest-point from the macro centre) so
    the post-PDN Tcl patch can skip rows whose gap crossing collides with an
    existing standard-cell rail via stack and still pick well-distributed
    hooks across the full macro height.
    """
    text = lef_path.read_text(errors="ignore")
    macro = re.search(
        rf"(?ms)^\s*MACRO\s+{re.escape(macro_name)}\s*$(.*?)^\s*END\s+{re.escape(macro_name)}\s*$",
        text,
    )
    if not macro:
        raise ValueError(f"MACRO {macro_name!r} not found in {lef_path}")
    body = macro.group(1)

    candidates: dict[str, list[tuple[float, float]]] = {}
    for pin in ("vdd", "gnd"):
        pm = re.search(
            rf"(?ms)^\s*PIN\s+{pin}\s*$(.*?)^\s*END\s+{pin}\s*$", body
        )
        if not pm:
            raise ValueError(f"PIN {pin!r} not found in {macro_name} LEF")
        cur_layer: str | None = None
        rows: set[tuple[float, float]] = set()
        for kind, value in re.findall(
            r"(?m)^\s*(LAYER|RECT)\s+([^;]+);", pm.group(1)
        ):
            if kind == "LAYER":
                cur_layer = value.strip()
                continue
            if cur_layer != "met3":
                continue
            x1, y1, x2, y2 = (float(v) for v in value.split())
            # Full-width horizontal stripe starting at the left macro boundary.
            if x1 <= 0.01 and (x2 - x1) >= 300.0 and abs((y2 - y1) - 0.38) < 0.02:
                rows.add((round(y1, 2), round(y2, 2)))
        if not rows:
            raise ValueError(
                f"no full-width met3 {pin} stripes found in {macro_name} LEF"
            )
        candidates[pin] = sorted(rows)

    def _spread_order(rows: list[tuple[float, float]]) -> list[tuple[float, float]]:
        remaining = list(rows)
        if not remaining:
            return []
        mid = (remaining[0][0] + remaining[-1][1]) / 2.0
        out = [min(remaining, key=lambda r: abs((r[0] + r[1]) / 2.0 - mid))]
        remaining.remove(out[0])
        while remaining:
            nxt = max(
                remaining,
                key=lambda r: min(abs(r[0] - o[0]) for o in out),
            )
            out.append(nxt)
            remaining.remove(nxt)
        return out

    return {pin: _spread_order(rows) for pin, rows in candidates.items()}


def write_top_pdn_configs(
    work_dir: Path,
    sram_lef: Path,
    sram_instances: list[str],
    sram_locs: list[list[float]],
) -> tuple[Path, Path]:
    """Write the custom PDN_CFG and post-pdngen SRAM power-hook patch."""
    rows = sram_power_strap_rows(sram_lef, SRAM_MACRO)
    patch_path = work_dir / "sram_pdn_patch.tcl"
    cfg_path = work_dir / "pdn_cfg.tcl"

    patch = [
        "# AUTO-GENERATED by run_asic_top.py -- SRAM met3 power hook to gap grid.",
        "proc _sram_gap_stripe_x {netname macro_x} {",
        "    set block [ord::get_db_block]",
        "    set net [$block findNet $netname]",
        '    if {$net eq "NULL" || $net eq ""} { error "net $netname missing" }',
        '    set best_x "" ; set best_dist 1e30',
        "    foreach sw [$net getSWires] {",
        "        foreach w [$sw getWires] {",
        "            if {[$w isVia]} { continue }",
        '            set lyr "" ; catch {set lyr [[$w getTechLayer] getName]}',
        '            if {$lyr ne "met4"} { continue }',
        "            set dx [expr {[$w xMax] - [$w xMin]}]",
        "            set dy [expr {[$w yMax] - [$w yMin]}]",
        "            if {$dx < 1000 || $dy < 1000000} { continue }",
        "            set xc [expr {([$w xMin] + [$w xMax]) / 2}]",
        "            if {$xc >= $macro_x} { continue }",
        "            set dist [expr {abs($macro_x - $xc)}]",
        "            if {$dist < $best_dist} { set best_x $xc ; set best_dist $dist }",
        "        }",
        "    }",
        '    if {$best_x eq ""} { error "no full-height met4 $netname stripe left of $macro_x" }',
        "    return $best_x",
        "}",
        "proc _sram_collect_met3_shapes {} {",
        "    set shapes {}",
        "    set block [ord::get_db_block]",
        "    foreach net [$block getNets] {",
        "        foreach sw [$net getSWires] {",
        "            foreach w [$sw getWires] {",
        "                if {[$w isVia]} { continue }",
        '                set lyr "" ; catch {set lyr [[$w getTechLayer] getName]}',
        '                if {$lyr ne "met3"} { continue }',
        "                lappend shapes [list [$w xMin] [$w yMin] [$w xMax] [$w yMax]]",
        "            }",
        "        }",
        "    }",
        "    return $shapes",
        "}",
        "proc _sram_met3_conflict {x1 y1 x2 y2 clearance} {",
        "    foreach r $::sram_met3_shapes {",
        "        foreach {rx1 ry1 rx2 ry2} $r { break }",
        "        if {$rx2 + $clearance <= $x1 || $rx1 - $clearance >= $x2} { continue }",
        "        if {$ry2 + $clearance <= $y1 || $ry1 - $clearance >= $y2} { continue }",
        "        return 1",
        "    }",
        "    return 0",
        "}",
        "proc add_sram_strap {netname macro_x macro_y y1 y2} {",
        "    set block [ord::get_db_block]",
        "    set tech [ord::get_db_tech]",
        "    set vx [_sram_gap_stripe_x $netname $macro_x]",
        "    set gy1 [expr {$macro_y + $y1}]",
        "    set gy2 [expr {$macro_y + $y2}]",
        '    if {[expr {($gy1 + $gy2) % 2}] != 0} { error "odd hook midpoint: $gy1..$gy2" }',
        "    set yc [expr {($gy1 + $gy2) / 2}]",
        "    set x1 [expr {$vx - 950}]",
        "    set x2 [expr {$macro_x + 1000}]",
        "    # Keep hooks on one macro at least 3 um apart in y (routing room).",
        "    if {[info exists ::sram_hook_yc($macro_x)]} {",
        "        foreach oyc $::sram_hook_yc($macro_x) {",
        "            if {abs($yc - $oyc) < 3000} {",
        '                puts "sram_pdn_patch: SKIP $netname macro_x=$macro_x y=$gy1..$gy2 (near hook yc=$oyc)"',
        "                return 0",
        "            }",
        "        }",
        "    }",
        "    # Keep met3 spacing to existing gap rail via-stack pads (met3 rule 0.30 um; 0.32 margin).",
        "    if {[_sram_met3_conflict $x1 $gy1 $x2 $gy2 320]} {",
        '        puts "sram_pdn_patch: SKIP $netname macro_x=$macro_x y=$gy1..$gy2 (met3 conflict)"',
        "        return 0",
        "    }",
        "    set net [$block findNet $netname]",
        "    set sw [lindex [$net getSWires] 0]",
        "    set l3 [$tech findLayer met3]",
        "    set via [$tech findVia M3M4_PR]",
        "    # Extend the macro's full-width met3 stripe 1 um into the macro edge,",
        "    # overlap the gap's full-height met4 grid stripe, and drop one fixed",
        "    # M3M4_PR via centered on the stripe intersection.  Do not tile or",
        "    # overlap vias here: overlapping M3M4_PR enclosures/cuts are a via3",
        "    # cut-spacing DRC violation, and Magic/KLayout normalize coincident",
        "    # cut geometry differently, which produces false XOR differences.",
        "    odb::dbSBox_create $sw $l3 $x1 $gy1 $x2 $gy2 STRIPE",
        "    odb::dbSBox_create $sw $via $vx $yc STRIPE",
        "    lappend ::sram_met3_shapes [list $x1 $gy1 $x2 $gy2]",
        "    lappend ::sram_hook_yc($macro_x) $yc",
        '    puts "sram_pdn_patch: ADD $netname macro_x=$macro_x gap_stripe_x=$vx y=$gy1..$gy2 yc=$yc"',
        "    return 1",
        "}",
        "proc add_sram_hooks {netname macro_x macro_y max_hooks rows} {",
        "    set n 0",
        "    foreach row $rows {",
        "        if {$n >= $max_hooks} { break }",
        "        incr n [add_sram_strap $netname $macro_x $macro_y [lindex $row 0] [lindex $row 1]]",
        "    }",
        '    puts "sram_pdn_patch: $netname macro_x=$macro_x added $n hook(s)"',
        '    if {$n < 4} { error "only $n $netname hooks for macro at x=$macro_x; need >= 4" }',
        "}",
        "set ::sram_met3_shapes [_sram_collect_met3_shapes]",
        "catch {array unset ::sram_hook_yc}",
    ]
    for inst, (x, y) in zip(sram_instances, sram_locs):
        x_dbu = round(x * 1000)
        y_dbu = round(y * 1000)
        patch.append(f"# {inst} @ ({x:.3f}, {y:.3f})")
        for pin, netname in (("vdd", "VPWR"), ("gnd", "VGND")):
            row_list = " ".join(
                f"{{{round(y1 * 1000)} {round(y2 * 1000)}}}"
                for y1, y2 in rows[pin]
            )
            patch.append(
                f"add_sram_hooks {netname} {x_dbu} {y_dbu} 5 {{{row_list}}}"
            )
    patch_path.write_text("\n".join(patch) + "\n")

    cfg_path.write_text(
        "\n".join(
            [
                "# AUTO-GENERATED by run_asic_top.py -- default PDN + SRAM hook.",
                "source [file join $::env(SCRIPTS_DIR) openroad common pdn_cfg.tcl]",
                'if { [info commands ::_top_real_pdngen] eq "" } {',
                "    rename ::pdngen ::_top_real_pdngen",
                "    proc ::pdngen {args} {",
                "        set r [uplevel 1 [linsert $args 0 ::_top_real_pdngen]]",
                f"        uplevel #0 [list source {{{patch_path.as_posix()}}}]",
                "        return $r",
                "    }",
                "}",
                "",
            ]
        )
    )
    return cfg_path, patch_path


def build_config(
    final_views: Path,
    pdk: str,
    pdk_dir: Path,
    work_dir: Path,
    clock_period: float,
) -> tuple[dict, dict]:
    if pdk != "sky130A":
        raise NotImplementedError("run_asic_top.py currently supports sky130A only")

    spec = PDK_SPECS[pdk]
    fab_lef, fab_gds, fab_w, fab_h = find_fabric_views(final_views, EFPGA_MACRO)
    # Fail early if the stitched macro views are from a different fabric size
    # (for example a stale 4x4 macro against the 8x8 eFPGA_top wrapper).
    top_text = (FAB_DIR / "eFPGA_top.v").read_text(errors="ignore")
    lef_text = fab_lef.read_text(errors="ignore")
    eFPGA_inst = re.search(r"(?s)eFPGA\s+eFPGA_inst\s*\((.*?)\);", top_text)
    if not eFPGA_inst:
        raise ValueError("eFPGA_inst instance not found in Fabric/eFPGA_top.v")
    top_pins = set(re.findall(r"\.(Tile_[A-Za-z0-9_]+)\s*\(", eFPGA_inst.group(1)))
    missing = sorted(pin for pin in top_pins if f"PIN {pin}" not in lef_text)
    if missing:
        raise ValueError(
            f"stitched fabric LEF {fab_lef} does not match Fabric/eFPGA_top.v: "
            f"missing {len(missing)} pin(s), e.g. {missing[:3]}. "
            "Regenerate tile/fabric views with run_gds.sh stitch/all."
        )
    sram_lef, sram_gds, sram_libs = sky130_sram_views(pdk_dir, work_dir)
    sram_w, sram_h = lef_macro_size(sram_lef, SRAM_MACRO)

    # Derive the SRAM instance names from the generated top wrapper: every
    # BlockRAM_1KB instance contains `memory_cell.u_macro` after flattening.
    bram_wrappers = re.findall(r"(?m)^\s*BlockRAM_1KB\s+(\w+)\s*\(", top_text)
    if not bram_wrappers:
        raise ValueError("no BlockRAM_1KB instances found in Fabric/eFPGA_top.v")
    sram_instances = [f"{name}.memory_cell.u_macro" for name in bram_wrappers]

    # The stitched eFPGA macro has its config/RAM pins along its left edge, so
    # leave a wide strip on the left for the configuration standard cells.
    # (With only a ~20 um strip, global placement packed 64 edfxtp config flops
    # into ~100% density and OpenROAD DPL failed with DPL-0036.)
    left_margin = 150.0
    right_margin = 40.0
    margin_y = 30.0
    gap = 100.0
    sram_gap = 20.0
    sram_stack_h = len(sram_instances) * sram_h + max(0, len(sram_instances) - 1) * sram_gap
    die_w = math.ceil((left_margin + right_margin + gap + fab_w + sram_w) / 10.0) * 10.0
    die_h = math.ceil((2 * margin_y + max(fab_h, sram_stack_h)) / 10.0) * 10.0
    fab_loc = [left_margin, margin_y]
    sram_locs = [
        [left_margin + fab_w + gap, margin_y + i * (sram_h + sram_gap)]
        for i in range(len(sram_instances))
    ]
    pdn_cfg, _pdn_patch = write_top_pdn_configs(
        work_dir, sram_lef, sram_instances, sram_locs
    )

    files = []
    for name in FABRIC_FILES:
        files.append(str((FAB_DIR / name).resolve()))
        if name == "eFPGA_top.v":
            files.append(str(BLACKBOX_FILE.resolve()))
    files.append(str((WRAPPER_DIR / spec["wrapper"]).resolve()))

    lib_base = pdk_dir / "libs.ref" / spec["lib_dir"] / "lib"
    libs = {}
    for corner, filename in spec["libs"].items():
        lib = lib_base / filename
        if not lib.is_file():
            raise FileNotFoundError(f"missing PDK liberty file: {lib}")
        libs[corner] = [str(lib)]

    cfg = {
        "DESIGN_NAME": "eFPGA_top",
        "VERILOG_FILES": files,
        "CLOCK_PORT": "CLK",
        "CLOCK_PERIOD": clock_period,
        "SYNTH_CHECKS_ALLOW_TRISTATE": True,
        "ERROR_ON_SYNTH_CHECKS": False,
        "LIB": libs,
        "DEFAULT_CORNER": "nom_tt_025C_1v80",
        "STA_CORNERS": [
            "nom_tt_025C_1v80",
            "max_ss_100C_1v60",
            "min_ff_n40C_1v95",
        ],
        "PAD_LIBS": {},
        "PAD_LEFS": [],
        "PAD_GDS": [],
        "PAD_VERILOG_MODELS": [],
        # LibreLane 3.0.14's RCX script uses extract_parasitics -ext_model_file,
        # which this Nix OpenROAD supports; enable SPEF + post-PnR MCSTA.
        "RUN_SPEF_EXTRACTION": True,
        "RUN_MCSTA": True,
        "RUN_IRDROP_REPORT": False,
        # Magic's own DRC step is meaningless here: a full-GDS flat DRC of a
        # design this size hangs for hours, and with maglef-only abstracts
        # Magic would only check LEF OBS shapes (which bear no relation to
        # the real macro internals) -- it reported 15k+ spurious violations
        # while missing real ones.  KLayout DRC (flat, full GDS) and Netgen
        # LVS below are the authoritative signoff checks.
        "RUN_MAGIC_DRC": False,
        # Magic reports the intentional SRAM PDN hook straps (met3 strips that
        # extend exactly 1 um into the macro over its real met3 power stripes,
        # see the post-pdngen hook patch) as "illegal overlap of obsm3 and
        # metal3", because the abstract necessarily models the macro interior
        # as solid OBS (the straps intentionally touch real metal under that
        # OBS).  These are 30 false positives by construction; flat KLayout
        # DRC on the real merged GDS is clean and Netgen LVS passes.  Waive.
        "ERROR_ON_ILLEGAL_OVERLAPS": False,
        # Two antenna violations (met1 partial side-area ratio ~1.4x) survived
        # the default 3 DRT repair iterations on SRAM-output nets whose diode
        # cannot be placed next to the macro pin.  Give repair more margin and
        # iterations; any residue is documented as accepted risk.
        "GRT_ANTENNA_REPAIR_MARGIN": 30,
        "GRT_ANTENNA_REPAIR_ITERS": 5,
        "DRT_ANTENNA_REPAIR_MARGIN": 30,
        "DRT_ANTENNA_REPAIR_ITERS": 6,
        # Connect the sky130 SRAM macro's vdd/gnd pins to the VPWR/VGND grid,
        # then extend selected macro met3 stripes to the gap met4 stripes and
        # bind them with fixed vias in the post-pdngen patch.
        "PDN_CONNECT_MACROS_TO_GRID": True,
        "PDN_MACRO_CONNECTIONS": [
            "Inst_BlockRAM_.*u_macro VPWR VGND vdd gnd",
        ],
        "PDN_CFG": str(pdn_cfg.resolve()),
        "ERROR_ON_PDN_VIOLATIONS": True,
        "FP_SIZING": "absolute",
        "DIE_AREA": [0.0, 0.0, die_w, die_h],
        "CORE_AREA": [10.0, 10.0, die_w - 10.0, die_h - 10.0],
        "MACROS": {
            EFPGA_MACRO: {
                "gds": [str(fab_gds.resolve())],
                "lef": [str(fab_lef.resolve())],
                "instances": {
                    EFPGA_INSTANCE: {"location": fab_loc, "orientation": "N"}
                },
            },
            SRAM_MACRO: {
                "gds": [str(sram_gds.resolve())],
                "lef": [str(sram_lef.resolve())],
                "lib": sram_libs,
                "instances": {
                    name: {"location": loc, "orientation": "N"}
                    for name, loc in zip(sram_instances, sram_locs)
                },
            },
        },
    }
    info = {
        "die_w": die_w,
        "die_h": die_h,
        "fabric_size": [fab_w, fab_h],
        "sram_size": [sram_w, sram_h],
        "fabric_loc": fab_loc,
        "sram_locs": sram_locs,
        "fabric_lef": str(fab_lef),
        "fabric_gds": str(fab_gds),
    }
    return cfg, info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pdk", default="sky130A", choices=["sky130A"])
    ap.add_argument(
        "--final-views",
        type=Path,
        default=REPO_ROOT / "rtl" / "asic" / "fabulous" / "Fabric" / "macro" / "final_views",
        help="stitched fabric final_views directory (default: project Fabric/macro/final_views)",
    )
    ap.add_argument(
        "--work-dir",
        type=Path,
        default=REPO_ROOT / "build" / "fabulous_asic_top",
        help="directory for generated config, logs and LibreLane runs",
    )
    ap.add_argument(
        "--ciel-root",
        type=Path,
        default=Path.home() / ".ciel",
        help="CIEL home containing local PDKs",
    )
    ap.add_argument("--librelane", default=None, help="librelane executable path")
    ap.add_argument("--clock-period", type=float, default=40.0)
    ap.add_argument(
        "--to",
        default="Magic.StreamOut",
        help="LibreLane --to step (default: Magic.StreamOut; use 'full' for all steps)",
    )
    args = ap.parse_args(argv)

    librelane = args.librelane or shutil.which("librelane")
    if not librelane:
        default = Path.home() / ".nix-profile" / "bin" / "librelane"
        if default.exists():
            librelane = str(default)
    if not librelane:
        print("error: librelane not found", file=sys.stderr)
        return 2

    if not args.final_views.is_dir():
        print(
            f"error: stitched fabric final_views not found: {args.final_views}\n"
            "Run rtl/asic/fabulous/run_gds.sh all first.",
            file=sys.stderr,
        )
        return 1

    pdk_dir = find_pdk_dir(args.pdk, args.ciel_root)
    work_dir = args.work_dir.resolve()
    work_dir.mkdir(parents=True, exist_ok=True)
    pdk_root = make_pdk_root(work_dir, {args.pdk: pdk_dir})

    cfg, info = build_config(args.final_views, args.pdk, pdk_dir, work_dir, args.clock_period)
    config_path = work_dir / "config.json"
    config_path.write_text(json.dumps(cfg, indent=2))
    (work_dir / "layout.json").write_text(json.dumps(info, indent=2))
    print(
        "eFPGA_top layout: die "
        f"{info['die_w']:.1f} x {info['die_h']:.1f} um, "
        f"eFPGA {info['fabric_size'][0]:.2f} x {info['fabric_size'][1]:.2f} um @ {info['fabric_loc']}, "
        f"SRAM x{len(info['sram_locs'])} {info['sram_size'][0]:.2f} x {info['sram_size'][1]:.2f} um @ {info['sram_locs']}"
    )

    cmd = [
        str(librelane),
        str(config_path),
        "--manual-pdk",
        "--pdk-root",
        str(pdk_root),
        "-p",
        args.pdk,
        "--condensed",
        "--overwrite",
    ]
    if args.to and args.to != "full":
        cmd += ["--to", args.to]
    log_path = work_dir / "librelane.log"
    print("Running:", " ".join(cmd))
    proc = subprocess.run(cmd, cwd=str(work_dir), text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    log_path.write_text(proc.stdout)
    if proc.returncode != 0:
        print(f"FAIL eFPGA_top ASIC top flow: rc={proc.returncode} (log: {log_path})")
        print("\n".join(proc.stdout.splitlines()[-40:]))
        return proc.returncode

    runs = sorted(work_dir.glob("runs/RUN_*"))
    run_dir = runs[-1] if runs else None
    print(f"PASS eFPGA_top ASIC top flow; log: {log_path}")
    if run_dir:
        print(f"     run dir: {run_dir}")
        for gds in sorted(run_dir.rglob("*.gds"))[-5:]:
            print(f"     gds: {gds}")
        metrics = sorted(run_dir.rglob("metrics.json"))
        if metrics:
            print(f"     metrics: {metrics[-1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
