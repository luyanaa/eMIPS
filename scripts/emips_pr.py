#!/usr/bin/env python3
"""Modern cross-platform driver for the legacy eMIPS ML401 partial-reconfiguration flow.

The original release shipped 16 Windows batch files under
``eMIPS_Sources/Scripts/`` (removed from the working tree; still available in
the initial git commit) driving the Xilinx ISE 8.2i PR flow for the Virtex-4
ML401 board:

    eMIPS_PR_Top.bat                      -> top   (initial ngdbuild)
    eMIPS_PR_TISA.bat                     -> base  (base routed partition)
    eMIPS_PR_Extension0_<name>.bat        -> ext <name>
    eMIPS_PR_Extension0_<name>_merge.bat  -> merge <name>

This script replaces them with a single config-driven CLI (stdlib-only Python
3): paths resolve from the repository root or CLI options, inputs and tools
are validated before execution, outputs go under ``build/pr/`` (gitignored),
and ``--dry-run`` prints a shell-ready plan without needing ISE installed.

The legacy ISE synthesis outputs and PR bus-macro database are not shipped in
this repository; see ``scripts/README.md`` for the expected input tree and the
current open-source ECP5 alternative (``sim/run_ecp5.sh``).
"""

from __future__ import annotations

import argparse
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent

TOP_NAME = "MIPSPL_FPGA3"
BASE_ROUTED_NCD = f"{TOP_NAME}_BASE_ROUTED.ncd"
TOP_NGC_REL = Path("Top") / f"{TOP_NAME}.ngc"

DEFAULT_UCF = REPO_ROOT / "eMIPS_Sources" / "Contraints" / "mips_fp.ucf"
DEFAULT_SYNTHESIS_DIR = REPO_ROOT / "Synthesis"
DEFAULT_NMC_DIR = REPO_ROOT / "Xilinx_PR_Bus_Macros" / "V4" / "NMC"
DEFAULT_WORK_DIR = REPO_ROOT / "build" / "pr"


@dataclass(frozen=True)
class Extension:
    """One extension0 partition (legacy source: eMIPS_PR_Extension0_*.bat)."""

    name: str
    tag: str

    @property
    def routed_ncd(self) -> str:
        return f"{TOP_NAME}_EXT0_{self.tag}_ROUTED.ncd"

    @property
    def legacy_build_script(self) -> str:
        return f"eMIPS_PR_Extension0_{self.name}.bat"

    @property
    def legacy_merge_script(self) -> str:
        return f"eMIPS_PR_Extension0_{self.name}_merge.bat"


# Order, names and tags mirror the original eMIPS_Sources/Scripts/*.bat files.
EXTENSIONS: Tuple[Extension, ...] = (
    Extension("eBug_hw_watch_2", "EBUGHWW2"),
    Extension("eBug_hw_watch_8", "EBUGHWW8"),
    Extension("load_return", "LR"),
    Extension("mmldiv64", "MMLDIV64"),
    Extension("noext", "NOEXT"),
    Extension("timer", "TIMER"),
    Extension("usart", "USART"),
)
EXTENSION_BY_NAME = {e.name: e for e in EXTENSIONS}


@dataclass(frozen=True)
class Step:
    """One planned action: either a command invocation or a file copy."""

    cwd: Path
    argv: Tuple[str, ...] = ()
    copy: Optional[Tuple[Path, Path]] = None

    def __post_init__(self) -> None:
        if bool(self.argv) == (self.copy is not None):
            raise ValueError("Step requires exactly one of argv or copy")

    def render(self) -> str:
        if self.copy is not None:
            src, dst = self.copy
            body = f"cp {shlex.quote(str(src))} {shlex.quote(str(dst))}"
        else:
            body = shlex.join(self.argv)
        return f"(cd {shlex.quote(str(self.cwd))} && {body})"


@dataclass(frozen=True)
class CommandPlan:
    title: str
    steps: Tuple[Step, ...]
    inputs: Tuple[Path, ...]


@dataclass(frozen=True)
class FlowConfig:
    ucf: Path
    synthesis_dir: Path
    nmc_dir: Path
    work_dir: Path
    static_used: Path

    @property
    def top_ngc(self) -> Path:
        return self.synthesis_dir / TOP_NGC_REL

    @property
    def top_dir(self) -> Path:
        return self.work_dir / "Top"

    @property
    def base_dir(self) -> Path:
        return self.work_dir / "TISA"

    def extension_dir(self, name: str) -> Path:
        return self.work_dir / "Extension0" / name


