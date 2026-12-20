"""m2v-ng: clean-room BBW -> synthesizable eMIPS extension compiler.

The package is intentionally self contained (Python standard library only).
"""

__version__ = "0.1.0"

from .bbw import BbwError, BbwFile, Pattern, parse_bbw
from .compiler import CompileError, BlockPlan, compile_file
from .emit import emit_verilog, build_manifest

__all__ = [
    "__version__",
    "BbwError",
    "BbwFile",
    "Pattern",
    "parse_bbw",
    "CompileError",
    "BlockPlan",
    "compile_file",
    "emit_verilog",
    "build_manifest",
]
