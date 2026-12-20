"""Verilog and manifest emission for m2v-ng."""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from .bbw import BbwFile
from .compiler import BlockPlan, FsState, REG_READ_WAIT_STATES
from . import __version__


# Canonical extension interface port table, copied from the public port list of
# eMIPS_Sources/Extensions/black_box/extension0_black_box.v (names, directions,
# widths only; this is a clean-room interface description).
INPUT_PORTS: List[Tuple[str, Optional[int]]] = [
    ("BAT_EN_IN", None),
    ("BYTES", 2),
    ("CLK", None),
    ("EN", None),
    ("ENEXT", None),
    ("EXCEXT", None),
    ("EXTCLK_EN", None),
    ("EXTNOP_EX", None),
    ("EXTNOP_MA", None),
    ("GR", None),
    ("INSTR", 32),
    ("LDEXT", None),
    ("MADDR_IN", 32),
    ("MDATA_IN", 32),
    ("MDATA_VLD_IN", None),
    ("OE_IN", None),
    ("PC", 32),
    ("PCLK", None),
    ("RDREG1DATA", 32),
    ("RDREG2DATA", 32),
    ("RDREG3DATA", 32),
    ("RDREG4DATA", 32),
    ("REGEMPTY", None),
    ("REGFULL", None),
    ("REGRDY", None),
    ("REGWRITE1_RG", None),
    ("REGWRITE2_RG", None),
    ("RESET", None),
    ("SRT", None),
    ("WE_IN", None),
    ("WRDATA1_RG", 32),
    ("WRDATA2_RG", 32),
    ("WRREG1_RG", 5),
    ("WRREG2_RG", 5),
    ("RX", None),
]

OUTPUT_PORTS: List[Tuple[str, Optional[int]]] = [
    ("ACK", None),
    ("BLS_OUT", None),
    ("DNE_OUT", None),
    ("EXC", None),
    ("EXC_OUT", None),
    ("EXTADD", 32),
    ("HLS_OUT", None),
    ("INT_OUT", None),
    ("MADDR_OUT", 32),
    ("MDATA_OUT", 32),
    ("MLOCK_OUT", None),
    ("MOE_OUT", None),
    ("MWE_OUT", None),
    ("MY_ADDR_OUT", None),
    ("PCNEXT", None),
    ("PI", None),
    ("PRESENT_OUT", None),
    ("PRIVILEGE_OUT", None),
    ("RDREG1", 5),
    ("RDREG2", 5),
    ("RDREG3", 5),
    ("RDREG4", 5),
    ("REGWRITE1", None),
    ("REGWRITE2", None),
    ("REMA", None),
    ("REWB", None),
    ("RI", None),
    ("RNL_OUT", None),
    ("WANT_INTR_OUT", None),
    ("WRDATA1", 32),
    ("WRDATA2", 32),
    ("TX", None),
    ("fspecial", None),
]


def _port_decls(indent: str = "  ") -> str:
    lines: List[str] = []
    for name, width in INPUT_PORTS:
        decl = f"input [{width - 1}:0] {name}" if width else f"input {name}"
        lines.append(indent + decl + ",")
    for i, (name, width) in enumerate(OUTPUT_PORTS):
        decl = f"output [{width - 1}:0] {name}" if width else f"output {name}"
        comma = "," if i + 1 < len(OUTPUT_PORTS) else ""
        lines.append(indent + decl + comma)
    return "\n".join(lines)


def _port_connections(instance_name: str, module_name: str, indent: str = "  ") -> str:
    lines = [f"{indent}{module_name} {instance_name} ("]
    all_ports = [p[0] for p in INPUT_PORTS] + [p[0] for p in OUTPUT_PORTS]
    for i, name in enumerate(all_ports):
        comma = "," if i + 1 < len(all_ports) else ""
        lines.append(f"{indent}  .{name}({name}){comma}")
    lines.append(f"{indent});")
    return "\n".join(lines)


