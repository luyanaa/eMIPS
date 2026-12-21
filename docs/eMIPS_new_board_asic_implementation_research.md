# eMIPS 新板（ULX3S-85F / ECP5）与 ASIC 正确实现研究报告

> 日期：2026-12-21
> 前置文档：`docs/eMIPS_phaseB_port_report.md`、`docs/eMIPS_open_flow_port_addendum.md`、`docs/eMIPS_open_flow_runbook.md`
> 范围：不保留原 ML401 / Virtex-4 / ISE 8.2i 流程，只研究当前开源目标：
> 新板 `ULX3S-85F (LFE5U-85F-6BG381C)` 与开源 ASIC（LibreLane/OpenROAD + sky130 / gf180 / IHP SG13G2）。
> 本次同时落地了新板 RTL 的输入/复位同步修正（见 §2.3），ASIC 部分为环境实测、RTL 审计与实施路线。

---

> **后续进展（2026-12-21 更新）**：
> ① Timer 双时钟/阻塞赋值问题已修复：`rtl/ecp5/tisa/timer_controller.v` 改为单时钟 50 MHz + 5 周期 `tmr_tick` CE（10 MHz tick），全部时序逻辑改用非阻塞赋值；原 `TMRCLK` 端口保留但已无任何消费者。ECP5 noext 重新构建为 **11,975 LUT4 / 9,126 TRELLIS_FF / 33 DP16KD / 1 EHXPLLL**，`SYSCLK` **78.51 MHz @ 50 MHz**（nextpnr 时序报告已无 TMRCLK 时钟域），Verilator `tdiv`/`techo` PASS。
> ② FABulous 四 PDK 初步实验已落地在 `rtl/asic/fabulous/`：tiny 4×4 起步、现已扩为 **8×8** FABulous `eFPGA_top`（含 `eFPGA_inst` fabric 实例和 3 个 `BlockRAM_1KB`/SRAM macro wrapper）在 `sky130A`、`ihp-sg13g2`、`ihp-sg13cmos5l`、`gf180mcuD` 上跑通 LibreLane `Yosys.Synthesis`；详见 `rtl/asic/fabulous/README.md`。运行时 PR 仍留待后续。
> ③ `rtl/asic/fabulous/` 已从“只含顶层黑盒子集”扩展为完整 FABulous 2.3.1 工程（真实 `Fabric/eFPGA.v` + Tile RTL + 配置逻辑 + bitstream spec + `seq4_counter` 用户设计/测试平台）；现已扩为 **8×8**（36 LUT4AB=288 LUT4+288 FF、6 W_IO=12 IO、6 RAM_IO=3 BRAM、160×6 frame、4,504 B bitstream）。`run_rtl_sim.sh` 已完成用户设计综合（90 cells、nextpnr 54.05→75.19 MHz）→bitstream 生成→`SelfWrite` 配置上传 RTL 仿真并 **PASS**（100 周期 golden 对比），`BlockRAM_1KB` 全字/字节掩码读写仿真 PASS；顶层四 PDK 实验使用 8×8 `eFPGA_bb.v` 作为 fabric 宏抽象。
> ④ sky130A 物理硬化与顶层流程已跑通到 GDS：FABulous `gen_macro all_tile --optimise no_opt --parallel` 对 7 种已用 tile 全部成功（16m38s wall；每个 tile die 246.1×245.48 µm；KLayout DRC/route DRC/XOR/LVS 均为 0）；`gen_macro stitch` 拼装 4×4 `eFPGA`（987.16×984.64 µm，DRC/LVS/XOR=0）；`run_asic_top.py` 已完成 `eFPGA_top` 顶层（die 1660×1050 µm；8,679 标准单元 + 2 macro；route DRC 0、antenna 0、setup/hold violation 0）并输出 38,925,602 B 的 `eFPGA_top.gds`（exit 0，8m54.9s）；硬化网表 gate-level 仿真 PASS。限制：本机 Nix OpenROAD 26Q3 缺 `set_extraction_rules_file`，本地关闭 RCX/SPEF/IRDrop 且跳过 `STAPostPNR`；`eFPGA` 无 liberty；PSM 对 SRAM macro 密集小电源端口报 470,835 个未连接 shape，当前用 `ERROR_ON_PDN_VIOLATIONS=False` waiver，tapeout 前仍需验证的 power hook/LEF 清理与 DRC/LVS；eMIPS extension adapter/loader 集成仍待后续（下一轮 M3 原型见 ⑤）。详见 §3.6。
> ⑥ **顶层 sky130A signoff 已完成（2026-12-21 晚，`RUN_2026-12-21_20-06-44`，exit 0 全流程）**：detailed routing DRC 0；全芯片 flat 全 GDS KLayout DRC **0 violations**；Magic/KLayout streamout XOR 0；Netgen LVS 0 errors（无 unmatched pin/net/device）；power-grid 检查 VPWR/VGND 均 **0 violations**（SRAM 供电改由 post-pdngen hook 补丁实现：GDS 精确 met3 条带延伸 1 µm 到 100 µm 间隙内的同高 met4 VPWR/VGND 条带并放固定 M3M4_PR via3，每 net/macro 至多 5 个 hook，最远点分散 + 碰撞/间距预检）；antenna violation 0（repair margin 30 / 6 次 DRT 迭代）；多 corner post-route STA setup ws +13.94 ns / hold ws +0.0554 ns、TNS/WNS 全 0；布线后 DEF 另经 `verify_sram_abstract.py` 对照 flatten 后 SRAM GDS 复检（bbox 内部无外来金属 overlap/间距违例，含 viarule 精确 via enclosure）。CIEL SRAM LEF 已替换为 GDS 派生 abstract（修正 SIZE 377.100×447.140、精确 pin pad/电源 hook 条带、met1/met2 实心 + met3/4 带 pin 口袋的 blockage）；30 个 Magic "obsm3/metal3 illegal overlap" 即 intentional hook 搭接，属抽象固有误报并以 `ERROR_ON_ILLEGAL_OVERLAPS=False` waiver（flat KLayout DRC/LVS 为准且干净）。遗留已记录限制：eFPGA fabric 无 liberty（黑盒 ~276 unconstrained endpoints）；clock tree/config 分布网络 max-slew 780/max-cap 63/max-fanout 14（40 ns 下 setup slack >13 ns）；`DRT-0418/0419` pin 无 track 警告（口袋内 flush-end 合法接入）。eMIPS M3 core 集成（extension0 桥 + EXT_CONFIG loader 接入 memory_controller）RTL 已建立并在跑端到端 Verilator 回归。
> ⑤ 8×8 fabric 扩展 + M3 原型 + 总线无关 loader 已落地：`rtl/asic/efpga_config_core.v` 为总线无关的 `EXT_CONFIG` 核心，配三个 wrapper：legacy eMIPS `efpga_config_mmio.v`（@ `0xFFEE1000`，SRT/OE/WE/DNE）、`efpga_config_axil.v`（AXI4-Lite slave）和 `efpga_config_wb.v`（Wishbone B4 classic），均支持 CTRL/STATUS/FRAME_ADDR/DATA/COMMIT/SYNC + auto sync/frame 模式与 partial-strobe error；另有 `rtl/asic/ext0_efpga_bridge.v`（extension0 子集：opcode 0x1E、funct[1:0] 选择 CFU ALU 操作、ACK/GR 握手 + 寄存器写口 1）、`Fabric/eFPGA_top_bridge.v`（重暴露 RAM_IO 96-bit 输入 / 96-bit D / 48-bit A / 24-bit C 总线并移除 3 个 BlockRAM）与 `user_design/efpga_cfu_alu.v`（add/xor/and/or）。`rtl/asic/fabulous/run_m3_sim.sh` 中 `efpga_loader_tb`（legacy MMIO）、`efpga_loader_axil_tb`（AXI4-Lite）和 `efpga_loader_wb_tb`（Wishbone）分别经各自 wrapper 加载 160 frame seq4 bitstream 并匹配 golden 100 周期，`efpga_bridge_tb` 验证 loader + extension0 桥 + 8×8 CFU（`0x12345678+0x9ABCDEF0=0xACF13568` 及 xor/and/or 共 4 组操作）PASS。8×8 sky130A stitch（6m22s、62 tile、die 1971.56×1966.56 µm、route/KLayout DRC/XOR/LVS=0、GDS 17,210,260 B）与 3-SRAM 顶层 eFPGA_top PnR/GDS（21m52.9s、die 2640×2030 µm、78,945 instances、route DRC 0、antenna 0、GDS 44,585,482 B、setup/hold violation 0；PSM 1,426,445 waiver、RCX/DRC/LVS top-level 仍待 signoff）已完成；`run_gl_sim.sh` 的 8×8 sky130A 门级仿真 PASS（4m03s、100 周期 golden 匹配）。完整 eMIPS core 集成、运行时 PR 与 14×10 扩展仍待下一轮。

