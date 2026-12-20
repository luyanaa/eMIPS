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

This is a bring-up driver, not a signoff flow: the local Nix OpenROAD 26Q3
build lacks `set_extraction_rules_file`, so RCX/SPEF and IRDrop are disabled
exactly as in gds_override_sky130.yaml, and the stitched fabric macro has no
characterised liberty timing model yet.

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


def sanitize_sram_lef(src: Path, dst: Path) -> Path:
    """Map OpenRAM's legacy m1..m5 LEF layer names onto met1..met5.

    The CIEL `sky130_sram_macros` LEF for sram_1rw1r_32_256_8_sky130 uses Magic
    layer names (`m3`, `m4`), while the standard-cell tech LEF and LibreLane
    use `met3`, `met4`.  OpenROAD/GRT otherwise sees macro pins with undefined
    layers and fails with GRT-0029.  Write a corrected copy into the work dir
    without modifying the installed PDK.
    """
    text = src.read_text()
    fixed = re.sub(r"(?m)^(\s*LAYER\s+)m([1-5])(\s*;)", r"\1met\2\3", text)
    leftover = re.findall(r"(?m)^\s*LAYER\s+m[1-5]\s*;", fixed)
    if leftover:
        raise ValueError(f"unmapped legacy LEF layers remain in {src}: {leftover[:3]}")
    if fixed == text:
        raise ValueError(f"expected legacy m1..m5 layers in {src}, none found")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(fixed)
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
    lef = sanitize_sram_lef(lef_src, work_dir / f"{SRAM_MACRO}.fixed.lef")
    return lef, gds, libs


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
        "STA_CORNERS": ["nom_tt_025C_1v80"],
        "PAD_LIBS": {},
        "PAD_LEFS": [],
        "PAD_GDS": [],
        "PAD_VERILOG_MODELS": [],
        "RUN_SPEF_EXTRACTION": False,
        # Without RCX there is no SPEF, so STAPostPNR cannot run; mid-PnR STA
        # still reports setup/hold metrics.
        "RUN_MCSTA": False,
        "RUN_IRDROP_REPORT": False,
        # Connect the sky130 SRAM macro's vdd/gnd pins to the VPWR/VGND grid.
        "PDN_CONNECT_MACROS_TO_GRID": True,
        "PDN_MACRO_CONNECTIONS": [
            "Inst_BlockRAM_.*u_macro VPWR VGND vdd gnd",
        ],
        # OpenROAD PSM cannot physically connect the SRAM macro's dense
        # 0.38-um-wide met3/met4 power ports to the met4/met5 grid (via4 is
        # 0.8 um, wider than those stripes). Keep the logically hooked grid
        # but defer PSM violations instead of failing the bring-up flow; final
        # tapeout must replace this with a verified macro power hook/LVS.
        "ERROR_ON_PDN_VIOLATIONS": False,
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