def _fmt_branch_body(
    st: FsState,
    label_to_const: Dict[str, str],
) -> List[str]:
    out: List[str] = []
    for lhs, rhs in st.default_actions:
        out.append(f"      {lhs} <= {rhs};")

    def emit_branch_actions(actions: List[Tuple[str, str]]) -> None:
        for lhs, rhs in actions:
            out.append(f"        {lhs} <= {rhs};")

    def target(label: Optional[str]) -> str:
        if label is None:
            return label_to_const[st.name]
        if label not in label_to_const:
            raise KeyError(f"unknown FSM target label {label!r} in state {st.name}")
        return label_to_const[label]

    if not st.branches:
        out.append(f"      state_r <= {target(st.default_next)};")
        return out
    if len(st.branches) == 1 and st.branches[0].cond is None:
        br = st.branches[0]
        emit_branch_actions(br.actions)
        out.append(f"      state_r <= {target(br.next)};")
        return out

    first = True
    for br in st.branches:
        if br.cond is None:
            head = "else begin" if not first else "begin"
            out.append(f"      {head}")
            emit_branch_actions(br.actions)
            out.append(f"        state_r <= {target(br.next)};")
            out.append("      end")
            first = False
            break
        kw = "if" if first else "else if"
        out.append(f"      {kw} ({br.cond}) begin")
        emit_branch_actions(br.actions)
        out.append(f"        state_r <= {target(br.next)};")
        out.append("      end")
        first = False
    else:
        out.append("      else begin")
        out.append(f"        state_r <= {target(st.default_next)};")
        out.append("      end")
    return out


