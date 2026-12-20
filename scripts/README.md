# Repository build-flow scripts

This directory holds repo-level workflow entry points that modernize the legacy
Windows batch scripts from the original eMIPS release.  The legacy
`eMIPS_Sources/Scripts/` directory has been removed from the working tree (its
original `.bat` files remain available in the initial git commit); the modern
replacements live here at the repository root.

`scripts/` is kept separate from `tools/` (clean-room replacements for the
closed Microsoft tool binaries) and `sim/` (Phase A/B simulation and ECP5
synthesis/simulation scripts).

## `emips_pr.py` — legacy ISE 8.2i PR flow, modernized

The original release shipped 16 `.bat` files under `eMIPS_Sources/Scripts/`
driving the Xilinx ISE 8.2i partial-reconfiguration (PR) flow for the ML401
board (Virtex-4 LX25):

- `ngdbuild → map → par` builds the base routed partition (`MIPSPL_FPGA3_BASE_ROUTED.ncd`)
  and one routed partition per extension0 variant (`MIPSPL_FPGA3_EXT0_<TAG>_ROUTED.ncd`);
- `PR_VERIFYDESIGN` + `PR_ASSEMBLE` merge the base and an extension partition
  into full/partial bitstreams.

`scripts/emips_pr.py` replaces all 16 scripts with one config-driven CLI
(Python 3, stdlib only, cross-platform):

| Legacy script (original `eMIPS_Sources/Scripts/`) | Modern command |
|---|---|
| `eMIPS_PR_Top.bat` | `scripts/emips_pr.py top` |
| `eMIPS_PR_TISA.bat` | `scripts/emips_pr.py base` |
| `eMIPS_PR_Extension0_<name>.bat` | `scripts/emips_pr.py ext <name>` |
| `eMIPS_PR_Extension0_<name>_merge.bat` | `scripts/emips_pr.py merge <name>` |

The 7 extension partitions are encoded in the script's table:

| Extension name | Routed NCD tag |
|---|---|
| `eBug_hw_watch_2` | `EBUGHWW2` |
| `eBug_hw_watch_8` | `EBUGHWW8` |
| `load_return` | `LR` |
| `mmldiv64` | `MMLDIV64` |
| `noext` | `NOEXT` |
| `timer` | `TIMER` |
| `usart` | `USART` |

### Usage

```sh
scripts/emips_pr.py list
scripts/emips_pr.py top --dry-run
scripts/emips_pr.py base --dry-run
scripts/emips_pr.py ext usart --dry-run
scripts/emips_pr.py merge mmldiv64 --dry-run
scripts/emips_pr.py ext all           # build every extension partition
scripts/emips_pr.py merge all         # verify + assemble every extension
```

`ext`/`merge` accept a single extension name or `all`.  `--dry-run` prints a
shell-ready command plan without checking inputs, requiring ISE tools, or
touching the filesystem.

Options:

| Option | Default | Meaning |
|---|---|---|
| `--ucf PATH` | `eMIPS_Sources/Contraints/mips_fp.ucf` | Constraints file (`Contraints` spelling matches the original tree). |
| `--synthesis-dir PATH` | `Synthesis` | Legacy ISE synthesis tree: `Top/MIPSPL_FPGA3.ngc`, `TISA/`, `Extension0/<name>/`. |
| `--nmc-dir PATH` | `Xilinx_PR_Bus_Macros/V4/NMC` | PR bus-macro NMC database include dir. |
| `--work-dir PATH` | `build/pr` | Root for generated intermediates/outputs (gitignored). |
| `--static-used PATH` | `<work-dir>/TISA/static.used` | TISA `static.used` copied to `arcs.exclude` for extension builds. |
| `-n`, `--dry-run` | off | Print planned commands and exit. |
| `-v`, `--verbose` | off | Echo each command/copy before running it. |

### Expected legacy input tree

The ISE synthesis netlists, PR bus-macro database and base `static.used` were
never part of the distributed source tree.  A machine running the full flow
must provide them (override with the options above):