## 0. 结论摘要

- **新板约束不需要 `.sdc`**：nextpnr-ecp5 的原生约束是 `rtl/ecp5/top/ulx3s_85f.lpf`（管脚/IO/电平/输入时钟频率 + 异步/复位路径策略）。实测 nextpnr-ecp5 0.11.1 的 `--sdc` 只识别极少命令（`create_clock`、`get_ports`/`get_cells`/`get_nets`/`get_pins`、`set_false_path`），其中 `set_false_path` 当前只打印 `does not do anything(yet)`，也不支持 `set_input_delay`/`set_output_delay`/`set_clock_groups`/`create_generated_clock`；LPF 的 `FREQUENCY` 与 EHXPLLL 参数已经让 nextpnr 自动推导出 50/10 MHz 派生时钟约束（日志 `Derived frequency constraint ...`）。
- **新板正确性改进已实现**：在 `rtl/ecp5/top/MIPSPL_ECP5.v` 增加
  1. 按键复位异步置位/同步释放的 reset synchronizer（`reset_sync`）；
  2. `uart_rx` 与 `sw[3:0]` 的 2-FF 输入同步器（`uart_rx_sync`、`sw_meta/sw_sync`）；
  3. `ulx3s_85f.lpf` 给 `uart_rx` 增加 `PULLMODE=UP`。
  验证：Verilator `tdiv` 与完整 UART 下载/回显 `techo` 均 PASS；Yosys+nextpnr 全流程在 timer 单时钟修复后重新通过（新板 noext：**11,975 LUT4 / 9,126 FF / 33 DP16KD / 1 EHXPLLL**，`SYSCLK` Fmax **78.51 MHz @ 50 MHz**，不再有 TMRCLK 时钟域；同步修正后首轮构建为 11,735 LUT4 / 9,123 FF / 80.49 MHz）。
- **ASIC 工具/PDK 已可用但有两个环境坑**：本机有 LibreLane 3.0.14（Nix）+ OpenROAD/OpenSTA/KLayout/Magic/Netgen + CIEL PDK（sky130A/B、gf180mcuA–D、ihp-sg13g2、ihp-sg13cmos5l、freepdk45）。需要显式 `--manual-pdk --pdk-root ~/.ciel`（默认 Ciel 会访问网络并被本机 SOCKS 代理缺 `socksio` 卡住）；且现有 PDK `config.tcl` 使用 `CELL_LIBS`，LibreLane 3.0.14 期望 `LIB_SYNTH/LIB_SLOWEST/LIB_FASTEST`，需在配置中补充 `LIB` 映射 + `DEFAULT_CORNER`（见 §3.1）。按该 workaround 已用 LibreLane 自带 `spm` 示例跑到 OpenROAD 布局阶段，验证工具链/PDK 可用。
- **ASIC PDK/存储选型**：sky130A 生态/IO/Caravel 最成熟，但 SRAM 宏粒度最大只有 2KB（32×512 1RW1R，单个 0.285 mm²）；IHP SG13G2 有 8KB（2048×32，0.261 mm²）/16KB（2048×64）单口宏，32KB SRAM 窗口只需 4 个 2048×32 宏（≈1.04 mm²），面积明显更优；gf180 在本机 CIEL 中的 SRAM 只有 512×8 等小宏（最大 512B/宏，32 位需 4 个并排），暂不适合作为 32KB 主存。**首选 sky130A（生态/Caravel 路线）或 IHP SG13G2（SRAM 密度路线）；ASIC 上必须收缩 SRAM 窗口（建议 32 KB 起步，而不是 ECP5 的 64 KB）**。
- **ASIC RTL 改造重点**（按当前 Phase B 源码实测）：
  - ECP5 映射规模：9,126 FF、~12k LUT4（不是早期文档粗估的 2–4k FF，面积估计需按此修正）；
  - Phase B noext 文件集合仍有 **44 个文件 / 59 个 `initial` 块**（另有 mmldiv64 扩展 6 个），ASIC 必须改为显式复位；
  - `timer_controller` 已改为单时钟（50 MHz + 5 周期 `tmr_tick` CE，非阻塞赋值；原 `TMRCLK` 端口保留但无用），剩余 ASIC 工作转为 boot ROM/`initial`/存储宏/IO；
  - 存储：boot ROM 128×32（`rtl/ecp5/mem/blockram_br.v`，见 §3.3）改为组合/同步 ROM case；64KB `sram_bridge` 改为 `rtl/mem/sram_macro_wrap.v` + PDK 宏（先缩到 32KB/更小）；32×32 寄存器堆（`registerblock_ICE.v`，32 个监视输出 + 多读口）保留 FF 实现（1024 FF）；`fifo_ICE_fixed` 保持小 FIFO；
  - 顶层 IO：保留 UART/Timer/GPIO/扩展控制器；ASIC core-only 直接出端口，chip-level 用 sky130/IHP IO pad 或 Caravel/ChipIgnite 用户壳；复位采用与 §2.3 相同的复位同步器；SDC 模板见 §3.4（与 `rtl/asic/constraints/eMIPS_core.sdc`）。

---

## 1. 目标与边界

本报告不再把 legacy ML401 / Virtex-4 / ISE 8.2i PR 流程作为约束条件：

- 原 `eMIPS_Sources/Contraints/*.ucf` / `*.xcf` 只描述 ML401（xc4vlx25-10ff668）的管脚、PR floorplan、bus macro LOC 和旧时钟，不能直接用于 ULX3S 或 ASIC；这些 ISE 残余文件及临时 `scripts/emips_pr.py` 已从工作树清理（原文件可在 git 历史中找回）。
- 当前真正运行的新板流程是 `rtl/ecp5/` + `sim/run_ecp5.sh`（Yosys `synth_ecp5` → nextpnr-ecp5 → ecppack），软件镜像用 `tools/mmchain` 重建。
- ASIC 目标使用本地 LibreLane/OpenROAD 开源流；当前 `docs/eMIPS_open_flow_port_addendum.md` 已有路线级分析，本报告补充实测环境、约束/宏/时钟/复位/RTL 审计与可执行里程碑。

---

## 2. 新板：ULX3S-85F / ECP5

### 2.1 当前时钟/复位/管脚结构

`rtl/ecp5/top/MIPSPL_ECP5.v` 是 Phase B 顶层，`rtl/ecp5/top/top_dcm_ecp5.v` + `rtl/ecp5/top/pll_50_10.v` 用一个 `EHXPLLL`：

| 信号 | 来源/频率 | 用途 |
|---|---|---|
| `clk25` (G2) | ULX3S 25 MHz 晶振 | PLL `CLKIN_IN`；`CLKPER_IN`→`CLKPER` = 25 MHz（`CLK_IN_PER` 在删除 Flash/SystemACE 后实际无消费者，可在 ASIC/后续清理中 tie-off） |
| `clk50` (`CLKOP`) | 25→50 MHz | `SYSCLK`/`MEMCLK`/`MEMCLK2`/`SRAMCLK`/`SRAMCLK_INT`/`BRAMCLK`/`FLASHCLK`/`USARTCLK`（`top_dcm_ecp5.v:33-40`） |
| `tmr10` (`CLKOS`) | 25→10 MHz | 原 `TMRCLK`（timer_controller）；单时钟修复后 PLL 仍产生但已无消费者 |
| `locked` | EHXPLLL LOCK | `DCMLOCK` → `clockmaster` 复位去抖释放 |

- `clockmaster` 由 `SYSCLK` 驱动，产生 `PCLK` 逻辑节拍（**不是时钟**，全设计由 `SYSCLK` 采样 `pclkcnt` 检测边沿；Phase B 已确认无需为板级改 PCLK 架构）。
- 管脚约束：`rtl/ecp5/top/ulx3s_85f.lpf` 共 16 个 IO bit：`clk25` G2、`btn_reset` R1、`uart_rx` M1、`uart_tx` L4、`sw[3:0]` E8/D8/D7/E7、`led[7:0]` B2/C2/C1/D2/D1/E2/E1/H3；`TRELLIS_IO=16`。