def _emit_core(
    plans: Sequence[BlockPlan],
    module_name: str,
    header: str,
) -> str:
    if not plans:
        raise ValueError("at least one compiled pattern is required")
    # Assign numeric state IDs: S_IDLE=0, then all plan states.
    state_order: List[str] = ["S_IDLE"]
    state_owner: Dict[str, int] = {}
    for bi, plan in enumerate(plans):
        for st in plan.states:
            if st.name in state_owner:
                raise ValueError(f"duplicate state name {st.name}")
            state_order.append(st.name)
            state_owner[st.name] = bi
    total_states = len(state_order)
    state_w = max(4, (max(1, total_states - 1)).bit_length())
    state_num: Dict[str, int] = {name: i for i, name in enumerate(state_order)}
    label_const: Dict[str, str] = {name: name for name in state_order}

    max_regs = max(p.max_regs for p in plans)
    sel_w = max(1, (max(1, len(plans) - 1)).bit_length())
    num_patterns = len(plans)

    lines: List[str] = []
    lines.append(header)
    lines.append("`timescale 1ns / 1ps")
    lines.append("")
    lines.append("/* verilator lint_off UNUSEDSIGNAL */")
    lines.append("/* verilator lint_off WIDTHEXPAND */")
    lines.append("/* verilator lint_off WIDTHTRUNC */")
    lines.append(f"module {module_name}(")
    lines.append(_port_decls())
    lines.append(");")
    lines.append("")

    # Localparams for state and pattern selection.
    lines.append(f"  localparam STATE_W = {state_w};")
    lines.append(f"  localparam integer REG_READ_WAIT_STATES = {REG_READ_WAIT_STATES};")
    for name in state_order:
        lines.append(
            f"  localparam [STATE_W-1:0] {name} = {state_w}'d{state_num[name]};"
        )
    lines.append(f"  localparam SEL_W = {sel_w};")
    lines.append("")

    # Pattern matching wires.
    for bi, plan in enumerate(plans):
        lines.append(
            f"  wire b{bi}_match = ((INSTR & 32'h{plan.fixed_mask & 0xFFFFFFFF:08x}) == "
            f"32'h{plan.fixed_value & 0xFFFFFFFF:08x});"
        )
    match_expr = " | ".join(f"b{i}_match" for i in range(num_patterns))
    lines.append(f"  wire match_c = {match_expr};")
    sel_expr = f"{sel_w}'d0"
    for bi in range(num_patterns - 1, -1, -1):
        sel_expr = f"b{bi}_match ? {sel_w}'d{bi} : ({sel_expr})"
    lines.append(f"  wire [{sel_w - 1}:0] sel_c = {sel_expr};")
    lines.append("")

    # Per-block synthesized symbolic wires and helper wires.
    for plan in plans:
        for w in plan.wires:
            if w.width == 1:
                lines.append(f"  wire {w.name} = {w.expr};")
            else:
                lines.append(f"  wire [{w.width - 1}:0] {w.name} = {w.expr};")
        lines.append("")

    # Internal registers.
    lines.append(f"  reg [STATE_W-1:0] state_r;")
    lines.append("  reg [1:0] pclkcnt;")
    lines.append("  reg [31:0] instr_r;")
    lines.append("  reg [31:0] pc_r;")
    lines.append("  reg [31:0] instr_blk;")
    lines.append("  reg [31:0] pc_blk;")
    lines.append("  reg en_r;")
    lines.append("  reg match_r;")
    lines.append(f"  reg [{sel_w - 1}:0] sel_r;")
    lines.append("  reg ack_r;")
    lines.append("  reg dne_r;")
    for k in range(max_regs):
        lines.append(f"  reg [31:0] t{k};")
    lines.append("  reg [31:0] mem_addr_r;")
    lines.append("  reg [31:0] mem_wdata_r;")
    lines.append("  reg [2:0] rdcnt_r;")
    lines.append("  reg br_taken_r;")
    lines.append("  reg [31:0] hi_r;")
    lines.append("  reg [31:0] lo_r;")
    lines.append("  reg [31:0] cjmpadd_r;")
    lines.append("  reg pcnext_r;")
    lines.append("  reg regwrite1_r;")
    lines.append("  reg regwrite2_r;")
    lines.append("  reg wrvalid1_r;")
    lines.append("  reg wrvalid2_r;")
    lines.append("  reg [4:0] wrreg1_r;")
    lines.append("  reg [4:0] wrreg2_r;")
    lines.append("  reg [31:0] wrdata1_r;")
    lines.append("  reg [31:0] wrdata2_r;")
    lines.append("")
    lines.append("  reg [4:0] rdreg1_c;")
    lines.append("  reg [4:0] rdreg2_c;")
    lines.append("  reg [4:0] rdreg3_c;")
    lines.append("  reg [4:0] rdreg4_c;")
    lines.append("  reg [31:0] maddr_c;")
    lines.append("  reg [31:0] mdata_c;")
    lines.append("  reg moe_c;")
    lines.append("  reg mwe_c;")
    lines.append("  reg bls_c;")
    lines.append("  reg hls_c;")
    lines.append("  reg [31:0] block_bytes_c;")
    lines.append("")

    # Block size selection for EXTADD/JMPADD.
    lines.append("  always @(*) begin")
    lines.append("    case (sel_r)")
    for bi, plan in enumerate(plans):
        lines.append(
            f"      {sel_w}'d{bi}: block_bytes_c = 32'd{plan.code_size};"
        )
    lines.append("      default: block_bytes_c = 32'd0;")
    lines.append("    endcase")
    lines.append("  end")
    lines.append("")

    # Output tie-offs / assigns.
    lines.append("  assign ACK = ack_r;")
    lines.append("  assign DNE_OUT = dne_r;")
    lines.append("  assign RI = (~RESET) ? 1'b1 : ~match_r;")
    lines.append("  assign EXTADD = (EXCEXT) ? 32'b0 :")
    lines.append("                  (pcnext_r) ? cjmpadd_r :")
    lines.append("                  (en_r) ? (pc_r + block_bytes_c) : 32'hffffffff;")
    lines.append("  assign PCNEXT = pcnext_r;")
    lines.append("  assign BLS_OUT = bls_c;")
    lines.append("  assign HLS_OUT = hls_c;")
    lines.append("  assign MADDR_OUT = maddr_c;")
    lines.append("  assign MDATA_OUT = mdata_c;")
    lines.append("  assign MOE_OUT = moe_c;")
    lines.append("  assign MWE_OUT = mwe_c;")
    lines.append("  assign REGWRITE1 = regwrite1_r;")
    lines.append("  assign REGWRITE2 = regwrite2_r;")
    lines.append("  assign WRDATA1 = wrdata1_r;")
    lines.append("  assign WRDATA2 = wrdata2_r;")
    lines.append("  assign RDREG1 = rdreg1_c;")
    lines.append("  assign RDREG2 = rdreg2_c;")
    lines.append("  assign RDREG3 = rdreg3_c;")
    lines.append("  assign RDREG4 = rdreg4_c;")
    lines.append("  assign EXC = 1'b0;")
    lines.append("  assign EXC_OUT = 1'b0;")
    lines.append("  assign INT_OUT = 1'b0;")
    lines.append("  assign MLOCK_OUT = 1'b0;")
    lines.append("  assign MY_ADDR_OUT = 1'b0;")
    lines.append("  assign PI = 1'b0;")
    lines.append("  assign PRESENT_OUT = 1'b0;")
    lines.append("  assign PRIVILEGE_OUT = 1'b0;")
    lines.append("  assign REMA = 1'b0;")
    lines.append("  assign REWB = 1'b0;")
    lines.append("  assign RNL_OUT = 1'b0;")
    lines.append("  assign WANT_INTR_OUT = 1'b0;")
    lines.append("  assign TX = 1'b1;")
    lines.append("  assign fspecial = 1'b0;")
    lines.append("")

    # Combinational RDREG mux (read addresses and write register numbers).
    lines.append("  always @(*) begin")
    lines.append("    rdreg1_c = 5'd31;")
    lines.append("    rdreg2_c = 5'd31;")
    lines.append("    rdreg3_c = 5'd31;")
    lines.append("    rdreg4_c = 5'd31;")
    lines.append("    if (regwrite1_r) rdreg1_c = wrreg1_r;")
    lines.append("    if (regwrite2_r) rdreg2_c = wrreg2_r;")
    lines.append("    case (state_r)")
    for plan in plans:
        for st in plan.states:
            if st.rdregs:
                r = st.rdregs
                lines.append(f"      {st.name}: begin")
                lines.append(f"        rdreg1_c = {r[0]};")
                lines.append(f"        rdreg2_c = {r[1]};")
                lines.append(f"        rdreg3_c = {r[2]};")
                lines.append(f"        rdreg4_c = {r[3]};")
                lines.append("      end")
    lines.append("      default: ;")
    lines.append("    endcase")
    lines.append("  end")
    lines.append("")

    # Combinational memory request mux.
    lines.append("  always @(*) begin")
    lines.append("    maddr_c = 32'b0;")
    lines.append("    mdata_c = 32'b0;")
    lines.append("    moe_c = 1'b0;")
    lines.append("    mwe_c = 1'b0;")
    lines.append("    bls_c = 1'b0;")
    lines.append("    hls_c = 1'b0;")
    lines.append("    case (state_r)")
    for plan in plans:
        for st in plan.states:
            if st.mem:
                m = st.mem
                m_addr = m.get("addr", "32'b0")
                m_wdata = m.get("wdata", "32'b0")
                m_oe = m.get("oe", "1'b0")
                m_we = m.get("we", "1'b0")
                m_bls = m.get("bls", "1'b0")
                m_hls = m.get("hls", "1'b0")
                lines.append(f"      {st.name}: begin")
                lines.append(f"        maddr_c = {m_addr};")
                lines.append(f"        mdata_c = {m_wdata};")
                lines.append(f"        moe_c = {m_oe};")
                lines.append(f"        mwe_c = {m_we};")
                lines.append(f"        bls_c = {m_bls};")
                lines.append(f"        hls_c = {m_hls};")
                lines.append("      end")
    lines.append("      default: ;")
    lines.append("    endcase")
    lines.append("  end")
    lines.append("")

    # Main sequential block: reset + handshake + FSM.
    lines.append("  always @(posedge CLK) begin")
    lines.append("    if (RESET == 1'b0) begin")
    lines.append("      state_r <= S_IDLE;")
    lines.append("      pclkcnt <= 2'b0;")
    lines.append("      instr_r <= 32'b0;")
    lines.append("      pc_r <= 32'b0;")
    lines.append("      instr_blk <= 32'b0;")
    lines.append("      pc_blk <= 32'b0;")
    lines.append("      en_r <= 1'b0;")
    lines.append("      match_r <= 1'b0;")
    lines.append(f"      sel_r <= {sel_w}'d0;")
    lines.append("      ack_r <= 1'b0;")
    lines.append("      dne_r <= 1'b1;")
    for k in range(max_regs):
        lines.append(f"      t{k} <= 32'b0;")
    lines.append("      mem_addr_r <= 32'b0;")
    lines.append("      mem_wdata_r <= 32'b0;")
    lines.append("      rdcnt_r <= 3'b0;")
    lines.append("      br_taken_r <= 1'b0;")
    lines.append("      hi_r <= 32'b0;")
    lines.append("      lo_r <= 32'b0;")
    lines.append("      cjmpadd_r <= 32'b0;")
    lines.append("      pcnext_r <= 1'b0;")
    lines.append("      regwrite1_r <= 1'b0;")
    lines.append("      regwrite2_r <= 1'b0;")
    lines.append("      wrvalid1_r <= 1'b0;")
    lines.append("      wrvalid2_r <= 1'b0;")
    lines.append("      wrreg1_r <= 5'b0;")
    lines.append("      wrreg2_r <= 5'b0;")
    lines.append("      wrdata1_r <= 32'b0;")
    lines.append("      wrdata2_r <= 32'b0;")
    lines.append("    end else begin")
    lines.append("      pclkcnt <= {pclkcnt[0], PCLK};")
    lines.append("      instr_r <= INSTR;")
    lines.append("      pc_r <= PC;")
    lines.append("      en_r <= EN;")
    lines.append("      match_r <= match_c;")
    lines.append("      sel_r <= sel_c;")
    lines.append("      if (ack_r && dne_r && (pclkcnt == 2'b01)) begin")
    lines.append("        ack_r <= 1'b0;")
    lines.append("      end else if (!dne_r && !ack_r) begin")
    lines.append("        ack_r <= 1'b1;")
    lines.append("      end")
    lines.append("      if (EXCEXT) begin")
    lines.append("        state_r <= S_IDLE;")
    lines.append("        dne_r <= 1'b1;")
    lines.append("        ack_r <= 1'b0;")
    lines.append("        regwrite1_r <= 1'b0;")
    lines.append("        regwrite2_r <= 1'b0;")
    lines.append("        pcnext_r <= 1'b0;")
    lines.append("      end else begin")
    lines.append("        case (state_r)")
    # S_IDLE handshake state.
    lines.append("          S_IDLE: begin")
    lines.append("            regwrite1_r <= 1'b0;")
    lines.append("            regwrite2_r <= 1'b0;")
    lines.append("            pcnext_r <= 1'b0;")
    lines.append("            if (en_r && match_r) begin")
    lines.append("              instr_blk <= instr_r;")
    lines.append("              pc_blk <= pc_r;")
    lines.append("              dne_r <= 1'b0;")
    lines.append("              mem_addr_r <= 32'b0;")
    lines.append("              mem_wdata_r <= 32'b0;")
    lines.append("              rdcnt_r <= 3'b0;")
    lines.append("              br_taken_r <= 1'b0;")
    lines.append("              hi_r <= 32'b0;")
    lines.append("              lo_r <= 32'b0;")
    lines.append("              cjmpadd_r <= 32'b0;")
    lines.append("              wrvalid1_r <= 1'b0;")
    lines.append("              wrvalid2_r <= 1'b0;")
    lines.append("              wrreg1_r <= 5'b0;")
    lines.append("              wrreg2_r <= 5'b0;")
    lines.append("              wrdata1_r <= 32'b0;")
    lines.append("              wrdata2_r <= 32'b0;")
    lines.append("              case (sel_r)")
    for bi, plan in enumerate(plans):
        lines.append(f"                {sel_w}'d{bi}: state_r <= {plan.start_state};")
    lines.append("                default: state_r <= S_IDLE;")
    lines.append("              endcase")
    lines.append("            end else begin")
    lines.append("              dne_r <= 1'b1;")
    lines.append("              state_r <= S_IDLE;")
    lines.append("            end")
    lines.append("          end")

    # Per-block states in numeric order.
    for bi, plan in enumerate(plans):
        for st in plan.states:
            lines.append(f"          {st.name}: begin")
            lines.extend(_fmt_branch_body(st, label_const))
            lines.append("          end")
    lines.append("          default: state_r <= S_IDLE;")
    lines.append("        endcase")
    lines.append("      end")
    lines.append("    end")
    lines.append("  end")
    lines.append("")
    lines.append("endmodule")
    lines.append("")
    return "\n".join(lines)