```text
Synthesis/
  Top/MIPSPL_FPGA3.ngc
  TISA/
  Extension0/<name>/
Xilinx_PR_Bus_Macros/V4/NMC/
<work-dir>/TISA/static.used    # presumably produced by the legacy base flow;
                               # place it here or pass --static-used
```

The UCF is in the repo by default (`eMIPS_Sources/Contraints/mips_fp.ucf`).

Outputs under `--work-dir` (default `build/pr/`):

- `top` → `Top/MIPSPL_FPGA3.ngd`
- `base` → `TISA/MIPSPL_FPGA3_BASE_ROUTED.ncd`
- `ext <name>` → `Extension0/<name>/arcs.exclude` and
  `Extension0/<name>/MIPSPL_FPGA3_EXT0_<TAG>_ROUTED.ncd`
- `merge <name>` → copies the base NCD into `Extension0/<name>/`, then runs
  `PR_VERIFYDESIGN` and `PR_ASSEMBLE` there; final full/partial bitstreams are
  produced by ISE in that directory.

### Modernization notes

- Same ISE tool flags, argument order and artifact names as the original
  batch scripts.
- The 16 duplicated Windows scripts collapse into one table-driven CLI, with
  `ext all` / `merge all` conveniences.
- Windows `copy` / `call` become Python file copies / `subprocess` calls;
  working directories are created automatically and inputs/tools are validated
  up front with clear errors instead of opaque tool failures.
- Hardcoded `..\..\..` project-relative paths are replaced by repo-root
  defaults and CLI overrides.
- The legacy merge scripts copied both the base and extension NCDs into a
  common working directory.  In this layout the extension NCD already lives in
  `Extension0/<name>/`, so `merge` only stages the base NCD there before
  running `PR_VERIFYDESIGN` and `PR_ASSEMBLE`.
- The original `.bat` files were removed from `eMIPS_Sources/Scripts/` once
  replaced by this driver; they remain available in the initial git commit.

Runtime prerequisites for actual (non-dry-run) execution: Xilinx ISE 8.2i with
the PR tools `ngdbuild`, `map`, `par`, `PR_VERIFYDESIGN` and `PR_ASSEMBLE` on
`PATH` (Windows, or a host that provides them).  These are not shipped in this
repository.

## Open-source alternative (current board flow)

The reproducible open-source board flow in this repository is Phase B
`MIPSPL_ECP5` on the ULX3S-85F (Yosys `synth_ecp5` → `nextpnr-ecp5` →
`ecppack`), driven by `sim/run_ecp5.sh` and `sim/run_ecp5_sim.sh`:

```sh
EXT=noext bash sim/run_ecp5.sh       # monolithic bitstream, no extension
EXT=mmldiv64 bash sim/run_ecp5.sh    # monolithic bitstream, static mmldiv64 extension
EXT=generated EXT_V=/path/to/extension0.v bash sim/run_ecp5.sh
```

| Legacy ISE PR step | Current open-source ECP5 flow |
|---|---|
| `top` / `base` | Single static image built by `sim/run_ecp5.sh` (`rtl/ecp5/`, ULX3S LPF). |
| `ext noext` | `EXT=noext bash sim/run_ecp5.sh` |
| `ext mmldiv64` | `EXT=mmldiv64 bash sim/run_ecp5.sh` |
| `ext timer`/`usart`/`load_return`/`eBug_hw_watch_*` | Not ported to ECP5; generated extensions use `EXT=generated EXT_V=...`. |
| `merge` (`PR_VERIFYDESIGN`/`PR_ASSEMBLE`, full + partial bitstreams) | Not applicable: the ECP5 flow produces one full static bitstream and has no runtime partial reconfiguration; see `docs/eMIPS_open_flow_port_addendum.md`. |
| `tb/*.bin` test image builds (`tb/mkall.bat` etc.) | `tools/mmchain` rebuilds images on demand (`sim/ensure_test_bin.sh`). |

See `sim/README.md` and `docs/eMIPS_toolchain_port_report.md` for details.
