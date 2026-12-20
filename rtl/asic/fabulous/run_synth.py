#!/usr/bin/env python3
"""Synthesize the FABulous eFPGA-top experiment on four PDKs with LibreLane.

The design is generated from an 8x8 FABulous fabric (see README.md):
`eFPGA_top` instantiates the hardened-fabric blackbox `eFPGA` (`eFPGA_inst`)
and three `BlockRAM_1KB` wrappers, each of which instantiates a PDK SRAM macro
through one of the wrappers in `wrappers/`.  This script runs the `Yosys.Synthesis` step of
LibreLane for sky130A, ihp-sg13g2, ihp-sg13cmos5l and gf180mcuD, writing
configs/runs under `--work-dir` (default `build/fabulous_pdk`).

Standard library only; the external `librelane` CLI and its PDK/EDA tools are
required.  The local prefix `~/.nix-profile/bin/librelane` is used if
`librelane` is not on PATH.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
FAB_DIR = HERE / "Fabric"
WRAPPER_DIR = HERE / "wrappers"

BLACKBOX_FILE = HERE / "eFPGA_bb.v"
FABRIC_FILES = (
    "models_pack.v",
    "eFPGA_top.v",
    "eFPGA_Config.v",
    "Frame_Data_Reg.v",
    "Frame_Select.v",
    "config_UART.v",
    "bitbang.v",
    "ConfigFSM.v",
    "BlockRAM_1KB.v",
)

# PDK -> (wrapper file, std-cell library name, LIB corner map, default corner)
# Macro cell names visible in the synthesized netlists:
#   sky130A         -> sram_1rw1r_32_256_8_sky130 (1 instance, native 1RW1R)
#   ihp-sg13g2      -> RM_IHPSG13_2P_256x32_c2_bm_bist (1 instance, 2P)
#   ihp-sg13cmos5l  -> RM_IHPSG13_2P_256x32_c2_bm_bist (1 instance, 2P)
#   gf180mcuD       -> gf180mcu_fd_ip_sram__sram256x8m8wm1 (4 instances, 1RW fallback)
PDK_SPECS = {
    "sky130A": {
        "wrapper": "sram_macro_sky130.v",
        "scl": "sky130_fd_sc_hd",
        "lib_dir": "sky130_fd_sc_hd",
        "libs": {
            "*_tt_025C_1v80": "sky130_fd_sc_hd__tt_025C_1v80.lib",
            "*_ss_100C_1v60": "sky130_fd_sc_hd__ss_100C_1v60.lib",
            "*_ff_n40C_1v95": "sky130_fd_sc_hd__ff_n40C_1v95.lib",
        },
        "default_corner": "nom_tt_025C_1v80",
    },
    "ihp-sg13g2": {
        "wrapper": "sram_macro_ihp.v",
        "scl": "sg13g2_stdcell",
        "lib_dir": "sg13g2_stdcell",
        "libs": {
            "*_typ_1p20V_25C": "sg13g2_stdcell_typ_1p20V_25C.lib",
            "*_fast_1p32V_m40C": "sg13g2_stdcell_fast_1p32V_m40C.lib",
            "*_slow_1p08V_125C": "sg13g2_stdcell_slow_1p08V_125C.lib",
        },
        "default_corner": "nom_typ_1p20V_25C",
    },
    "ihp-sg13cmos5l": {
        "wrapper": "sram_macro_ihp.v",
        "scl": "sg13cmos5l_stdcell",
        "lib_dir": "sg13cmos5l_stdcell",
        "libs": {
            "*_typ_1p20V_25C": "sg13cmos5l_stdcell_typ_1p20V_25C.lib",
            "*_fast_1p32V_m40C": "sg13cmos5l_stdcell_fast_1p32V_m40C.lib",
            "*_slow_1p08V_125C": "sg13cmos5l_stdcell_slow_1p08V_125C.lib",
        },
        "default_corner": "nom_typ_1p20V_25C",
    },
    "gf180mcuD": {
        "wrapper": "sram_macro_gf180.v",
        "scl": "gf180mcu_fd_sc_mcu7t5v0",
        "lib_dir": "gf180mcu_fd_sc_mcu7t5v0",
        "libs": {
            "*_tt_025C_5v00": "gf180mcu_fd_sc_mcu7t5v0__tt_025C_5v00.lib",
            "*_ff_n40C_5v50": "gf180mcu_fd_sc_mcu7t5v0__ff_n40C_5v50.lib",
            "*_ss_125C_4v50": "gf180mcu_fd_sc_mcu7t5v0__ss_125C_4v50.lib",
        },
        "default_corner": "nom_tt_025C_5v00",
        "latch_map": HERE / "Tile" / "include" / "gf180mcuD_latchmap.v",
    },
}


def find_pdk_dir(pdk: str, ciel_root: Path) -> Path:
    """Locate the local CIEL install directory for a PDK variant."""
    direct = ciel_root / pdk
    if direct.exists():
        return direct.resolve()
    candidates = sorted((ciel_root / "ciel").glob(f"*/versions/*/{pdk}"))
    if candidates:
        return candidates[0].resolve()
    raise FileNotFoundError(
        f"PDK variant '{pdk}' not found under {ciel_root}; install it via CIEL or "
        "pass --ciel-root pointing at the Ciel home."
    )


def make_pdk_root(work_dir: Path, pdk_dirs: dict[str, Path]) -> Path:
    pdk_root = work_dir / "pdkroot"
    pdk_root.mkdir(parents=True, exist_ok=True)
    for pdk, pdk_dir in pdk_dirs.items():
        link = pdk_root / pdk
        if link.is_symlink() or link.exists():
            if link.is_symlink() or link.is_file():
                link.unlink()
        if not link.exists():
            link.symlink_to(pdk_dir)
    return pdk_root


def build_config(pdk: str, pdk_dir: Path) -> dict:
    spec = PDK_SPECS[pdk]
    files = []
    for name in FABRIC_FILES:
        files.append(str((FAB_DIR / name).resolve()))
        if name == "eFPGA_top.v":
            # Keep the blackbox declaration next to the top wrapper, matching
            # the earlier experiment's stable Yosys/ABC file order.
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
        "CLOCK_PERIOD": 20.0,
        "SYNTH_CHECKS_ALLOW_TRISTATE": True,
        "ERROR_ON_SYNTH_CHECKS": False,
        # Some local CIEL PDK config.tcl files define CELL_LIBS but not LIB,
        # while LibreLane expects LIB for synthesis/STA; supply it uniformly.
        "LIB": libs,
        "DEFAULT_CORNER": spec["default_corner"],
    }
    if "latch_map" in spec:
        cfg["SYNTH_LATCH_MAP"] = str(spec["latch_map"].resolve())
    return cfg


def summarize(pdk: str, run_dir: Path) -> dict:
    """Extract area/cell/macro facts from the synthesis report."""
    candidates = sorted(run_dir.glob("runs/RUN_*/06-yosys-synthesis/reports/stat.rpt"))
    result = {"pdk": pdk, "run_dir": str(run_dir)}
    if not candidates:
        return result
    stat = candidates[-1].read_text(errors="ignore")
    result["stat_report"] = str(candidates[-1])
    for line in stat.splitlines():
        s = line.strip()
        if s.startswith("Chip area for module"):
            result["chip_area_um2"] = s.split(":", 1)[1].strip()
        if s.endswith(" cells"):
            result["cells"] = s.split()[0]
        if s and s.split()[0].isdigit() and any(
            key in s for key in (
                "eFPGA",
                "sram_1rw1r_32_256_8_sky130",
                "RM_IHPSG13_2P_256x32_c2_bm_bist",
                "gf180mcu_fd_ip_sram__sram256x8m8wm1",
            )
        ):
            result.setdefault("macros", []).append(s)
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--work-dir",
        type=Path,
        default=REPO_ROOT / "build" / "fabulous_pdk",
        help="directory for generated PDK configs and LibreLane runs",
    )
    ap.add_argument(
        "--ciel-root",
        type=Path,
        default=Path.home() / ".ciel",
        help="CIEL home containing local PDK installs (default: ~/.ciel)",
    )
    ap.add_argument(
        "--pdk",
        action="append",
        choices=sorted(PDK_SPECS),
        help="restrict to one or more PDKs (default: all four)",
    )
    ap.add_argument("--librelane", default=None, help="librelane executable path")
    args = ap.parse_args(argv)

    librelane = args.librelane or shutil.which("librelane")
    if not librelane:
        default = Path.home() / ".nix-profile" / "bin" / "librelane"
        if default.exists():
            librelane = str(default)
    if not librelane:
        print(
            "error: librelane not found on PATH and ~/.nix-profile/bin/librelane "
            "does not exist",
            file=sys.stderr,
        )
        return 2

    pdks = args.pdk or ["sky130A", "ihp-sg13g2", "ihp-sg13cmos5l", "gf180mcuD"]
    work_dir = args.work_dir.resolve()
    work_dir.mkdir(parents=True, exist_ok=True)

    pdk_dirs = {pdk: find_pdk_dir(pdk, args.ciel_root) for pdk in pdks}
    pdk_root = make_pdk_root(work_dir, pdk_dirs)

    failed = []
    results = []
    for pdk in pdks:
        pdk_work = work_dir / pdk
        pdk_work.mkdir(parents=True, exist_ok=True)
        config_path = pdk_work / "config.json"
        config_path.write_text(json.dumps(build_config(pdk, pdk_dirs[pdk]), indent=2))
        log = pdk_work / "librelane.log"
        cmd = [
            str(librelane),
            str(config_path),
            "--manual-pdk",
            "--pdk-root",
            str(pdk_root),
            "-p",
            pdk,
            "--to",
            "Yosys.Synthesis",
            "--condensed",
            "--overwrite",
        ]
        print(f"=== {pdk}: synthesizing eFPGA_top ===", flush=True)
        proc = subprocess.run(cmd, cwd=str(pdk_work), text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log.write_text(proc.stdout)
        info = summarize(pdk, pdk_work)
        if proc.returncode != 0:
            failed.append(pdk)
            print(f"FAIL {pdk}: rc={proc.returncode} (log: {log})")
            print("\n".join(proc.stdout.splitlines()[-20:]))
            continue
        info["status"] = "ok"
        results.append(info)
        details = f"cells={info.get('cells', '?')} area={info.get('chip_area_um2', '?')}"
        macros = "; ".join(info.get("macros", []))
        print(f"PASS {pdk}: {details}")
        if macros:
            print(f"     macros: {macros}")
        print(f"     stat: {info.get('stat_report')}")

    (work_dir / "summary.json").write_text(json.dumps(results, indent=2))
    if failed:
        print(f"FAILED PDKs: {', '.join(failed)}", file=sys.stderr)
        return 1
    print(f"All {len(pdks)} PDK syntheses passed; summary: {work_dir / 'summary.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