### 2.2 约束格式实测：LPF 是主约束，nextpnr `--sdc` 不足以替代

实测环境：`nextpnr-ecp5`（`nextpnr-0.11.1-80-g1ac57fb2`，`/opt/oss-cad-suite`）。

1. `rtl/ecp5/top/ulx3s_85f.lpf` 已经包含：
   - `LOCATE COMP` / `IOBUF PORT`：引脚、LVCMOS33、上下拉、驱动；
   - `FREQUENCY PORT "clk25" 25 MHz;`：输入时钟基准；
   - `BLOCK RESETPATHS; BLOCK ASYNCPATHS;`：nextpnr 复位/异步路径处理策略。
2. nextpnr 由 PLL 参数自动派生两个时钟约束（当前日志）：
   ```text
   Info: constraining clock net 'clk25' to 25.00 MHz
   Info: Generating derived timing constraints...
   Info:     Derived frequency constraint of 50.0 MHz for net SYSCLK
   Info:     Derived frequency constraint of 10.0 MHz for net sys.u_pll.tmr
   ```
3. `--sdc` 能力边界（help + 二进制字符串 + 实际运行）：
   - 支持命令只有 `create_clock`、`get_ports`/`get_cells`/`get_nets`/`get_pins`、`set_false_path`；
   - 传入 `create_clock -name clk25 -period 40 [get_ports clk25]` 能解析，但因 LPF 已约束 `clk25`，日志会重复两次 `constraining clock net 'clk25' ...`（无 error，但冗余）；
   - `set_false_path -from [get_ports uart_rx] -to [get_ports uart_tx]` 仅警告：
     `Warning: set_false_path from: uart_rx, to: uart_tx does not do anything(yet).`
   - 不支持 `set_input_delay`/`set_output_delay`/`set_clock_groups`/`set_multicycle_path`/`create_generated_clock`。

**结论**：
- 新板继续以 **LPF** 作为唯一约束源（已含 25MHz 输入 + PLL 派生 50/10MHz 频率目标）；不要为了“现代化”强行加一个 nextpnr 不支持的 `.sdc`，也不要从旧 UCF 机械翻译 SDC。
- 如果未来切到 Vivado 或需要 SDC 的 PnR/STA 工具，再写目标板专用 `.xdc`/`.sdc`；旧 UCF/XCF 不适用。
- ECP5 的 nextpnr 时序只是相对/近似签核（无真实板级 I/O delay/clock group），当前 50MHz 下 post-route Fmax 78.51 MHz（约 57% 余量，足够 bring-up），但不能拿 nextpnr 数字当 ASIC/Vivado signoff。

### 2.3 已落地的正确性修正（复位与异步输入同步）

原 Phase B 顶层直接把板级异步信号送进核心：

```verilog
// 修改前（rtl/ecp5/top/MIPSPL_ECP5.v 原行 270-282）
assign CLK    = clk25;
assign RESET  = ~btn_reset;   // 按键直接控制核心复位
assign RX     = uart_rx;      // 原始 UART RX 直接进 usart receiver
assign GPIO_OUT = {28'b0, sw}; // 拨码开关直接进 GPIO 读总线
```

问题：
- `btn_reset` 为机械按键（无去抖/同步），直接异步控制核心复位；
- `uart_rx` 未做 2-FF 同步，`uart_rx` 路径直接进入 `usart_controller` 的 start 检测组合逻辑（nextpnr 报告可见 `<async> -> posedge SYSCLK` 路径穿过 `mips.mem.mc.uc.u0.ur.rxstart` 组合链）；
- `sw[3:0]` 直接在 GPIO 读总线上被采样，任意时刻变化可能造成读路径亚稳态。

修改（`rtl/ecp5/top/MIPSPL_ECP5.v:270-313`）：

- 复位同步器（异步置位、同步释放；`RESET` 保持 active-low 语义）：
  - `reset_n = ~btn_reset`；`reset_sync` 在 `posedge SYSCLK` 上移入 1，`!reset_n` 异步清零；
  - `assign RESET = reset_sync[1]`。
  - 释放后 `clockmaster` 仍会等待 `DCMLOCK` 并做约 `65536` 个 `SYSCLK` 周期（50MHz 下约 1.3ms）去抖计数，保持原上电/复位流程。
- 2-FF 输入同步器（`SYSCLK` 域，同步复位，复位状态安全值）：
  - `uart_rx_sync` 复位为 `2'b11`（UART idle mark），输出 `RX = uart_rx_sync[1]`；
  - `sw_meta`/`sw_sync` 复位为 `4'b0000`，输出 `GPIO_OUT = {28'b0, sw_sync}`；
  - 寄存器带 `(* ASYNC_REG = "TRUE" *)` 标注，便于后续综合/布局工具识别。
- `rtl/ecp5/top/ulx3s_85f.lpf`: `uart_rx`（M1）加 `PULLMODE=UP`，避免未接 FTDI 时输入悬空。

> 说明：UART 位周期约 53.76 µs（50MHz USARTCLK / 16x 采样 / 18.6 kbaud 量级），2 个 20ns `SYSCLK` 周期的同步延迟可以忽略；开关为静态配置输入，2 周期延迟同样无影响。

### 2.4 验证结果（修改后重新跑）

| 检查 | 命令 | 结果 |
|---|---|---|
| Verilator `tdiv` | `FAST_DELAY=1 bash sim/run_ecp5_sim.sh tdiv 60` | **PASS**（`TEST PASSED SUCCESSFULLY`，约 43 s wall） |
| Verilator 完整 UART 下载/回显 `techo` | `bash sim/run_ecp5_boot.sh techo 500` | **PASS**（bootloader `'l'`、50 words 计数/镜像 echo、`techo` I/O，约 52 s wall） |
| Yosys `synth_ecp5` noext（timer 修复后） | `bash sim/run_ecp5.sh` | **0 problems**；`11,975 LUT4`、`9,126 TRELLIS_FF`、`33 DP16KD`、`1 EHXPLLL` |
| nextpnr-ecp5 noext（timer 修复后） | 同上 | `Total LUT4s: 13,001/83,640 (15%)`，`DFF 9,126`，`DP16KD 33`，`TRELLIS_IO 16`；`SYSCLK`: **78.51 MHz (PASS at 50 MHz)**；无 TMRCLK 域；无 warning/error |
| 产物 | `sim/build/mips_ecp5_phaseb.bit` | 2.0M bitstream（可直接 `openFPGALoader -b ulx3s`） |

（历史基线：修改前 Phase B 报告为 11,934 LUT4 / 9,111 FF / 74.42 MHz @ 50；同步逻辑修正后为 11,735 LUT4 / 9,123 FF / post-route 80.49 MHz；本次 timer 单时钟修复后为表中 11,975 LUT4 / 9,126 FF / post-route 78.51 MHz，布局前估算为 56.75 MHz。）

### 2.5 仍未解决/需注意的新板问题

1. **`TMRCLK`/`SYSCLK` 跨域（已修复）**：原 `rtl/ecp5/tisa/timer_controller.v` 有 `always@(posedge CLK)` 与 `always@(posedge TMRCLK)` 跨域共享 `control/load*/clr/rst/irq_*` 且使用阻塞赋值。现已改为 **单时钟 50MHz + 5 周期 `tmr_tick` CE**：新增 `tmr_div`/`tmr_tick`，两个计数器 always 块改为 `always@(posedge CLK)` 内 `if (tmr_tick)`，全部时序赋值改为非阻塞 `<=`，`TMRCLK` 端口保留但未使用；`clockmaster`/`PCLK` 仍保持原有逻辑数据节拍（不是时钟）。重建后 nextpnr 时序报告只剩 `SYSCLK` 域（`sys.u_pll.tmr` 约束仍由 PLL 派生但无寄存器），`tdiv`/`techo` Verilator 回归通过。
2. **复位/异步输入**：修改后仍有 `<async> -> SYSCLK` 首级同步器输入路径是组合/亚稳态边界；属正常同步器结构，但若做形式化/CDC 需加相应约束与白名单。`top_dcm_ecp5.v` 的 `RESET` 端口实际未使用（PLL 复位脚固定 0，靠 `LOCKED_OUT→DCMLOCK` 进入 clockmaster 复位逻辑）；上电若按键未按下，PLL 锁定期间 SYSCLK 不起振，复位同步器/时钟master 等 PLL 锁定后释放，功能上 OK，但 ASIC/更严格复位路径应显式处理（见 §3）。
3. **数据/控制路径时序**：当前 50MHz 下 SYSCLK post-route Fmax 78.51 MHz 余量足够；timer 单时钟已完成，如未来提高频率，优先做 PCLK→CE，再做流水线/存储端口改造（主报告 §6.8）。
4. **无运行时 PR**：ECP5 开源流只能静态编入 `EXT=noext|mmldiv64|generated`；原 ML401 的 `PR_VERIFYDESIGN`/`PR_ASSEMBLE`/动态扩展不适用于当前 ECP5 开源流。
5. **旧 ML401 约束（已清理）**：`eMIPS_Sources/Contraints` 的 UCF/XCF 与临时 `scripts/emips_pr.py`/`tests/scripts/` 已从工作树删除，当前 ECP5/ASIC 流程不依赖它们。