def _emit_wrapper(module_name: str, core_name: str, header: str) -> str:
    lines = [
        header,
        "`timescale 1ns / 1ps",
        "",
        "/* verilator lint_off UNUSEDSIGNAL */",
        f"module {module_name}(",
        _port_decls(),
        ");",
        "",
        f"  {core_name} u_ext (",
    ]
    all_ports = [p[0] for p in INPUT_PORTS] + [p[0] for p in OUTPUT_PORTS]
    for i, name in enumerate(all_ports):
        comma = "," if i + 1 < len(all_ports) else ""
        lines.append(f"    .{name}({name}){comma}")
    lines.extend(["  );", "", "endmodule", ""])
    return "\n".join(lines)


def emit_verilog(
    plans: Sequence[BlockPlan],
    *,
    module_name: str = "ext_id",
    wrapper_name: Optional[str] = "extension0",
    include_wrapper: bool = True,
    source_path: str = "",
) -> str:
    header = (
        "// Generated by m2v-ng "
        f"v{__version__}. Clean-room MIPS basic-block extension. "
        + (f"Source: {source_path}" if source_path else "")
    )
    parts = [_emit_core(plans, module_name, header)]
    if include_wrapper and wrapper_name:
        if wrapper_name == module_name:
            raise ValueError("wrapper module name must differ from core module name")
        parts.append(_emit_wrapper(wrapper_name, module_name, header))
    return "\n".join(parts)


