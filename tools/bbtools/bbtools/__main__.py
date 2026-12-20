"""Module entry point: `python3 -m bbtools <tool> [args...]`."""
from __future__ import annotations

import os
import sys

from .commands import COMMANDS, dispatch


def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    argv = list(argv)
    if not argv or argv[0] in ("-h", "--help"):
        print("bbtools-ng tools: " + ", ".join(sorted(COMMANDS)))
        print("Usage: python3 -m bbtools <tool> [args...]")
        return 0
    tool = argv[0]
    if tool not in COMMANDS:
        # If invoked through a symlink named after a tool, treat first arg as
        # tool argument.
        prog = os.path.basename(sys.argv[0])
        if prog in COMMANDS:
            return dispatch(prog, argv)
        return dispatch(tool, argv[1:])
    return dispatch(tool, argv[1:])


def _tool_main(tool: str):
    return dispatch(tool, sys.argv[1:])


def bbfind_main():
    raise SystemExit(_tool_main("bbfind"))


def bbdump_main():
    raise SystemExit(_tool_main("bbdump"))


def bbmatch_main():
    raise SystemExit(_tool_main("bbmatch"))


def bbsort_main():
    raise SystemExit(_tool_main("bbsort"))


def bbselect_main():
    raise SystemExit(_tool_main("bbselect"))


def bbcat_main():
    raise SystemExit(_tool_main("bbcat"))


def bbmerge_main():
    raise SystemExit(_tool_main("bbmerge"))


def bbuniq_main():
    raise SystemExit(_tool_main("bbuniq"))


def bbrewrite_main():
    raise SystemExit(_tool_main("bbrewrite"))


def bbsprof_main():
    raise SystemExit(_tool_main("bbsprof"))


if __name__ == "__main__":
    raise SystemExit(main())
