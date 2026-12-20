#!/usr/bin/env python3
"""Create a local CIEL-style PDK root alias for FABulous/LibreLane.

FABulous 2.3.1's ``check_pdk`` calls CIEL and expects a directory layout::

    <root>/ciel/<family>/versions/<hash>/<variant>

where ``<hash>`` is the hash recommended by the installed LibreLane/CIEL
version.  If the same PDK is already installed under a different local hash,
this helper creates a symlink alias (and the ``current`` marker and top-level
``<variant>`` symlink) so FABulous runs entirely offline without downloading a
second copy of the PDK.

The helper never modifies ``~/.ciel``; all links are created under
``--work-dir``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

FAMILY_BY_PDK = {
    "sky130A": "sky130",
    "sky130B": "sky130",
    "ihp-sg13g2": "ihp-sg13",
    "ihp-sg13cmos5l": "ihp-sg13",
    "gf180mcuA": "gf180mcu",
    "gf180mcuB": "gf180mcu",
    "gf180mcuC": "gf180mcu",
    "gf180mcuD": "gf180mcu",
}


def find_local_version_dir(ciel_root: Path, family: str, pdk: str) -> Path:
    """Resolve the local CIEL version directory containing ``<pdk>``."""
    direct = ciel_root / pdk
    if direct.exists() and (direct / "libs.ref").exists():
        # ~/.ciel/<pdk> is typically a symlink into ciel/<family>/versions/<hash>/<pdk>
        resolved = direct.resolve()
        if resolved.name == pdk:
            return resolved.parent
        return resolved

    versions_root = ciel_root / "ciel" / family / "versions"
    if not versions_root.is_dir():
        raise FileNotFoundError(
            f"CIEL family directory not found: {versions_root}; install the PDK "
            "via CIEL first or pass --ciel-root."
        )
    candidates = sorted(versions_root.glob(f"*/{pdk}"))
    if not candidates:
        raise FileNotFoundError(
            f"PDK variant '{pdk}' not found under {versions_root}."
        )
    return candidates[-1].resolve().parent


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pdk", required=True, choices=sorted(FAMILY_BY_PDK))
    ap.add_argument(
        "--hash",
        dest="pdk_hash",
        required=True,
        help="Recommended/expected hash FABulous should see (e.g. for LibreLane 3.1rc1).",
    )
    ap.add_argument(
        "--work-dir",
        required=True,
        type=Path,
        help="Directory to populate with the offline CIEL-style PDK root.",
    )
    ap.add_argument(
        "--ciel-root",
        type=Path,
        default=Path.home() / ".ciel",
        help="Existing CIEL home containing the installed PDKs (default: ~/.ciel).",
    )
    args = ap.parse_args(argv)

    pdk = args.pdk
    family = FAMILY_BY_PDK[pdk]
    source_version = find_local_version_dir(args.ciel_root, family, pdk)
    if not (source_version / pdk).is_dir():
        raise FileNotFoundError(
            f"Resolved source version {source_version} does not contain '{pdk}'."
        )

    work_dir = args.work_dir.resolve()
    family_root = work_dir / "ciel" / family
    versions_root = family_root / "versions"
    versions_root.mkdir(parents=True, exist_ok=True)

    alias = versions_root / args.pdk_hash
    if alias.is_symlink() or alias.exists():
        if alias.is_symlink() or alias.is_file():
            alias.unlink()
        else:
            raise RuntimeError(
                f"Refusing to replace non-symlink directory {alias}; remove it first."
            )
    # Prefer a relative link when source is under the same work tree, otherwise
    # an absolute link (the source lives in ~/.ciel).
    alias.symlink_to(source_version.resolve())

    current = family_root / "current"
    current.write_text(args.pdk_hash + "\n")

    # Expose every variant present in the version directory at the root, matching
    # what ciel.manage.enable() would create.
    for child in sorted(source_version.iterdir()):
        if not child.is_dir() or not (child / "libs.ref").is_dir():
            continue
        link = work_dir / child.name
        if link.is_symlink() or link.is_file():
            link.unlink()
        elif link.exists():
            continue
        link.symlink_to(Path("ciel") / family / "versions" / args.pdk_hash / child.name)

    print(f"CIEL-style root ready: {work_dir}")
    print(f"  source : {source_version}")
    print(f"  alias  : {alias} -> {source_version.resolve()}")
    print(f"  export FAB_PDK_ROOT={work_dir}")
    print(f"  export FAB_PDK={pdk}")
    print(f"  export FAB_PDK_HASH={args.pdk_hash}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
