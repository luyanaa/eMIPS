"""Build test images on demand with tools/mmchain (no checked-in binaries)."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_CACHE: dict[str, tuple[tempfile.TemporaryDirectory, Path, Path]] = {}


def mmchain_image(test: str = "t1") -> tuple[Path, Path]:
    """Return (elf, raw_bin) for a test rebuilt from tb/ sources."""
    if test not in _CACHE:
        td = tempfile.TemporaryDirectory(prefix="emips-mmchain-")
        out = Path(td.name)
        proc = subprocess.run(
            [str(ROOT / "tools" / "mmchain" / "mmchain"),
             "--out-dir", str(out), test],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"mmchain failed for {test}:\n{proc.stdout}\n{proc.stderr}"
            )
        _CACHE[test] = (td, out / "obj" / f"{test}.elf",
                        out / "obj" / f"{test}.bin")
    _, elf, raw = _CACHE[test]
    return elf, raw