---

## 3. ASIC 实现研究（OpenROAD/LibreLane + 开源 PDK）

### 3.1 本机工具与 PDK 环境实测

| 组件 | 位置/版本 | 说明 |
|---|---|---|
| LibreLane | `~/.nix-profile/bin/librelane` → **v3.0.14**（Nix store `/nix/store/...-librelane-3.0.14`） | Python 3.14 CLI，支持 `classic`/`chip`/`optimizing` 等 flow |
| OpenROAD | Nix store `/nix/store/6qbn5zjnnnyna6md4rsmiqw4y26y8556-openroad-26Q3/bin/openroad`（及 2026-02-17 版本） | 可由 LibreLane 调用 |
| KLayout / Magic / Netgen | Nix store `klayout-0.30.12`；`/usr/local/bin/magic` 8.3.685；`/usr/local/bin/netgen` 1.5.325 | GDS/DRC/LVS 工具存在；当前登录 PATH 未包含 klayout，但 LibreLane/nix 环境有 |
| PDK（CIEL，`~/.ciel`） | sky130A/B、gf180mcuA/B/C/D、ihp-sg13g2、freepdk45 | 通过 symlink 指向 `~/.ciel/ciel/...` |

**坑 1：Ciel 默认会访问网络**。本机环境有 `ALL_PROXY=socks5://127.0.0.1:7890` 但没有安装 Python `socksio`，直接 `librelane --smoke-test` 会在 `ciel` 的 `GitHubSession/httpx` 创建时 `ImportError`。应显式使用本地 PDK：

```sh
librelane --manual-pdk --pdk-root ~/.ciel -p sky130A ...
```

**坑 2：PDK config.tcl 与 LibreLane 3.0.14 变量名不匹配**。本机 PDK 的 `libs.tech/librelane/config.tcl`（sky130/ihp/gf180 都是）使用：

```tcl
set ::env(CELL_LIBS) [dict create]
dict set ::env(CELL_LIBS) "*_tt_025C_1v80" ".../sky130_fd_sc_hd__tt_025C_1v80.lib"
```

而 LibreLane 3.0.14 的 `librelane/config/pdk_compat.py` 只处理 `LIB_SYNTH`/`LIB_SLOWEST`/`LIB_FASTEST`；实测生成的综合配置里 `LIB={}`、`DEFAULT_CORNER=nom_`，Yosys `dfflibmap` 报：

```text
ERROR: Missing `-liberty liberty_file' option!
```

**workaround（已验证）**：在 flow 配置中追加 `LIB` 映射和默认 corner（可用 `-c`/附加 config 文件）：

```yaml
LIB:
  "*_tt_025C_1v80":
    - /home/yanlu/.ciel/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib
  "*_ss_100C_1v60":
    - /home/yanlu/.ciel/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__ss_100C_1v60.lib
  "*_ff_n40C_1v95":
    - /home/yanlu/.ciel/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__ff_n40C_1v95.lib
