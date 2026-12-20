"""Command-line interface for m2v-ng."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional

from . import __version__
from .bbw import BbwError, parse_bbw
from .compiler import CompileError, BlockPlan, compile_pattern
from .emit import build_manifest, emit_verilog
from .sched import list_schedulers


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="m2v",
        description=(
            "Clean-room BBW -> synthesizable eMIPS extension Verilog compiler. "
            "The generated core module implements the extension0 register/memory/handshake interface."
        ),
    )
    p.add_argument("input", nargs="?", help="input .bbw pattern file")
    p.add_argument("output", nargs="?", help="output Verilog file (default: a.v)")
    p.add_argument("-o", "--output-file", dest="output_opt", help="output Verilog file")
    p.add_argument("-v", "--verbose", action="store_true", help="verbose codegen report")
    p.add_argument("--module", default="ext_id", help="core module name (default: ext_id)")
    p.add_argument(
        "--wrapper-name",
        default="extension0",
        help="extension0-compatible wrapper module name (default: extension0)",
    )
    p.add_argument(
        "--no-wrapper",
        action="store_true",
        help="do not emit the extension0-compatible wrapper module",
    )
    p.add_argument(
        "--scheduler",
        default="sequential",
        help="scheduler implementation (default: sequential; available: "
        + ", ".join(list_schedulers())
        + ")",
    )
    p.add_argument(
        "--manifest",
        default=None,
        help="manifest/report path (default: <output>.manifest.json)",
    )
    p.add_argument(
        "--no-manifest",
        action="store_true",
        help="do not write the JSON manifest",
    )
    p.add_argument(
        "--skip-unsupported",
        action="store_true",
        help="skip patterns that fail to compile instead of failing the whole run",
    )
    p.add_argument("--version", action="version", version=f"m2v-ng {__version__}")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not args.input:
        parser.print_usage(sys.stderr)
        print("m2v: error: an input .bbw file is required", file=sys.stderr)
        return 2
    if args.output and args.output_opt and args.output != args.output_opt:
        print(
            "m2v: error: positional output and -o/--output-file disagree",
            file=sys.stderr,
        )
        return 2
    out_path = args.output_opt or args.output or "a.v"
    manifest_path = args.manifest
    if manifest_path is None and not args.no_manifest:
        manifest_path = out_path + ".manifest.json"

    try:
        bbw = parse_bbw(args.input)
    except BbwError as exc:
        print(f"m2v: error: {exc}", file=sys.stderr)
        return 1

    patterns = bbw.patterns
    if not patterns:
        print(f"m2v: error: {args.input}: no patterns found", file=sys.stderr)
        return 1

    plans: List[BlockPlan] = []
    errors: List[dict] = []
    for idx, pat in enumerate(patterns):
        try:
            plans.append(compile_pattern(pat, idx, args.scheduler))
        except CompileError as exc:
            errors.append(
                {
                    "name": pat.name,
                    "error": str(exc),
                    "offset": exc.offset,
                    "index": idx,
                }
            )
            if not args.skip_unsupported:
                print(f"m2v: error: {exc}", file=sys.stderr)
        except ValueError as exc:
            errors.append({"name": pat.name, "error": str(exc), "offset": None, "index": idx})
            if not args.skip_unsupported:
                print(f"m2v: error: {pat.name}: {exc}", file=sys.stderr)

    # Re-index plans when skipping unsupported patterns so block prefixes stay
    # contiguous and unique.
    if args.skip_unsupported and errors:
        failed_indices = {e.get("index") for e in errors}
        reindexed: List[BlockPlan] = []
        new_idx = 0
        for pat_idx, pat in enumerate(patterns):
            if pat_idx in failed_indices:
                continue
            reindexed.append(compile_pattern(pat, new_idx, args.scheduler))
            new_idx += 1
        plans = reindexed

    if errors and not args.skip_unsupported:
        if manifest_path and not args.no_manifest:
            try:
                manifest = build_manifest(
                    plans,
                    bbw_path=args.input,
                    module_name=args.module,
                    wrapper_name=None if args.no_wrapper else args.wrapper_name,
                    scheduler_name=args.scheduler,
                    errors=errors,
                )
                manifest["status"] = "failed"
                with open(manifest_path, "w", encoding="utf-8") as fh:
                    json.dump(manifest, fh, indent=2, sort_keys=False)
                    fh.write("\n")
            except OSError:
                pass
        return 1
    if not plans:
        print("m2v: error: no supported patterns to emit", file=sys.stderr)
        return 1

    wrapper_name = None if args.no_wrapper else args.wrapper_name
    if wrapper_name == args.module:
        print(
            "m2v: error: --wrapper-name must differ from --module",
            file=sys.stderr,
        )
        return 2

    try:
        verilog = emit_verilog(
            plans,
            module_name=args.module,
            wrapper_name=wrapper_name,
            include_wrapper=wrapper_name is not None,
            source_path=args.input,
        )
    except (ValueError, KeyError) as exc:
        print(f"m2v: error: code generation failed: {exc}", file=sys.stderr)
        return 1

    try:
        parent = os.path.dirname(os.path.abspath(out_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(verilog)
    except OSError as exc:
        print(f"m2v: error: could not write {out_path}: {exc}", file=sys.stderr)
        return 1

    manifest = build_manifest(
        plans,
        bbw_path=args.input,
        module_name=args.module,
        wrapper_name=wrapper_name,
        scheduler_name=args.scheduler,
        errors=errors,
    )
    manifest["status"] = "ok" if not errors else "ok-with-skipped-patterns"
    if manifest_path and not args.no_manifest:
        try:
            with open(manifest_path, "w", encoding="utf-8") as fh:
                json.dump(manifest, fh, indent=2, sort_keys=False)
                fh.write("\n")
        except OSError as exc:
            print(f"m2v: error: could not write manifest {manifest_path}: {exc}", file=sys.stderr)
            return 1

    if args.verbose:
        print(f"m2v-ng {__version__}: wrote {out_path}")
        if manifest_path and not args.no_manifest:
            print(f"  manifest: {manifest_path}")
        print(f"  core module: {args.module}; wrapper: {wrapper_name or '(none)'}")
        for plan in plans:
            print(
                f"  pattern {plan.name!r}: opcode=0x{plan.opcode:02x} "
                f"instructions={len(plan.decoded)} fsm_states={len(plan.states)} "
                f"schedule_cycles={plan.schedule.total_cycles}"
            )
        for err in errors:
            print(f"  skipped {err['name']!r}: {err['error']}")
    else:
        for err in errors:
            print(f"m2v: warning: skipped {err['name']!r}: {err['error']}", file=sys.stderr)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