class FlowError(Exception):
    pass


# ---------------------------------------------------------------------------
# Plan builders (pure command construction; mirrors the legacy .bat commands)


def plan_top(cfg: FlowConfig) -> CommandPlan:
    cwd = cfg.top_dir
    return CommandPlan(
        title="top: initial ngdbuild of MIPSPL_FPGA3 (eMIPS_PR_Top.bat)",
        inputs=(cfg.ucf, cfg.nmc_dir, cfg.top_ngc),
        steps=(
            Step(
                cwd,
                (
                    "ngdbuild",
                    "-uc",
                    str(cfg.ucf),
                    "-sd",
                    str(cfg.nmc_dir),
                    "-modular",
                    "initial",
                    str(cfg.top_ngc),
                ),
            ),
        ),
    )


def plan_base(cfg: FlowConfig) -> CommandPlan:
    cwd = cfg.base_dir
    ucf = str(cfg.ucf)
    return CommandPlan(
        title=(
            "base: build base routed partition -> "
            f"{BASE_ROUTED_NCD} (eMIPS_PR_TISA.bat)"
        ),
        inputs=(cfg.ucf, cfg.nmc_dir, cfg.top_ngc, cfg.synthesis_dir / "TISA"),
        steps=(
            Step(
                cwd,
                (
                    "ngdbuild",
                    "-uc",
                    ucf,
                    "-sd",
                    str(cfg.nmc_dir),
                    "-sd",
                    str(cfg.synthesis_dir / "TISA"),
                    "-modular",
                    "initial",
                    str(cfg.top_ngc),
                ),
            ),
            Step(
                cwd,
                (
                    "map",
                    "-uc",
                    ucf,
                    "-ol",
                    "high",
                    "-pr",
                    "b",
                    "-timing",
                    "-xe",
                    "c",
                    f"{TOP_NAME}.ngd",
                ),
            ),
            Step(
                cwd,
                (
                    "par",
                    "-w",
                    "-uc",
                    ucf,
                    "-ol",
                    "high",
                    "-pl",
                    "high",
                    "-rl",
                    "high",
                    "-xe",
                    "c",
                    f"{TOP_NAME}.ncd",
                    BASE_ROUTED_NCD,
                ),
            ),
        ),
    )


def plan_extension(cfg: FlowConfig, ext: Extension) -> CommandPlan:
    cwd = cfg.extension_dir(ext.name)
    ext_synth = cfg.synthesis_dir / "Extension0" / ext.name
    ucf = str(cfg.ucf)
    return CommandPlan(
        title=(
            f"ext {ext.name}: build extension0 partition -> "
            f"{ext.routed_ncd} ({ext.legacy_build_script})"
        ),
        inputs=(cfg.ucf, cfg.nmc_dir, cfg.top_ngc, ext_synth, cfg.static_used),
        steps=(
            # Legacy: copy ..\..\TISA\static.used arcs.exclude
            Step(cwd, copy=(cfg.static_used, cwd / "arcs.exclude")),
            Step(
                cwd,
                (
                    "ngdbuild",
                    "-uc",
                    ucf,
                    "-sd",
                    str(cfg.nmc_dir),
                    "-sd",
                    str(ext_synth),
                    "-modular",
                    "module",
                    "-active",
                    "extension0",
                    str(cfg.top_ngc),
                ),
            ),
            Step(
                cwd,
                (
                    "map",
                    "-uc",
                    ucf,
                    "-ol",
                    "high",
                    "-pr",
                    "b",
                    "-timing",
                    "-xe",
                    "c",
                    f"{TOP_NAME}.ngd",
                ),
            ),
            Step(
                cwd,
                (
                    "par",
                    "-w",
                    "-uc",
                    ucf,
                    "-ol",
                    "high",
                    "-pl",
                    "high",
                    "-rl",
                    "high",
                    "-xe",
                    "c",
                    f"{TOP_NAME}.ncd",
                    ext.routed_ncd,
                ),
            ),
        ),
    )