DEFAULT_CORNER: nom_tt_025C_1v80
```

实测：把 LibreLane 自带 `examples/spm` 复制到 `/tmp/opencode/spm_test`，加上上述 `config_fix.yaml` 后：

- `librelane config.yaml config_fix.yaml --manual-pdk --pdk-root /home/yanlu/.ciel -p sky130A --to Yosys.Synthesis` → **rc=0**（Yosys 综合通过）；
- 完整 flow 继续通过 Yosys 综合、OpenROAD floorplan/PDN、全局布局阶段，随后在该示例自身配置上报 `DPL-0038 Utilization greater than 100%`（示例配置/面积问题，不是缺 liberty 的工具错误）。说明工具链与 sky130A 可以运行，但需要为真正的 eMIPS 设计配置好面积/存储器/PDK 变量。
- 其他 PDK 的 `CELL_LIBS` 同样存在，预计需同样处理；正式实施时建议在 repo 中放一个 `rtl/asic/librelane_config.json` 模板或修复本地 PDK config.tcl 的映射（不要直接依赖机器路径时可用 `${PDK_ROOT}` 风格外部配置生成）。

### 3.2 PDK / 存储宏选型（本机 CIEL 实测清单）

| PDK | 标准单元 / IO | 本地可用 SRAM 宏 | 面积/容量特点 | 建议 |
|---|---|---|---|---|
| **sky130A/B** | `sky130_fd_sc_hd`；`sky130_fd_io` / `sky130_ef_io` | `sky130_sram_macros`: 1kbyte `1rw1r_32x256_8`、2kbyte `1rw1r_32x512_8`、1kbyte `1rw1r_8x1024_8`，另有多 PVT 库/OpenRAM 模型 | 2KB 宏 LEF `683.1 × 416.54 µm`，lib `area=284538.47 µm²`（≈0.285 mm²）；`1rw1r` 有独立读端口（可只用 port0） | **生态最成熟（Caravel/ChipIgnite/TinyTapeout 生态）**；SRAM 面积大，32KB 需要 16 个 2KB 宏（≈4.55 mm²），主存窗口应缩小或换 PDK |
| **gf180mcuA–D** | `gf180mcu_fd_sc_mcu7t5v0` / `mcu9t5v0`；`gf180mcu_fd_io` | `gf180mcu_fd_ip_sram`: 仅 `sram64x8`、`128x8`、`256x8`、`512x8`（每宏最大 512B，8-bit 宽） | 32-bit 字需 4 个并排；32KB 需要 64 个宏 | 成本低、面积宽松；**当前 CIEL 安装下不适合大 SRAM 主存**（可用小窗口/逻辑 ROM 或等 OpenRAM 扩充） |
| **ihp-sg13g2** | `sg13g2_stdcell`；`sg13g2_io` | `sg13g2_sram`: `1P` 单口宏 `256x{16,32,48,64}`、`1024x{8,16,32,64}`、`2048x{32,64}`、`4096x{8,16}` 等（每宏带 BIST/BITMASK 引脚） | `2048x32` LEF `416.64 × 626.70 µm`（≈0.261 mm²，8KB）；`2048x64` ≈0.492 mm²（16KB）；32KB 只需 4×2048x32 ≈1.04 mm² | **SRAM 密度最好**；130nm BiCMOS，PDK 成熟度标注 preview（LibreLane/ORFS 集成推进中） |
| freepdk45 | 只有 Nangate45/教学库（CIEL 有） | 无实际流片 SRAM 生态 | 只适合学术对比 | 不用于本次流片 |

**建议**：
- 首次跑通/Signoff 同步选 **sky130A + LibreLane**（文档/IO/Caravel 生态最成熟）；若重点评估面积/功耗或 SRAM 占比大，选 **IHP SG13G2**（SRAM 宏密度高 ~4×）。
- ASIC 主存先不要照搬 ECP5 的 64KB：`mmldiv64_test2.bin` 约 19.9KB，最小要 32KB 才能直接跑全测试；`tprintf` 约 2.2KB、`techo` 200B。建议把 `sram_bridge` 的 `WORD_ADDR_WIDTH` 参数化：
  - **32KB**（ASIC 目标，IHP 4×2048×32 或 sky130 16×2KB）；
  - **8KB/4KB**（核心 bring-up / 快速布局布线验证，sky130 4×2KB 或 IHP 1×2048×32）；
  - 同步用 `rtl/mem/sram_macro_wrap.v` 的宏接口，替换 `sram_macro_model` 为具体 PDK 宏，并更新 memory map/测试 image 大小。
- boot ROM（128×32，`sim/models/bram2.hex`）不要用 `$readmemh` + `initial`（见 §3.3），生成 Verilog `case`/常量 ROM 或 1 个最小 ROM mask 逻辑即可（128×32=4096 bits，组合逻辑比 SRAM 宏合适）。
- `registerblock_ICE.v` 的 32×32 寄存器堆（4 读 + 2 写 + 32 个 `regfileXX` 监视输出）保留寄存器阵列（约 1024 FF）最直接，转 SRAM 宏需要拆分多端口/监视口，不建议首版做。
- `fifo_ICE_fixed` 只有很小深度，保留 FF 同步 FIFO。

### 3.3 eMIPS Phase B RTL 对 ASIC 的可复用度审计

实测对象：`sim/run_ecp5.sh` 的 noext 文件集合（68 个 Verilog 文件 + 顶层），以及 mmldiv64 静态扩展。

| 项目 | 现状/证据 | ASIC 处理建议 |
|---|---|---|
| 内部三态 | Phase B `rtl/ecp5/tisa/` 已把 controller/`tomem`/`tocp0`/`toif/toma/torg/towb` 的内部三态改为显式 mux/OR；Yosys synth_ecp5 `check` 0 problems | 直接复用这些副本作为 ASIC 基础；不要再引用原始 tri-state MIPS 文件 |
| 板级外设 | Flash/SystemACE 已在 Phase B 移除；`memory_controller` 中相关实例已 tie-off | 可保留 UART/Timer/GPIO/interrupt/extension/PMU/blockram/sram 控制器；ASIC 可进一步简化 |
| 时钟 | 原始 Phase B：50MHz 域 (SYSCLK/MEMCLK/.../USARTCLK) + 10MHz `TMRCLK`；`PCLK` 是逻辑数据（非时钟）；`CLK_IN_PER` 无有效消费者。**已修复**：`timer_controller` 改为单时钟 50MHz + 5 周期 `tmr_tick` CE（`rtl/ecp5/tisa/timer_controller.v`），时序块已全部改为非阻塞赋值且无 TMRCLK 寄存器 | 去掉 `EHXPLLL`/`top_dcm_ecp5`，用外部单时钟输入 `clk`；timer 直接复用已修复的单时钟副本；ASIC SDC 只需一个 `create_clock clk`（不再需要 TMRCLK generated clock） |
| 复位/初值 | Phase B noext 可综合文件集合中 **44 个文件含 59 个 `initial` 块**（`usart_controller.v` 5、`multiplier.v` 3 等；原始 TISA 51 文件 67 处；mmldiv64 扩展另有 6 处；`rtl/mem/bram_wrap.v`/`sram_macro_wrap.v` 行为模型也有 initial） | 逐个替换为显式复位分支（用统一 async-assert/sync-release reset synchronizer，如 §2.3）或 ROM 常量；`initial` 在 ASIC 综合中被忽略/不可靠，特别是 `clockmaster`、寄存器堆、状态机、UART/timer 必须确保复位后确定态；建议先做机械扫描+锁步 Verilator 回归 |
| 存储 | `$mem_v2` 4 块：`blockram_br` 128×32 ROM（`INIT_FILE="sim/models/bram2.hex"`）、`sram_bridge` 16K×32=64KB SRAM（`WORD_ADDR_WIDTH=14`，ECP5 占 32 `DP16KD`）、`registerblock_ICE` 32×32 regfile、以及 FIFO 小存储 | boot ROM → 常量/同步 ROM case；SRAM → `sram_macro_wrap` + PDK 宏并缩小到 32KB/8KB；regfile/FIFO → FF；删除所有 `$readmemh` 上电初始化依赖 |
| IO/顶层 | `MIPSPL_ECP5` 无 inout，全部管脚映射到内部；顶层 16 IO bit | ASIC core-only wrapper：`clk`、`reset_n`、`uart_rx/tx`、`gpio_in[3:0]`/`gpio_out[7:0]` 等直接端口；chip-level 选 sky130 `sky130_fd_io`/IHP `sg13g2_io` 做 padring，或放进 Caravel/ChipIgnite 用户壳（时钟/复位/UART/GPIO 接到 harness）。GPIO/Timer/UART 控制器与 bootloader 可保留 |
| 代码风格 | 68 文件中 43 处 `casex`、0 `defparam`；有少量隐式 identifier/resize Yosys warning；Verilog-2001 | Yosys 可读，非阻断；建议后续逐步清理 `casex`→`case`/`unique case`、显式 wire、阻塞赋值改非阻塞（尤其 ASIC 单时钟后避免 race），并加 SVA/形式化；不必先整体重写 SystemVerilog |
| 规模/面积 | ECP5 synth_ecp5 实测 noext（timer 修复后）：`9,126 TRELLIS_FF`、`11,975` LUT4（nextpnr 13,001 LUT4，占 15% LFE5U-85F），33 DP16KD（32 个是 64KB SRAM）；**修正早期报告 2–4k FF 的粗估** | ASIC 逻辑核心（不含 SRAM/IO pad）按 ~9k FF + 组合逻辑估计；当前环境尚无 sky130/IHP 的 eMIPS 综合面积，M1 阶段跑一次标准单元综合得到真实 GE/µm² |

### 3.4 ASIC SDC 与约束策略

ASIC 用标准 SDC（LibreLane `PNR_SDC_FILE`/`SIGNOFF_SDC_FILE` 或 ORFS `constraint.sdc`）。在完成 §3.3 的单时钟改造后，模板非常简单（见 `rtl/asic/constraints/eMIPS_core.sdc`）：

```tcl
# Single 50 MHz core clock; all TISA pipeline/peripheral logic on this clock.
create_clock -name clk -period 20.000 [get_ports clk]
set_clock_uncertainty 0.25 [get_clocks clk]

# Board-level asynchronous inputs (reset_n/uart_rx/gpio_in[*]) have 2-FF
# synchronizers; exclude only the async pad-to-first-synchronizer path.
set_false_path -from [get_ports {reset_n uart_rx gpio_in[*]}]