def build_manifest(
    plans: Sequence[BlockPlan],
    *,
    bbw_path: str,
    module_name: str,
    wrapper_name: Optional[str],
    scheduler_name: str,
    errors: Optional[List[dict]] = None,
) -> dict:
    entries = []
    for plan in plans:
        entries.append(
            {
                "name": plan.name,
                "status": "supported",
                "opcode": plan.opcode,
                "fixed_mask": f"0x{plan.fixed_mask:08x}",
                "fixed_value": f"0x{plan.fixed_value:08x}",
                "code_bytes": plan.code_size,
                "words": [f"0x{w:08x}" for w in plan.words],
                "instructions": [
                    {
                        "offset": i * 4,
                        "word": f"0x{insn.word:08x}",
                        "mnemonic": insn.mnemonic,
                        "kind": insn.kind,
                    }
                    for i, insn in enumerate(plan.decoded)
                ],
                "registers": list(plan.pattern.registers),
                "values": [
                    {
                        "offset": v.offset,
                        "type": v.type,
                        "address": f"0x{v.address:x}",
                    }
                    for v in plan.pattern.values
                ],
                "read_groups": plan.read_groups,
                "dirty_registers": plan.dirty_regs,
                "write_groups": plan.write_groups,
                "fsm_states": len(plan.states),
                "schedule": plan.schedule.to_dict(),
                "notes": plan.notes,
            }
        )
    if errors:
        for err in errors:
            entries.append(
                {
                    "name": err.get("name", "<unknown>"),
                    "status": "unsupported",
                    "error": err.get("error", ""),
                    "offset": err.get("offset"),
                }
            )
    return {
        "tool": "m2v-ng",
        "version": __version__,
        "bbw": bbw_path,
        "module": module_name,
        "wrapper": wrapper_name,
        "scheduler": scheduler_name,
        "interface": {
            "input_ports": [
                {"name": n, "width": w or 1} for n, w in INPUT_PORTS
            ],
            "output_ports": [
                {"name": n, "width": w or 1} for n, w in OUTPUT_PORTS
            ],
        },
        "patterns": entries,
    }