def plan_merge(cfg: FlowConfig, ext: Extension) -> CommandPlan:
    cwd = cfg.extension_dir(ext.name)
    base_ncd = cfg.base_dir / BASE_ROUTED_NCD
    ext_ncd = cwd / ext.routed_ncd
    return CommandPlan(
        title=(
            f"merge {ext.name}: PR_VERIFYDESIGN + PR_ASSEMBLE "
            f"({ext.legacy_merge_script})"
        ),
        inputs=(base_ncd, ext_ncd),
        steps=(
            # Legacy merge scripts staged both NCDs in a common merge dir;
            # the extension NCD is already produced in this directory here.
            Step(cwd, copy=(base_ncd, cwd / BASE_ROUTED_NCD)),
            Step(cwd, ("PR_VERIFYDESIGN", BASE_ROUTED_NCD, ext.routed_ncd)),
            Step(cwd, ("PR_ASSEMBLE", BASE_ROUTED_NCD, ext.routed_ncd)),
        ),
    )


# ---------------------------------------------------------------------------
# Helpers


def _extension_names(selector: str) -> List[str]:
    if selector == "all":
        return [e.name for e in EXTENSIONS]
    if selector not in EXTENSION_BY_NAME:
        valid = ", ".join(e.name for e in EXTENSIONS)
        raise KeyError(f"unknown extension '{selector}' (choose from: {valid}, or all)")
    return [selector]


def build_extension_plans(cfg: FlowConfig, command: str, selector: str) -> List[CommandPlan]:
    builder = plan_extension if command == "ext" else plan_merge
    return [builder(cfg, EXTENSION_BY_NAME[name]) for name in _extension_names(selector)]


def render_list() -> str:
    name_width = max(len(e.name) for e in EXTENSIONS)
    lines = [
        "Extensions (extension0 PR partitions):",
    ]
    for ext in EXTENSIONS:
        lines.append(
            f"  {ext.name:<{name_width}}  tag={ext.tag:<9}  "
            f"routed={ext.routed_ncd}  "
            f"({ext.legacy_build_script}, {ext.legacy_merge_script})"
        )
    lines += [
        "",
        f"Base routed partition: {BASE_ROUTED_NCD}",
        "",
        "Commands:",
        "  list                 show this table",
        "  top                  initial ngdbuild only        (eMIPS_PR_Top.bat)",
        "  base                 base partition build         (eMIPS_PR_TISA.bat)",
        "  ext <name>|all       extension partition build    (eMIPS_PR_Extension0_<name>.bat)",
        "  merge <name>|all     PR verify + assemble         (eMIPS_PR_Extension0_<name>_merge.bat)",
    ]
    return "\n".join(lines)


def validate_plans(plans: Sequence[CommandPlan]) -> None:
    missing_inputs: List[Path] = []
    missing_tools: List[str] = []
    seen_tools = set()
    for plan in plans:
        for path in plan.inputs:
            if not path.exists() and path not in missing_inputs:
                missing_inputs.append(path)
        for step in plan.steps:
            if not step.argv:
                continue
            tool = step.argv[0]
            if tool in seen_tools:
                continue
            seen_tools.add(tool)
            if shutil.which(tool) is None:
                missing_tools.append(tool)

    messages: List[str] = []
    if missing_inputs:
        messages.append(
            "missing input(s):\n" + "\n".join(f"  {p}" for p in missing_inputs)
        )
    if missing_tools:
        messages.append(
            "required tool(s) not found on PATH: "
            + ", ".join(missing_tools)
            + "\n  (legacy flow requires Xilinx ISE 8.2i with the PR tools; "
            "use --dry-run to inspect the commands without ISE)"
        )
    if messages:
        messages.append(
            "See scripts/README.md for the expected legacy input tree and options."
        )
        raise FlowError("\n".join(messages))