# Optional: if timer is kept on a generated 10 MHz clock instead of a CE
# create_generated_clock -name tmrclk -source [get_ports clk] -divide_by 5 [get_pins u_tmr_div/q_reg/Q]
# set_clock_groups -asynchronous -group [get_clocks clk] -group [get_clocks tmrclk]
# Preferred: single clock + tmr_tick CE -> no generated clock / CDC.
```

说明：
- UART RX、按键复位、拨码开关是异步输入，必须保留 2-FF 同步器（板级已在 §2.3 实现）；SDC false path 只去掉 pad→首级同步 flop 的同步时序检查，不是不加同步器。
- `timer_controller` 已采用单时钟 + `tmr_tick` CE，因此 ASIC SDC 不需要 TMRCLK generated clock；若未来改动回 generated clock，仍应加 `create_generated_clock` + `set_clock_groups -asynchronous` 并审查 CDC。
- LibreLane 自带 `base.sdc`/示例 `impl.sdc` 会自动加 `CLOCK_PORT`/`CLOCK_PERIOD`、`set_input_delay`/`set_output_delay`（由 `IO_DELAY_CONSTRAINT` 控制）、driving cell/load，并带 `set_max_fanout`/`set_max_transition`/`set_max_capacitance`；eMIPS 的 `PNR_SDC_FILE` 可以以它为基础加入上述 false path / 时钟组。`CLOCK_PERIOD` 起步建议用保守的 **40 ns (25 MHz)** 扫描收敛后再试 20 ns (50 MHz)。
- 若保留异步 UART 输出，`uart_tx` 是内部同步到 clk 后输出，但波特率远低于时钟，可按普通 output delay 约束或 false path（实际由 pad 输出延迟/板级决定）。

### 3.5 建议的 ASIC 实施里程碑（由易到难）

1. **M0：RTL ASIC 清理 + 回归**
   - 新建 `rtl/asic/` 顶层（复用 `rtl/ecp5/tisa` 无三态副本、`extension0_noext`、`registerblock_ICE`、`fifo_ICE_fixed`），不实例化 `pll_50_10`/`top_dcm_ecp5`；
   - 单时钟 `clk` + reset synchronizer + UART/SW 输入同步器（可从 §2.3 复制）；
   - `timer_controller` 单时钟 CE 重构（**已完成，ECP5 副本已改为 50MHz + `tmr_tick` + 非阻塞**）；boot ROM → ROM case；`sram_bridge` 参数化并接 `sram_macro_wrap`（先接行为模型，后换 PDK 宏）；删除/改造所有 `initial` 块；
   - 用现有 Verilator 测试平台（`tdiv`、`techo`、`tprintf`、`mmldiv64_test2`）锁步回归，确保功能不变。
2. **M1：core-only 综合 + 布局布线冒烟（不接 padring）**
   - 用 LibreLane `classic`（或 ORFS）在 sky130A 上跑 `eMIPS_asic_top`；配置 `DESIGN_NAME`、`VERILOG_FILES`、`CLOCK_PORT: clk`、`CLOCK_PERIOD`、`PNR_SDC_FILE`/`SIGNOFF_SDC_FILE`，加 §3.1 的 `LIB`/`DEFAULT_CORNER` workaround；
   - SRAM 窗口先用 8KB 或 32KB 宏/黑盒，避免 64KB 宏阵列导致布局布线爆炸；
   - 目标：Yosys 综合通过、OpenROAD GPL/CTS/route、STA 报告；检查 DRC/LVS 前可先不生成 GDS。
3. **M2：宏单元 + IO padring + 全流程签核**
   - 将 SRAM 宏 LEF/Liberty/GDS 接入（注意 1RW1R 的 port1 不用时 `csb1=1`；IHP 1P 宏配置 BIST/BM 引脚）；
   - 用 sky130_fd_io/IHP sg13g2_io 或 Caravel/ChipIgnite harness 做 padring；补 SDC 的 IO delay/uncertainty；
   - 跑 Magic/KLayout DRC、Netgen LVS、OpenSTA（多 PVT corner）、功耗/面积报告；首选 sky130A（生态）或 IHP SG13G2（SRAM 密度）。
4. **M3（可选研究）：FABulous eFPGA 动态扩展槽**
   - 按 `docs/eMIPS_open_flow_port_addendum.md` §3.5/Phase 4A：扩展接口缩为 CPU_IF/CFU 风格子集或自定义 tile；fabric ~2–4k LUT4；`EXT_CONFIG` 写帧 + WARMBOOT 重载；先在 Verilator 里跑通，再走 LibreLane/FABulous GDS。这是“运行时动态扩展”的正确现代实现路径，但成本高，晚于静态 M0–M2。

### 3.6 FABulous 四 PDK top/实例/SRAM 初步实验（已落地）

`rtl/asic/fabulous/` 现在是完整的 FABulous 2.3.1 **8×8** bring-up 工程（详见该目录 `README.md`）：真实生成的全 fabric RTL（`Fabric/eFPGA.v`：36 `LUT4AB`=288 LUT4+288 FF、6 `W_IO`=12 IO、6 `RAM_IO`=3 `BlockRAM_1KB`，8 行×8 列 tile 布局含 12 个 N/S term 与 2 个 NULL）、`eFPGA_top` 配置封装（160 frame×6 row，`A_config_C/B_config_C/Config_accessC[23:0]`）、bitstream spec、`seq4_counter` 与 `efpga_cfu_alu` 用户设计/测试平台及 M3 loader/bridge 原型均已入库。RTL 流程（`run_rtl_sim.sh`）把 `seq4_counter` 综合到 `json/fasm/bin/hex`（90 cells、nextpnr-generic 54.05→75.19 MHz、4,504 B bitstream），再经 `SelfWriteStrobe/SelfWriteData` 上传 bitstream 并运行 RTL 仿真，100 周期与 golden 模型一致（`PASS`）；`run_m3_sim.sh` 另行验证总线无关 `efpga_config_core` + legacy/AXI4-Lite/Wishbone 三个 loader wrapper（各 160 frame/1,122 config words）与 extension0 CFU 桥（add/xor/and/or 4 组操作）联合仿真 PASS（1m44s）。顶层四 PDK 综合以 8×8 `eFPGA_bb.v` 作为待硬化 fabric 宏的抽象，每个 `BlockRAM_1KB` 的 `fabulous_sram_macro` 端口按 PDK 适配到真实 SRAM macro，四个 PDK 均完成 LibreLane `Yosys.Synthesis`：

| PDK | Yosys 单元总数（含宏黑盒） | Yosys 标准单元面积 (µm²) | 实例化宏 | 备注 |
|---|---|---|---|---|
| `sky130A` | 2,101（纯标准单元 2,097） | 25,534.49 | `eFPGA`×1 黑盒, `sram_1rw1r_32_256_8_sky130`×3 | 原生 1RW1R，每 BRAM 一份 |
| `ihp-sg13g2` | 3,706（纯标准单元 3,702） | 57,065.64 | `eFPGA`×1 黑盒, `RM_IHPSG13_2P_256x32_c2_bm_bist`×3 | 2P 宏，A 写/B 读 |
| `ihp-sg13cmos5l` | 3,706（纯标准单元 3,702） | 57,065.64 | `eFPGA`×1 黑盒, `RM_IHPSG13_2P_256x32_c2_bm_bist`×3 | 同上（同名 2P 宏） |
| `gf180mcuD` | 2,736（纯标准单元 2,723） | 78,522.30 | `eFPGA`×1 黑盒, `gf180mcu_fd_ip_sram__sram256x8m8wm1`×12 | 无 1RW1R 宏，每 BRAM 4 个 256×8 单口 fallback（写优先，非真 1RW1R） |

四 PDK 均编译到宏单元存在于网表并通过综合；宏/`eFPGA` 黑盒面积未计入（未加载宏 liberty）。这组四个 PDK 是 FABulous 模板 `gds_config.yaml` 支持的 GDS PDK；本地 CIEL 的 `freepdk45` 不在其支持列表且只有 `fakeram45` 宏，未纳入本轮实验。可运行 `rtl/asic/fabulous/run_synth.py --work-dir build/fabulous_pdk_8x8` 重现（8×8 结果在 `build/fabulous_pdk_8x8/`）；RTL 编译/bitstream/仿真用 `rtl/asic/fabulous/run_rtl_sim.sh`（需要 FABulous 2.3.1 CLI、`task`、`bit_gen`、Yosys/nextpnr-generic/iverilog）。

#### sky130A tile/fabric GDS 硬化进展（tile 完成；8×8 stitch + 顶层 PnR/GDS 已完成；signoff 待补）

`rtl/asic/fabulous/gds_override_sky130.yaml` + `run_gds.sh` 驱动 FABulous 2.3.1 的 LibreLane 插件物理流程。sky130A 的 `gen_macro all_tile --optimise no_opt --parallel` 已对原来的 4×4 fabric 使用的全部 7 种 tile 完成硬化（这 7 种 tile 也是 8×8 所需的全部类型）（`LUT4AB`、`W_IO`、`RAM_IO`、`N_term_single`、`S_term_single`、`N_term_RAM_IO`、`S_term_RAM_IO`；16m38s wall，793 min CPU）：

- 全部 tile die 均为 246.1×245.48 µm；
- 标准单元面积 (µm²)：`LUT4AB` 22,754.3、`RAM_IO` 15,557.4、`W_IO` 6,388.63、`N_term_single` 2,143.31、`S_term_single` 2,149.56、`N_term_RAM_IO`/`S_term_RAM_IO` 1,983.15；
- 每个 tile 的 `route__drc_errors = 0`、`klayout__drc_error__count = 0`、`design__xor_difference__count = 0`、`design__lvs_error__count = 0`、`flow__errors__count = 0`；
- Magic DRC 在 KLayout DRC 通过后被 `ConditionalMagicDRC` 跳过；RCX/SPEF 与 IRDrop 被本地 override 关闭（OpenROAD 26Q3 不支持 `set_extraction_rules_file`），且无 post-PnR STA 指标（tile 流程 warning）。

`gen_macro stitch` 的 4×4 历史运行（3m30s）曾得到 die **987.16×984.64 µm**、14 个 tile macro、`eFPGA.gds` 16,985,332 B、`eFPGA.lef` 122,941 B（route/KLayout DRC=0、XOR=0、LVS error=0、flow errors=0）。**本轮 8×8 stitch**（复用同一批 7 种 tile `final_views`，无需重硬化 tile；运行目录 `Fabric/macro/runs/RUN_2026-12-21_08-34-58`）耗时 **6m22.2s**：die **1971.56×1966.56 µm**（die 面积 3,877,190 µm²、core 面积 3,812,820 µm²），62 个 tile macro 实例（macro 面积 **3,745,580 µm²**、利用率 0.9824），13,023 nets、23,629 µm route wirelength、8 vias；`route__drc_errors=0`、`klayout__drc_error__count=0`、`design__xor_difference__count=0`、全部 LVS error/unmatched/difference 计数 0、antenna violation 0、`flow__errors__count=0`；`eFPGA.gds` **17,210,260 B**、`eFPGA.lef` **336,024 B**、`eFPGA.nl.v` 1,126,332 B；`final_views` 约 63 MB（gitignored）。stitch 不启用 SPEF/STA；Magic DRC 指标在 KLayout DRC 通过后被条件跳过。`eFPGA.lef` 共 791 pins，`Fabric/eFPGA_top.v` 的 372 个 eFPGA pins 全部存在（0 缺失）；`run_asic_top.py` 也据此在旧 4×4 LEF 上提前报错。

`prepare_pdk_root.py` 可在不联网/不复制 PDK 的前提下为本地 CIEL PDK 建立 `ciel/<family>/versions/<recommended-hash>` 离线 alias。

#### sky130A 顶层 `eFPGA_top` PnR/GDS（`run_asic_top.py`；8×8 当前结果 + 4×4 历史基线）

**8×8 当前结果**（`build/fabulous_asic_top_8x8/runs/RUN_2026-12-21_08-47-26/`，exit 0 / PASS，**21m52.9s**，到 `Magic.StreamOut`）：

- 版图 **2640×2030 µm**（die 面积 5,359,200 µm²；core bbox 10.12,10.88..2629.82,2018.24 µm，core 面积 5,258,680 µm²）；`eFPGA` @[150,30]（1971.56×1966.56 µm），3 个 sky130 SRAM 都位于 x=2221.56 µm、y=30.0/496.235/962.47 µm（各 376.48×446.24 µm，纵向间隔 20 µm）；
- 78,945 实例：4 macros（eFPGA+3 SRAM）+ 13,237 标准单元（47,282.8 µm²；含 10,330 tap、616 sequential、1,437 combinational、637 timing-repair buffer、77 antenna cell）+ 65,704 fill；实例总面积 5,123,440 µm²，utilization 0.8421；
- `route__drc_errors=0`（111→19→3→0 repair iterations），antenna violating nets/pins 0，31 个 antenna diode，route wirelength 468,994 µm，23,298 vias；
- mid-PnR STA（`nom_tt_025C_1v80`，40 ns 约束，propagated clock）：setup ws **+17.8486 ns**、hold ws **+0.0773741 ns**，setup/hold TNS=0、violations=0；clock skew worst setup +0.604812 ns / hold -0.983037 ns；62 max-slew、28 max-cap、1 max-fanout violations；
- 功耗估计 7.67547 mW（internal 6.93234 mW、switching 0.714568 mW、leakage 28.5656 µW）；`final/gds/eFPGA_top.gds` **44,585,482 B**，`final/` 约 186 MB。

限制（8×8 bring-up 记录，未签核）：

- 本地 Nix OpenROAD 26Q3 缺 `set_extraction_rules_file`，所以关闭 RCX/SPEF/IRDrop，并设 `RUN_MCSTA=False` 跳过需要 SPEF 的 `STAPostPNR`；上述时序来自 `OpenROAD.STAMidPNR` 后布线 STA；`eFPGA` 无 liberty，仍按黑盒处理。
- OpenROAD PSM 报告 **1,426,445** 个 power-grid violation（VPWR 740,718 / VGND 685,727，约 4×4 470,835 的三倍），并额外报 6 个 `PSM-0039`（3 个 SRAM 的 `vdd`/`gnd` instance pin 未连接）；`PDN-0110`（1001 条上限）、`DRT-0418`/`DRT-0419`（SRAM pin 无 routing-grid track）警告仍在。驱动通过 `PDN_CONNECT_MACROS_TO_GRID=True`、`PDN_MACRO_CONNECTIONS` 与 `ERROR_ON_PDN_VIOLATIONS=False` 作为 bring-up waiver 完成 `Magic.StreamOut`；tapeout 前必须完成经过验证的 SRAM power hook/LEF cleanup 与 LVS（不能用 1.6 µm met4 条带直接跨过 SRAM，会短路交替 vdd/gnd）。
- 顶层流程仍只到 `Magic.StreamOut`：顶层 KLayout/Magic DRC、XOR、Netgen LVS 与 `--to full` 未运行（8×8 stitch 自身已 DRC/XOR/LVS=0）；CIEL SRAM LEF 的 `m1..m4`→`met1..met4` 仍由驱动在工作目录副本中映射，未改 PDK；IHP/GF180 顶层 GDS 未运行。

**4×4 历史基线**（`build/fabulous_asic_top/runs/RUN_2026-12-21_06-00-45/`，exit 0 / PASS，8m54.9s）：


- 版图 **1660×1050 µm**（die 1,743,000 µm²；core bbox 10.12,10.88..1649.56,1039.04 µm），`eFPGA` @ `[150,30]`（987.16×984.64 µm），SRAM @ `[1237.16,30]`（376.48×446.24 µm）；左侧 150 µm 间隔用于配置逻辑（此前 30 µm 时配置 flop 过挤导致 `DPL-0036`）；
- 50,538 实例：2 个 macro + 8,679 个标准单元（30,593.1 µm²，stdcell 利用率 0.056）+ 41,857 个 fill；总实例面积 1,626,030 µm²（利用率 0.694）；
- `route__drc_errors=0`（26→2→1→0，另一次 antenna repair 后再收敛到 0）、`antenna__violating__nets/pins=0`、routed wirelength 157,164 µm、14,875 vias、8 个 antenna diode；
- mid-PnR STA（`nom_tt_025C_1v80`，40 ns 约束，propagated clock）：setup ws **+18.1065 ns**、hold ws **+0.108927 ns**，setup/hold TNS=0、violations=0；clock skew worst setup +0.566823 ns / hold -0.574421 ns；13 个 max-slew violation、0 max-cap、0 max-fanout；功耗 3.1074 mW（internal 2.72457 mW、switching 0.373298 mW、leakage 9.52862 µW）；
- `final/gds/eFPGA_top.gds` 38,925,602 B，`final/` 全部视图约 145 MB。

重要限制（均为 bring-up 记录，未签核）：

- 本地 Nix OpenROAD 26Q3 缺 `set_extraction_rules_file`，因此关闭 RCX/SPEF/IRDrop，并设 `RUN_MCSTA=False` 跳过需要 SPEF 的 `STAPostPNR`；上面的时序是 `OpenROAD.STAMidPNR` 后布线 STA，不是 signoff 提取；`eFPGA` 尚无 liberty，按黑盒处理。
- CIEL SRAM LEF 的 `m1`..`m4` layer 名由驱动在工作目录副本中映射成 `met1`..`met4`（不改 PDK），否则 OpenROAD 以 `GRT-0029` 丢弃 SRAM pin。
- OpenROAD PSM 仍报告 **470,835** 个 power-grid violation（VPWR 244,506 / VGND 226,329），集中在 SRAM macro 密集的 0.38 µm 宽 met3/met4 电源端口（via4 宽 0.8 µm 放不进这些条带）；默认 met4-met5 macro 连接报 1001 条 `PDN-0110` warning。驱动通过 `PDN_CONNECT_MACROS_TO_GRID=True`、`PDN_MACRO_CONNECTIONS` 建立 `Inst_BlockRAM_.*u_macro VPWR VGND vdd gnd`（8×8 时为 3 个 SRAM instance）逻辑连接，并用 `ERROR_ON_PDN_VIOLATIONS=False` 作为 bring-up waiver 使 `Magic.StreamOut` 完成。直接用 1.6 µm 宽 met4 条带跨过 SRAM 会让其交替的 vdd/gnd met4 条带短路，不能作为正式修复；tapeout 前必须做经过验证的 macro power hook / LEF port cleanup 与 LVS。
- 当前只验证到 `Magic.StreamOut`，KLayout/Magic DRC、XOR、Netgen LVS 和 `--to full` 尚未在本机验证；IHP/GF180 的 tile/stitch/顶层 GDS 也未运行。
- 硬化网表 gate-level 仿真已通过（约 50.6 s）：在 `Test/seq4_counter_tb.v` 中补上 upstream 模板已有、本工程遗漏的 `` `ifdef GL_SIM `include "force_block.vh" `endif `` 后，`[gl_xinit] 2164 deposits, 0 flop resets, 124 flop deposits` 生效，随后 100 周期 `I_top`/`T_top` 均与 golden 一致（`PASS`）。该测试使用 `/tmp/opencode/fab_gds_sky/proj` 临时工程中的 `Fabric/sram_macro_behav.v`、PDK 单元模型、硬化 `eFPGA.nl.v` 与 tile netlist；仓库内 `run_rtl_sim.sh` 仍覆盖 RTL 流程。

#### 8×8 扩展与 M3 loader/bridge 原型（2026-12-21）

- `fabric.csv` 扩为 8×8（列 0 W_IO、列 1-6 LUT4AB、列 7 RAM_IO；36 LUT4AB / 6 RAM_IO / 6 W_IO），重生成 `Fabric/eFPGA.v`、`Fabric/eFPGA_top.v`、`.FABulous/*` 和 8×8 `eFPGA_bb.v`；160 frame×6 row，bitstream 4,504 B。`run_rtl_sim.sh`：`seq4_counter` 90 cells、54.05→75.19 MHz、`PASS: fabric matched golden model for 100 cycles`、`BLOCKRAM_1KB SIM PASS`（40.5 s）。`run_synth.py --work-dir build/fabulous_pdk_8x8` 四个 PDK 全部 PASS（上表）。
- `rtl/asic/efpga_config_core.v` + wrappers：总线无关 `EXT_CONFIG` 核心（valid/ready 请求/响应，CTRL/STATUS/FRAME_ADDR/DATA/COMMIT/SYNC，auto sync/frame，abort，row/frame/word 计数，`fabric_resetn`，partial-write error）；wrapper 为 `efpga_config_mmio.v`（legacy eMIPS TISA，@ `0xFFEE1000`）、`efpga_config_axil.v`（AXI4-Lite slave，独立 AW/W 通道、单 outstanding、OKAY 响应）和 `efpga_config_wb.v`（Wishbone B4 classic，单周期 ACK，active-high `RST_I`）。
- `rtl/asic/ext0_efpga_bridge.v`：extension0 子集桥（opcode 0x1E，funct[1:0] 选择操作；ACK/GR/PCLK 相位、RDREG1/2 读、REGWRITE1/RDREG1/WRDATA1 写、DNE/REGRDY/FULL/EMPTY/EXTNOP_MA 握手；memory/PC/exception/REWB 暂 tie-off）。
- `Fabric/eFPGA_top_bridge.v` 从 `eFPGA_top.v` 派生：移除 3 个 BlockRAM，暴露原始 `RAM2FAB_D_I[95:0]` / `FAB2RAM_D_O[95:0]` / `A_O[47:0]` / `C_O[23:0]` RAM_IO 总线；`user_design/efpga_cfu_alu.v` + `coproc_wrapper` 把 4-op 32-bit CFU（add/xor/and/or）映射到 RAM_IO InPass/OutPass BEL。
- `rtl/asic/fabulous/run_m3_sim.sh` PASS：`efpga_loader_tb`（legacy MMIO）、`efpga_loader_axil_tb`（AXI4-Lite）与 `efpga_loader_wb_tb`（Wishbone）分别经各自 wrapper 加载 160-frame seq4 bitstream 并 100 周期匹配 golden（含 CTRL/STATUS 回读、partial-strobe error 与 1,122 config word 计数检查）；`efpga_bridge_tb` 先经 loader 加载 CFU bitstream，再通过 extension0 桥执行 4 组操作（`0x12345678+0x9ABCDEF0=0xACF13568`、`0xBEC56310`、`0x88B01460`、`0x9ABCDEF8`）并检查写回寄存器。
- `rtl/asic/fabulous/run_gl_sim.sh` 新增：对 8×8 sky130A 硬化 views 生成 `force_block.vh`（12,232 net deposits + 564 flop Q deposits、48 flop tile instances）并运行 `seq4_counter` 门级仿真，4m03s PASS（100 周期 golden 匹配）。
- 8×8 sky130A stitch/top 结果：`gen_macro stitch` 6m22s（62 tile macros、die 1971.56×1966.56 µm、core 3,812,820 µm²、macro 面积 3,745,580 µm²、13,023 nets、23,629 µm route wirelength、8 vias；route DRC 0、KLayout DRC 0、XOR 不同 0、LVS error/unmatched 0、antenna 0、flow errors 0、`eFPGA.gds` 17,210,260 B / `eFPGA.lef` 336,024 B / `eFPGA.nl.v` 1,126,332 B、`final_views` 约 63 MB、LEF 791 pins 覆盖 top 372 pins 无缺失）。`run_asic_top.py --work-dir build/fabulous_asic_top_8x8` 21m52.9s PASS 到 `Magic.StreamOut`（die 2640×2030 µm、eFPGA @[150,30]、3 SRAM @x=2221.56/y=30.0,496.235,962.47、4 macros + 13,237 stdcells + 65,704 fill、route DRC 0（111→19→3→0）、antenna 0、31 antenna diodes、468,994 µm wirelength、23,298 vias；mid-PnR STA setup ws +17.8486 ns / hold ws +0.0773741 ns / TNS 0；clock skew worst setup +0.604812 / hold -0.983037；62 max-slew、28 max-cap、1 max-fanout violations；power 7.67547 mW；`eFPGA_top.gds` 44,585,482 B、`final/` 约 186 MB）。限制：PSM 1,426,445 violations（VPWR 740,718 / VGND 685,727）+ 6 个 `PSM-0039` SRAM vdd/gnd unconnected pins，`ERROR_ON_PDN_VIOLATIONS=False` waiver；PDN-0110/DRT-0418/0419 警告；RCX/SPEF/IRDrop/`STAPostPNR` 仍关闭；eFPGA 无 liberty；顶层 DRC/XOR/LVS 未跑（只到 `Magic.StreamOut`）。完整 eMIPS core 集成、runtime PR 与 14×10 扩展仍待下一轮。