def execute_plan(plan: CommandPlan, verbose: bool) -> None:
    if verbose:
        print(f"# {plan.title}")
    for step in plan.steps:
        step.cwd.mkdir(parents=True, exist_ok=True)
        if step.copy is not None:
            src, dst = step.copy
            dst.parent.mkdir(parents=True, exist_ok=True)
            if verbose:
                print(f"$ {step.render()}")
            if src.resolve() != dst.resolve():
                shutil.copy2(src, dst)
            continue
        if verbose:
            print(f"$ {step.render()}")
        try:
            rc = subprocess.run(step.argv, cwd=str(step.cwd)).returncode
        except OSError as exc:
            raise FlowError(f"failed to launch {step.argv[0]}: {exc}") from exc
        if rc != 0:
            raise FlowError(
                f"command failed with exit code {rc}: {shlex.join(step.argv)} "
                f"(cwd: {step.cwd})"
            )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="emips_pr.py",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            "Modern replacement for the legacy eMIPS ISE 8.2i PR batch scripts\n"
            "(eMIPS_PR_*.bat: top, base, 7 extensions, merge)."
        ),
        epilog=(
            "The legacy eMIPS_Sources/Scripts/ directory was removed; its original\n"
            "batch files remain available in the initial git commit.\n"
            "Open-source ECP5 alternative (static bitstreams, no runtime PR):\n"
            "  EXT=noext|mmldiv64 bash sim/run_ecp5.sh\n"
            "  EXT=generated EXT_V=/path/to/ext.v bash sim/run_ecp5.sh\n"
            "See scripts/README.md for the expected ISE input tree."
        ),
    )
    parser.add_argument(
        "command",
        choices=("list", "top", "base", "ext", "merge"),
        help="flow step to plan/run",
    )
    parser.add_argument(
        "name",
        nargs="?",
        help="extension name for ext/merge, or 'all'",
    )
    parser.add_argument(
        "--ucf",
        type=Path,
        default=DEFAULT_UCF,
        help=f"constraints file (default: {DEFAULT_UCF})",
    )
    parser.add_argument(
        "--synthesis-dir",
        type=Path,
        default=DEFAULT_SYNTHESIS_DIR,
        help=(
            "legacy ISE synthesis tree containing Top/MIPSPL_FPGA3.ngc, "
            f"TISA/ and Extension0/<name>/ (default: {DEFAULT_SYNTHESIS_DIR})"
        ),
    )
    parser.add_argument(
        "--nmc-dir",
        type=Path,
        default=DEFAULT_NMC_DIR,
        help=f"PR bus-macro NMC directory (default: {DEFAULT_NMC_DIR})",
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=DEFAULT_WORK_DIR,
        help=f"generated outputs/intermediates root (default: {DEFAULT_WORK_DIR})",
    )
    parser.add_argument(
        "--static-used",
        type=Path,
        default=None,
        help=(
            "TISA static.used file copied to arcs.exclude for extension builds "
            "(default: <work-dir>/TISA/static.used)"
        ),
    )
    parser.add_argument(
        "-n",
        "--dry-run",
        action="store_true",
        help="print the planned shell commands and exit (no inputs/tools needed)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="echo commands/copies before executing",
    )
    return parser


def _config_from_args(args: argparse.Namespace) -> FlowConfig:
    work_dir = args.work_dir.expanduser().resolve()
    static_used = (
        args.static_used.expanduser().resolve()
        if args.static_used is not None
        else work_dir / "TISA" / "static.used"
    )
    return FlowConfig(
        ucf=args.ucf.expanduser().resolve(),
        synthesis_dir=args.synthesis_dir.expanduser().resolve(),
        nmc_dir=args.nmc_dir.expanduser().resolve(),
        work_dir=work_dir,
        static_used=static_used,
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "list":
        if args.name is not None:
            parser.error("'list' takes no extension name")
        print(render_list())
        return 0

    cfg = _config_from_args(args)
    if args.command in ("top", "base"):
        if args.name is not None:
            parser.error(f"'{args.command}' takes no extension name")
        plans = [plan_top(cfg)] if args.command == "top" else [plan_base(cfg)]
    else:
        if args.name is None:
            parser.error(f"'{args.command}' requires an extension name (or 'all')")
        try:
            plans = build_extension_plans(cfg, args.command, args.name)
        except KeyError as exc:
            parser.error(str(exc.args[0]))

    if args.dry_run:
        for i, plan in enumerate(plans):
            if i:
                print()
            print(f"# {plan.title}")
            for step in plan.steps:
                print(step.render())
        return 0

    try:
        validate_plans(plans)
        for plan in plans:
            execute_plan(plan, args.verbose)
    except FlowError as exc:
        print(f"emips_pr.py: error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