---

## 4. 复现命令与证据文件

```sh
# 新板（ECP5）验证
cd /home/yanlu/emips-emips_v1
FAST_DELAY=1 bash sim/run_ecp5_sim.sh tdiv 60
bash sim/run_ecp5_boot.sh techo 500
bash sim/run_ecp5.sh               # 生成 sim/build/mips_ecp5_phaseb.bit

# 约束实验（nextpnr SDC 能力）
nextpnr-ecp5 --85k --package CABGA381 --speed 6 \
  --json sim/build/mips_ecp5_phaseb.json \
  --lpf rtl/ecp5/top/ulx3s_85f.lpf \
  --sdc /tmp/opencode/test2.sdc --freq 50 --pack-only

# ASIC 环境（本机实测；先解代理/用 manual PDK）
librelane --manual-pdk --pdk-root ~/.ciel -p sky130A \
  config.yaml config_fix.yaml --condensed --overwrite

# 8×8 sky130A stitch / GL sim / top PnR-GDS（复现命令摘要）
./rtl/asic/fabulous/run_gds.sh stitch
./rtl/asic/fabulous/run_gl_sim.sh
python3 rtl/asic/fabulous/run_asic_top.py --work-dir build/fabulous_asic_top_8x8

# 检查本机 PDK/宏清单
ls ~/.ciel/sky130A/libs.ref/ ~/.ciel/sky130A/libs.ref/sky130_sram_macros/{lef,lib,verilog}
ls ~/.ciel/ihp-sg13g2/libs.ref/ ~/.ciel/ihp-sg13g2/libs.ref/sg13g2_sram/lef
```

相关源码位置：
- `rtl/ecp5/top/MIPSPL_ECP5.v:270-313`（复位/输入同步器）、`rtl/ecp5/top/ulx3s_85f.lpf:1-46`（板级约束）；
- `rtl/ecp5/top/top_dcm_ecp5.v`、`rtl/ecp5/top/pll_50_10.v`（PLL/时钟分配）；
- `rtl/ecp5/tisa/timer_controller.v`（单时钟 + `tmr_tick` CE 实现；原双时钟/阻塞赋值审计点已解决）；
- `rtl/asic/fabulous/`（FABulous 四 PDK top/instance/SRAM macro 初步实验，见 `rtl/asic/fabulous/README.md`）；
- `rtl/ecp5/mem/blockram_br.v`、`rtl/ecp5/mem/sram_bridge.v`、`rtl/mem/sram_macro_wrap.v`、`rtl/mem/bram_wrap.v`（存储替换接口）；
- `docs/eMIPS_phaseB_port_report.md`、`docs/eMIPS_open_flow_port_addendum.md`（旧流程/路线背景）。
