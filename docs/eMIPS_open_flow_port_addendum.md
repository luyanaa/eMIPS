# 补充报告：把 eMIPS 移植到 nextpnr / OpenROAD 开源 flow 的可行性评估

> 配合主报告 `eMIPS_project_review_and_modernization.md` 阅读。回答一个问题：**如果不用 Vivado/ISE 这类厂商工具，而是走 nextpnr（开源 FPGA P&R）或 OpenROAD（开源 ASIC RTL→GDS）路线，eMIPS 怎么改、能保留什么、代价是什么？**

---

## 0. 一页结论

| Flow | 能保留 eMIPS 什么 | 最大缺口 | 适配工作量 | 判断 |
|---|---|---|---|---|
| **nextpnr-ECP5**（Yosys + nextpnr + Trellis/ecppack） | TISA 全套 + **静态扩展槽** + UART/Timer/GPIO/中断 | **没有可用的运行时部分重配置（DPR）流程**（ECP5 硬件具备后台重配置/部分帧写能力，但开源 CAD 没有成熟的分区 PR 流程） | 中：去原语、3 个黑盒重写、PCLK→CE、外设替换、三态→mux | **可行，性价比最高，建议先做** |
| nextpnr-xilinx / F4PGA（7-series） | 同 ECP5；逻辑/BRAM 更多，Xilinx 生态贴近 | 同样没有 DFX 开源流程；nextpnr-xilinx 时序数据弱、布线慢 | 同 ECP5 + Xilinx 原语适配 | 可用但没必要首选；要 DFX 仍得回 Vivado |
| **OpenROAD / LibreLane（ASIC，sky130 / gf180 / IHP SG13G2）** | TISA 硬核 + **编译期固定的扩展槽** | ASIC 没有 PR：动态扩展只能靠 eFPGA 或硬化为固定加速器；SRAM/IO/padring 要重做 | 中大：去 `initial` 复位、去三态、单时钟、存储器宏化、外设大幅精简 | 可行："eMIPS-ASIC" |
| **OpenROAD + FABulous eFPGA 槽** | TISA 硬核 + **运行时可变 bitstream 的 eFPGA 扩展槽**（FABRIC_CONFIG 由 CPU 写 bitstream / WARMBOOT 重载） | eFPGA 面积/时序代价；需要设计 eMIPS 专用扩展接口 tile；fabric 规模不大（数百~数千 LUT4 级） | 中（在 eMIPS-ASIC 基础上加 FABulous 集成） | **最贴近 eMIPS 原意**，适合研究/tapeout |

**一句话**：开源 FPGA 流（nextpnr）能给你"全开源 + 可复现"，但拿不到 eMIPS 的"运行时热加载"；开源 ASIC 流（OpenROAD）能给你"造一颗 eMIPS 芯片"，但要复原"动态扩展"就必须把扩展槽做成 **eFPGA**（FABulous 已有硅验证 + 帧级部分重配置 + nextpnr 集成，且已有 Greyhound 这样"RISC-V 核 + 紧耦合 eFPGA"的完整先例）。如果既想要全开源又想要运行时 PR，最现实的是学术路线：eMIPS 本身就是一个理想的"开源 DPR 流程"评测负载。

---

## 1. 两种 flow 对 eMIPS 意味着什么（本质差异）

- **nextpnr** 是 FPGA 的布局布线器（arch 包括 iCE40、ECP5、Gowin、Nexus、Xilinx 7-series 等，通常配 Yosys + 对应 bitstream 工具如 prjtrellis/ecppack、Apicula、prjoxide、XRAY/FASM）。它面向**静态整片配置**：一次生成一个完整 bitstream。ECP5 器件级有后台重配置手段（见 §3.4），但 nextpnr 没有"静态区 + 可重配置分区 + 部分 bitstream"的流程。
- **OpenROAD** 是 ASIC 的 RTL→GDS 工具链（Yosys 综合 + OpenROAD 布局/CTS/布线/STA + Magic/KLayout/Netgen signoff；由 ORFS 或 LibreLane 这类 flow 驱动）。ASIC **没有配置存储器**：芯片流片后 ISA/硬件固定，"动态加载扩展"在物理上不存在，只能在架构层用 eFPGA/可重构互连/时分复用去近似。
- 两者共同点（也是 eMIPS 移植前的公共前提）：
  1. **Yosys 可综合**：支持 Verilog-2005 很成熟；SystemVerilog 用 `read_slang`（基于 slang/sv-elab）已能覆盖大部分可综合子集，但复杂结构仍需先在开源前端上验证。
  2. **去掉厂商专有原语**：`DCM_ADV`/`PMCD`/`BUFGMUX_VIRTEX4`/`BUFG`/`IBUFG`/`IOBUF`/`busmacro_*` 在开源流里都不存在；`xpm_*` 也不存在（那是 Xilinx 的）——内存要写成可推断的 `reg` 数组或目标原语。
  3. **去掉/替换 3 个 CoreGen 黑盒**（`blockram_br`、`regfileblock`、`wrregfifo_fg`），写成行为级可综合代码。
  4. **PCLK→时钟使能**（主报告 §6.2）：对两种 flow 都是必做，否则开源 STA 会被这种"逻辑产生的时钟"搞死，或者把整个设计卡在 ~5 MHz。
  5. **三态总线→显式 mux**：`DATA_MEM_TR`/`IOBUF` 这类片内三态在现代 FPGA 和 ASIC 上都不合适；改成 mux + 顶层双向 IO 原语（FPGA）或 IO cell（ASIC）。
  6. **许可不变**：eMIPS 源码仍是 Microsoft Shared Source 1.0（非商业、衍生同许可）。Yosys（ISC）、nextpnr（ISC）、OpenROAD（Apache-2.0）、FABulous（Apache-2.0）、LibreLane（Apache-2.0）都是宽松许可，工具本身没有障碍；但你不能因为换了开源工具就把 eMIPS 代码重新按 MIT/Apache 发布。

---

## 2. nextpnr 路线

### 2.1 器件/板卡选择

| 选项 | 资源 | 评估 |
|---|---|---|
| **ECP5 LFE5U-85F**（如 ULX3S 85F：32 MB SDRAM、USB-UART、SD 卡） | **83.6k LUT4、3.66 Mbit BRAM、259 IO**（Mouser/datasheet） | **首选**。原设计基线约占 XC4VLX25（10,752 slices / 24.2k logic cells / 21.5k FF / 1.87 Mbit BRAM）的 80%，扩展槽 ~12%；85F 的 LUT 约 3.5×、BRAM 约 2×，余量充足，足够多放几个实验配置 |
| ECP5 LFE5U-45F | ~43.8k LUT4、~1.9 Mbit BRAM | 也够（基线约 20k LUT 等效），但选 85F 更稳（ULX3S 85F 板子常见） |
| ECP5 LFE5U-25F | ~24.2k LUT4、~1.1 Mbit BRAM | 紧：基线 80% LX25 ≈ 19k logic cells，加扩展 12% 后 LUT 接近打满，BRAM 只有 LX25 的 ~60% → 不建议 |
| iCE40 UP5K / HX8K | 5–8k LUT4 | 太小，放不下 TISA |
| Artix-7（nextpnr-xilinx / F4PGA） | 例如 A7-100T：63.4k LUT、4.9 Mbit BRAM | 可以，但 nextpnr-xilinx 时序数据有限、布线比 ECP5 慢（ORConf'19 作者说法）；且 F4PGA 的 7-series 流程同样没有 DFX。除非手头已有板子，否则先用 ECP5 |

> ULX3S 的 32 MB SDRAM 可以替代原 ML401 的 ZBT SRAM；但**第一步别急着写 SDRAM 控制器**——把外部 SRAM/Flash/SystemACE 全砍掉，用一个片上 BRAM 窗口（ECP5-85F 有 3.66 Mbit ≈ 468 KB）充当指令+数据内存，足够跑 `tb/` 里的小测试。

### 2.2 RTL 改造清单（Yosys / nextpnr 友好）

| 项目 | 现状 | 改法 |
|---|---|---|
| 顶层 | `MIPSPL_FPGA3.v` 用 71 个 bus macro + `top_dcm` + `iobuf*` | 新建 `MIPSPL_ECP5.v`：拉平 `extension0`（`assign` 直连），顶层只留 CLK、RESET、UART TX/RX、LED/按键 |
| 时钟 | `DCM_ADV`×2 + `PMCD` + `BUFGMUX_VIRTEX4` | 用 ECP5 `EHXPLLL`（或先用板载 25 MHz 直接跑，低速 bring-up）→ 再上 50/100 MHz；`SLOW_FASTN` 删掉 |
| PCLK | `clockmaster` 逻辑翻转 `pclk_reg`，各模块 `pclkcnt` 边沿检测 | 改成 `pclk_rise_en`/`pclk_fall_en` 单拍使能（与主报告 §6.2 一致） |
| 外设 | memory_controller 里 17 个控制器（sysace/flash/sram/lcd/ps2/vga/eth/ac97/pwr…） | 只保留：UART（或精简版）、Timer、GPIO（LED/按键）、中断控制器、Boot BRAM；新增一个 `bram_mem_controller` 顶替 `0xFFFD0000` SRAM 窗口（容量可选 64–256 KB）；其余删掉 |
| 存储黑盒 | `blockram_br`(128×32, `bram2.coe`)、`regfileblock`(32×32 2R1W)、`wrregfifo_fg`(84→42 FIFO) | 全部写成行为级 `reg` 数组/同步 FIFO；Yosys `synth_ecp5` 的 `memory_libmap` 会推断到 `DP16KD`（BRAM 初值用 `$readmemh` 或 `INIT` 参数，`bram2.coe` 转成 `.mem`/hex 即可） |
| 寄存器堆 | 时间复用 4 读 2 写 + 写 FIFO | 行为保持不变；32×32 只有 1 kbit，Yosys 可能直接推断成分布式 RAM/FF 阵列，都没问题 |
| 三态/IO | `DATA_MEM_TR`、`IOBUF`、`iobuf4/16/32` | 内部三态→mux；板级 IO 用 `TRELLIS_IO`（或直接顶层 `inout` 由 nextpnr 处理）；UART 只留 TX/RX 两个脚 |
| 黑盒原语 | `DCM_ADV`、`PMCD`、`BUFGMUX_VIRTEX4`、`IBUFG`… | 删/换；仿真时继续用 `*_ice.v` |
| 复位/初始化 | 大量 `initial` 块给寄存器赋初值 | FPGA 上 Yosys 会把 `initial` 当 FF 上电初值（可用），但为了将来 ASIC 与形式化，Phase 2 应统一改成显式复位（BRAM/FIFO 初值除外） |
| 语言 | Verilog-2001、`casex`、`defparam` | `synth_ecp5` 能吃 Verilog-2005；如转 SV，统一用 `read_slang`（Yosys 0.68+）并先在 lint 里过一遍 |

### 2.3 最小工具链命令流（示意）

```bash
# 1) 综合（Verilog-2005 直接读；SV 用 read_slang）
yosys -p "read_verilog -I TISA rtl/*.v; synth_ecp5 -top MIPSPL_ECP5 -json build/top.json"

# 2) 布局布线（ULX3S-85F：CABGA381，speed grade 6；LPF 里写引脚 + FREQUENCY 约束）
nextpnr-ecp5 --85k --package CABGA381 --speed 6 \
    --json build/top.json --lpf ulx3s.lpf --textcfg build/top.config

# 3) 打包 + 下载（SRAM 或写 SPI Flash 多镜像）
ecppack build/top.config build/top.bit
openFPGALoader -b ulx3s build/top.bit        # 或 --write-flash
```

- 时序/约束：`LPF` 给 `LOCATE` 引脚和 `FREQUENCY`；nextpnr-ecp5 是时序驱动的，但时序模型精度不如 Vivado，**先按 25–50 MHz 约束 bring-up**，跑通再往上摸。
- 验证：`yosys sim`/Verilator 做 RTL 回归，再用 `ecppack` 后的 bitstream 上板跑 `tb/` 的 `t1..t4`、`tprintf`、`mmldiv64_test2`；`openFPGALoader` 可反复烧 SRAM，迭代很快。

### 2.4 动态重配置（DPR）：现状与替代方案

**现状（要点）**：

- ECP5 的 sysCONFIG 支持 **dual-boot/multi-boot**（外部 SPI Flash 多镜像）、**TransFR**（现场升级）、bitstream 加密；Project Trellis 文档还说明可用 **`LSC_WRITE_ADDRESS` 写部分帧** 并配合 **`BACKGROUND_RECONFIG`** 做部分重配置（帧地址映射目前只有 45k 器件完整文档化）。
- **但开源 CAD 没有可用的分区 PR 流程**：Yosys + nextpnr 目前只出"整片 bitstream"；TU Graz 2025 的毕业论文项目正是在"给 iCE40/ECP5 的开源 Yosys+nextpnr 工具链补 DPR 能力"（明确说 DPR 在今天的开源 FPGA flow 里基本缺失）。F4PGA（Xilinx 7-series / iCE40 / ECP5 / EOS S3）也不提供 DFX。
- 所以走 nextpnr 时，"eMIPS 的运行时扩展加载" 有三种处理方式：

| 方案 | 做法 | 评价 |
|---|---|---|
| **静态扩展槽**（推荐先做） | 把扩展当普通逻辑直接编译进整片，多个实验用不同的完整 bitstream；重新烧 SRAM（秒级）或重启 | 最简单；`mmldiv64`/`load_return`/eBug 的**功能**都能复现，只是没有"热切换" |
| **多镜像 + 重启切换** | 用 ECP5 multi-boot / SPI Flash 多镜像（或 SD 卡存 bitstream + 小 loader 从 SPI 读）冷切换整片 bitstream | 分钟/秒级切换，不是 per-slot PR；能做"版本切换演示"，不是真正的动态扩展 |
| **把 eMIPS 当 DPR 研究负载** | 基于 ECP5 硬件能力（`BACKGROUND_RECONFIG` + 帧写）改造/扩展 nextpnr 或写部分帧级 flow 工具 | 是研究课题，不是现成方案；但 eMIPS 的"静态 TISA + 可换 extension 槽 + 运行时加载"恰好是绝佳 benchmark（有真实 workload 与旧对照数据） |

> 顺带：ECP5 的开源生态里已经有成熟的多时钟/BRAM/DSP/PLL 支持；把 PCLK 改成 CE 后整个 TISA 在 ECP5 上是"普通同步设计"，no surprise。先做静态版，把"是否真需要 DPR"这个问题留给实验结果。

### 2.5 预期与验收

- **目标**：ULX3S-85F 上跑起 `MIPSPL_ECP5`：bootloader 从 BRAM 起 → UART 跑 `tprintf`/`t1..t4` → 静态编入 `mmldiv64` 跑 `mmldiv64_test2` 通过。
- **资源**：基线 TISA 预计占 85F 的 15–30%（用 `nextpnr-ecp5 --report` 出 LUT/FF/DP16KD 利用率）；扩展（mmldiv64）加 2–5%。
- **频率**：CE 重构后预期能跑几十 MHz（先在 25/50 MHz 下收敛；相对原 5 MHz 是数量级提升，但根因是微架构改造而不是 ECP5 本身）。
- **产出**：`docs/port_nextpnr_ecp5.md`（改了什么、命令、时序报告、与 Vivado DFX 版的对照）。

---

## 3. OpenROAD 路线（ASIC）

### 3.1 两条子路线

| | **A. eMIPS-ASIC（静态）** | **B. eMIPS-ASIC + FABulous eFPGA 扩展槽** |
|---|---|---|
| 扩展槽是什么 | 若干**编译期固定**的扩展（普通 RTL 模块），或干脆只留接口 | 一块 **eFPGA fabric**（LUT4+FF、可选 regfile/SRAM/MAC tile），bitstream 由 CPU 写入配置端口或从 SPI Flash 重载 |
| 动态扩展 | ❌ | ✅（帧级部分重配置） |
| 难度 | 低–中（就是"单时钟 + 外设瘦身 + 去 initial/三态"的移植） | 中–高（还要生成 fabric、设计 eMIPS↔eFPGA 接口 tile、写 bitstream loader 驱动） |
| 适合 | 验证"eMIPS 在 130/180nm 能跑、面积/功耗多少" | 发"可动态扩展处理器在开源硅上的现代版"这类工作 |

### 3.2 Flow 与 PDK 选型

- **Flow 控制器**：**ORFS**（OpenROAD-flow-scripts，Tcl/Make 驱动）或 **LibreLane**（OpenLane 2 的后继，2025 年改名，Python 驱动，支持 padring 生成、多 PDK）。两者核心都是 Yosys + OpenROAD + OpenSTA + Magic/KLayout/Netgen。
- **PDK**（OpenROAD 官方列出的开源 PDK：GF180 180nm、SKY130 130nm、Nangate45、ASAP7 预测 7nm；LibreLane 主推 SKY130/GF180，IHP SG13G2 在推进）：
  - **SkyWater SKY130**：生态最成熟（Caravel、Open MPW、ChipIgnite、TinyTapeout 都基于它），PDK 自带经硅验证的 `sky130_sram_macros`（OpenRAM 生成的 1 KB/2 KB/4 KB/8 KB 1RW SRAM，含 32×256、32×512 等）；高密度库 `sky130_fd_sc_hd`。
  - **GlobalFoundries GF180MCU**（180nm）：标准单元、IO、SRAM 宏齐备，LibreLane 支持；便宜、面积宽松。
  - **IHP SG13G2**（130nm BiCMOS）：PDK 含标准单元、IO cell 库、**6 种 SRAM 宏（64×64 → 2048×64）**；Open MPW 班车活跃，LibreLane/ORFS/FABulous 都在接入中。是"新一代开源 tapeout"的热门选项。
  - **ASAP7**：预测性 7nm PDK，只适合学术对比，不能流片。
- **SystemVerilog**：Yosys 用 `read_slang` 读 SV（slang 覆盖 ChipsAlliance SV 测试集大部分），或者退一步保持 Verilog-2005 可综合子集——对老 eMIPS 代码来说，后者改动最小。

### 3.3 ASIC 改造清单（在 §2.2 基础上再加）

| 项目 | 为什么 | 怎么改 |
|---|---|---|
| `initial` 寄存器初值 | ASIC 没有上电配置内存，`initial` 会被忽略 | 全部改成显式同步复位；BRAM/ROM 初值改成逻辑常量的 ROM 或 mask options |
| 多时钟域（MEMCLK/SRAMCLK/USARTCLK/TMRCLK/CLK_IN_PER） | ASIC 时钟树/CTS 与 STA 复杂 | 砍到 **单时钟 + CE**（ChipIgnite 的 Caravel 提供外部时钟）；UART 分频用 CE；不再需要 DCM/PMCD/PLL |
| 片内三态 | 标准单元库无三态（除 IO） | mux 化 |
| 黑盒存储 | 没有 CoreGen | 32×32 regfile 用 1k FF（便宜）或 SRAM 宏；128×32 boot ROM 用组合 ROM（case 语句常量化）；84→42 FIFO 用 FF 小 FIFO；外部 SRAM/Flash 窗口改成片上 SRAM 宏（建议 4–64 KB，sky130_sram_macros/OpenRAM/SG13G2 宏） |
| 板级外设 | sysace/flash/gpio 的板级控制器在 ASIC 里没有对象 | 只保留 UART（可保留原 usart_controller 的 MMIO 接口）、Timer、GPIO（接 GPIO pad）、中断控制器；其它全删 |
| 顶层 IO | 旧顶层是 FPGA 引脚 IO（4/16/32 位 IOBUF） | 用 PDK 的 IO cell 库做成一个简单 padring（LibreLane 有 padring 生成）；或走 Caravel/ChipIgnite harness 的 Wishbone/GPIO/LA 接口 |
| 复位/时钟约束 | SDC 必须写对 | 用 ORFS 的 `constraint.sdc`：`create_clock`（如 50 MHz 起步）、`set_input_delay/output_delay`；先跑 `sta` 看余量 |
| DFT/DFM | — | 先不做；OpenROAD 会查天线/DRC/LVS（Magic + Netgen） |

### 3.4 规模、面积、频率——先给个量级感（需综合实测）

- 原基线 ≈ 80% × XC4VLX25（24,192 logic cells / 21,504 FF）。**粗估** TISA 在 ASIC 标准单元下约 **2–4k 触发器、2–4 万 NAND2 等效门**（32×32 寄存器堆若用 FF≈1024 FF；乘除器、5 级控制、寄存器堆 mux 是大头；存储控制器删掉后反而变小）。
- 面积：sky130 `hd` 库 NAND2_X1 约 8 µm²；按 30–50% 利用率、含布线，核心约 **0.3–1 mm² 量级**（不含 SRAM 宏和 padring）。Caravel/ChipIgnite 的用户项目区是 ~10 mm² 量级（对 GHAZI SoC 的报道），放 eMIPS 绰绰有余；TinyTapeout 的单 tile 面积远不够。
- 频率：把 PCLK 全局等待去掉、单时钟后，130/180nm 上这类 5 级 32 位核通常能到 **数十 MHz**（具体看综合与 STA；不要照搬 FPGA 的 100 MHz 预期）。原来的 ~5 MHz 是架构问题，不是工艺问题。
- Shuttle 选项：Efabless **ChipIgnite / Caravel**（Sky130，含测试框架与管理核）、**IHP Open MPW**（SG13G2）、TinyTapeout（太小，只能做子模块/实验）。

### 3.5 路线 B：用 FABulous eFPGA 做"动态扩展槽"（和 eMIPS 最匹配）

**FABulous 是什么**（一句话）：海德堡大学开源的 eFPGA 生成框架，CSV 描述 fabric → 生成 RTL/GDS；CAD 用 Yosys + nextpnr（2.0 起集成 LibreLane 做 GDS）；**已在 TSMC 180/Sky130/IHP SG13G2/GF180/28nm 共 12+ 次 tapeout**；Apache-2.0；**支持帧级部分重配置**（可运行时重配 fabric 的局部区域）。

**Greyhound（已有先例，几乎是 eMIPS 的现代开源转世）**：CV32E40X RISC-V 核 + FABulous eFPGA，IHP SG13G2 130nm；fabric 规模 **784×LUT4+FF、98×MUX、7×SRAM(4KiB)、7×MAC、14×Register file、1×WARMBOOT、1×CPU_IRQ、4×CPU_IF**；bitstream 有三条加载路径：
- CPU 写 `FABRIC_CONFIG` 外设的 `REG_BITSTREAM` 直接灌 bitstream（@50 MHz 约 13.3 ms）；
- SPI 控制器模式（上电从外部 SPI Flash 取，16 个 slot 各 0x4000 字节，可由 `WARMBOOT` tile 触发换 slot；@50 MHz 约 5 ms）；
- SPI 从模式（外部主控灌入，@10 MHz 约 22.5 ms）。
eFPGA 可做自定义指令扩展（CPU_IF）、自定义外设、或独立 FPGA——**正好对应 eMIPS 的"扩展指令 / 外设模式 / 独立"三种用法**。

**对 eMIPS 的映射建议**：
1. **TISA 硬核**：按 §3.3 做成 ASIC 核，扩展接口保留"窄子集"：RF 2 读 1 写（或 4 读 2 写做成多周期）、数据访存通道、`RI/ACK/GR/EN` 握手、`EN/LD/TR/PR/PRIV` 控制寄存器（可映射进 CSR/MMIO，由 OS/裸机驱动写）。
2. **eFPGA 槽**：用 FABulous 生成 ~2–4k LUT4 的 fabric（对照原扩展 ≈ 12% × 21.5k LUT4 ≈ 2.5k LUT4 的量级），加上 regfile/SRAM tile 以匹配 eMIPS 的寄存器堆/访存语义。
3. **接口适配**：FABulous 的 `CPU_IF`/`CPU_IRQ` tile 是按 RISC-V/通用协处理器风格做的；eMIPS 的接口更"横"（4R2W + 改 PC + MA/WB 重入）。务实做法是先做 **CFU/XIF 风格子集**（操作数+结果+访存请求，不支持改 PC），把 `load_return` 类扩展改成"返回地址 + 核内分支"；或按 FABulous 的 CSV tile 机制定义一两个 eMIPS 专用 tile（如 `EXT_RF`、`EXT_STATE`）。
4. **加载/卸载流程**：bitstream 由 TISA 核写 `EXT_CONFIG` 外设（→ fabric 的 FrameData/FrameStrobe，等价于 Greyhound 的 `FABRIC_CONFIG`）；整 fabric 切换用 `WARMBOOT` 从 Flash slot 重载；对应原 eMIPS 的 `LD/EN` + SystemACE 加载器。
5. **软件**：裸机或 Zephyr 的 driver：`load_ext(bitstream)` → 写控制寄存器（EN/PR/TR）→ 执行 → 卸载；GCC 侧用内联 asm 宏生成自定义指令（CFU 风格），替代 BBTools/M2V 的一部分职责。

**风险/代价**：eFPGA 的 LUT4 fabric 比硬连线（mmldiv64 这种小逻辑）慢且耗面积（一个 32×32 乘法/除法在 LUT4 fabric 里会很大）；对"加速器"类扩展不一定划算——更值钱的是 **eMIPS 原本的"可加载/可替换/权限受控"机制**在你的研究里值多少。另外 FABulous 2.0 的 LibreLane 集成与文档仍在快速演进（beta），需要按版本锁定。

---

## 4. 保留度 / 工作量 / 风险对照（三目标汇总）

| 维度 | nextpnr-ECP5 | OpenROAD 静态 ASIC | OpenROAD + FABulous eFPGA |
|---|---|---|---|
| 运行时动态扩展（原 eMIPS 灵魂） | ❌（只能静态或整片冷切换；或自己做 DPR 研究） | ❌ | ✅（帧级 PR + FABRAM_CONFIG/WARMBOOT 加载） |
| 细粒度流水线接口（4R2W、改 PC、重入） | ✅ 全保留（静态） | ✅ 可保留（固定扩展） | ⚠️ 需缩为可映射子集（CPU_IF/CFU 风格）或自定义 tile |
| 可移植的主要改动 | PCLK→CE、3 黑盒、去原语、外设替换、三态→mux | 再加：去 `initial`、单时钟、SRAM 宏、padring | 同左 + fabric/loader/接口 tile |
| 工具成熟度 | 高（ECP5 是 nextpnr 最成熟目标之一）；时序精度中等 | 高（ORFS/LibreLane + sky130/gf180 已量产验证大量设计）；IHP 较新 | FABulous 硅验证 12+ 次，但 2.0/LibreLane 集成为 beta |
| 成本 | ULX3S-85F 几百元级 | MPW/班车费用（TinyTapeout 便宜但放不下；ChipIgnite/IHP MPW 需预算） | 同 ASIC + eFPGA 面积开销 |
| 许可 | 工具宽松；eMIPS 仍 Shared Source 1.0 | 同左 | 同左 + FABulous Apache-2.0 |
| 建议角色 | **第一站**：验证 CE 重构、Yosys 可综合、快速迭代 | **第二站（可选）**：面积/频率/流片 | **研究旗舰**：eMIPS 思想的现代 "silicon" 表达 |

---

## 5. 推荐执行顺序（接主报告 Phase 1–2 之后分叉）

```
Phase 1 仿真复活 (Verilator/cocotb + 3 黑盒行为模型)
   │
Phase 2 RTL 现代化 (SV/去 initial/去 defparam/casex/PCLK→CE/单时钟/CDC/SVA)
   │
   ├──► Phase 3N：nextpnr-ECP5 静态版 (2–4 周)
   │       MIPSPL_ECP5 顶层 → yosys synth_ecp5 → nextpnr-ecp5 → ecppack → ULX3S
   │       验收：tprintf + mmldiv64_test2 通过；资源/时序报告
   │
   ├──► Phase 3V：Vivado DFX（只有这里能拿到成熟运行时 PR；主报告 §6.5）
   │
   └──► Phase 3A：OpenROAD 静态 ASIC (4–8 周，sky130/gf180/IHP)
           ORFS/LibreLane：去板级外设、SRAM 宏、padring → GDS + STA
           └──► Phase 4A：+ FABulous eFPGA 槽（Greyhound 模板）
                   fabric ~2–4k LUT4 + EXT_CONFIG 驱动 + WARMBOOT 重载
```

**建议**：如果目标是"全开源 + 快速拿到可运行结果"——做 **Phase 3N（nextpnr-ECP5）**，把主报告的 DFX 阶段留作对比实验（Vivado DFX 仍是运行时 PR 的唯一成熟选择）。如果目标是"流片/发论文"——做 **Phase 3A + 4A**，FABulous eFPGA 方案能把 eMIPS 的"动态可扩展"原意在开源 ASIC 生态里复活，并且已有 Greyhound 作为参考设计。

---

## 6. 坑与注意事项

1. **Yosys 对 SystemVerilog 的支持是"可综合子集"**：`read_slang` 解析很全，但个别风格（复杂参数化、interface modport、类）可能在后续 pass 里出错；迁移时保持 SV 写法朴素（`logic`/`always_ff`/`always_comb`/`typedef enum` 即可，别上 class/interface 花活）。
2. **`initial` + X 传播**：`casex` 在 4 态仿真里会把 X 当通配符，迁移到 CE 重构时要重点回归"复位后第一拍"的状态（原设计靠 `initial` 给寄存器清零，仿真器里与 FPGA 上电行为并不完全等价）。
3. **ECP5 `DP16KD` 的端口/初始化约束**：32×32 寄存器堆与 128×32 boot ROM 会被 `memory_libmap` 映射到整块 18 kbit BRAM（利用率低但无所谓）；注意 read-during-write 语义与 `$readmemh` 路径。
4. **nextpnr 的时序精度**：不要拿 Vivado 的 Fmax 预期套 nextpnr；用 `LPF FREQUENCY` 约束并按报告中的关键路径迭代（如果关键路径在寄存器堆多路复用，先把时间复用读口改成流水线/切换方案）。
5. **ECP5 上的 DPR 别抱幻想**：Trellis 文档说硬件有能力（`BACKGROUND_RECONFIG` + `LSC_WRITE_ADDRESS`），但没有静态/RP 分区、blocker route、部分 bitstream 打包的开源流程；想做得先读 TU Graz 2025 的正在进行的 thesis 方向并准备自己改 nextpnr。
6. **OpenROAD 的 SRAM**：不要以为 Yosys 会"自动"把你 32 KB 的 memory 变成 SRAM 宏——要么用 PDK 现成宏（sky130_sram_macros / SG13G2 宏），要么用 OpenRAM 生成，再在 RTL 里例化硬宏并给 LEF/Liberty；OpenROAD 对宏单元要设 halo/placement。
7. **Caravel harness** 自带 PicoRV32 管理核与 Wishbone 总线：把 eMIPS 放进 user project 时，要么只用它的 GPIO/LA/Wishbone 接口做测试，要么绕开管理核直接用自己的 clock/reset——按 ChipIgnite 文档的 user_project_wrapper 接口来。
8. **IHP SG13G2**：PDK 与 IO/SRAM 库齐但成熟度标注为 preview；若首次流片，sky130 + ChipIgnite 的成功案例更多（VexRiscv、GHAZI 等 RISC-V SoC 都在上面跑过）。
9. **许可**：不要因为用开源工具而改变 eMIPS 源码的 Shared Source 1.0 约束；对外发布的移植版本仍须带原 LICENSE/版权声明，商用需 clean-room。
10. **eFPGA 的接口取舍要早定**：eMIPS 的 `PCNEXT`/`REMA`/`REWB`/4R2W 太宽，FABulous 的 CPU_IF 是窄接口；建议在 Phase 4A 之前先写一页接口映射表（哪些保留、哪些降级、哪些砍掉），否则会在 fabric tile 设计阶段返工。

---

## 7. 参考（补充主报告 §10）

1. F4PGA 文档（Yosys + nextpnr/VPR；目标含 Xilinx 7-series、iCE40、ECP5、QuickLogic EOS S3）：https://f4pga.readthedocs.io/en/latest/flows/f4pga.html ；https://f4pga.org/
2. TU Graz, *Exploring Open-Source FPGA Synthesis & P&R Toolchains for DPR*（2025 thesis proposal：开源 flow 缺 DPR，拟在 iCE40/ECP5 上扩展 Yosys+nextpnr）：https://www.tugraz.at/fileadmin/user_upload/Institute/ITI/Aktuelles_2025/Thesis/open_source_DPR.pdf
3. Project Trellis 文档，*Bitstream format — Partial Bitstreams*（ECP5 `LSC_WRITE_ADDRESS`、`BACKGROUND_RECONFIG`）：https://prjtrellis.readthedocs.io/en/latest/architecture/bitstream_format.html
4. Lattice ECP5 Family Data Sheet（dual-boot、bitstream encryption、TransFR）：https://www.mouser.com/datasheet/2/225/lattice_ECP5-1174597.pdf
5. LFE5U-85F 资源（83.6k LUT、3.66 Mbit embedded memory）：https://www.mouser.com/ProductDetail/Lattice/LFE5U-85F-7BG554C
6. Virtex-4 产品表（XC4VLX25：10,752 slices / 24,192 logic cells / 21,504 FF）：https://china.xilinx.com/publications/prod_mktg/Virtex-4Q_Product_Table.pdf
7. OpenROAD 文档（PDK 支持：GF180/SKY130/Nangate45/ASAP7）：https://openroad.readthedocs.io/en/latest/main/README.html
8. FOSSi Foundation, *LibreLane*（OpenLane 2 后继；Sky130/GF180；IHP 在途）：https://fossi-foundation.org/blog/2025-08-17-librelane/
9. Yosys 0.68 README（SV via slang/sv-elab，`read_slang`）：https://github.com/YosysHQ/yosys ；https://yosyshq.readthedocs.io/projects/yosys/en/latest/cmd_ref.html
10. OpenRAM in SkyWater 130nm（32-bit 1 KB dual-port SRAM 硅验证）：https://escholarship.org/content/qt9dc0v8g3/qt9dc0v8g3.pdf
11. IHP SG13G2 开源 PDK 概览（标准单元/IO/6 种 SRAM 宏；Sky130/GF180/IHP 对比）：https://zenodo.org/records/18008270
12. FABulous 文档（硅验证节点、帧级部分重配置、Yosys+nextpnr、LibreLane）：https://fabulous.readthedocs.io ；https://pypi.org/project/FABulous-FPGA/
13. Greyhound: *A RISC-V SoC with tightly coupled eFPGA on IHP SG13G2*（CV32E40X + FABulous；CPU_IF/WARMBOOT/FABRIC_CONFIG；bitstream 加载时延）：http://www.shturl.cc/25b8a0e750b836b04eda061ee869ffa1
14. GHAZI: *An Open-Source ASIC Implementation of RISC-V based SoC*（Caravel 用户区 ~10 mm²；sky130 hd）：https://www.techrxiv.org/users/688053/articles/680529
15. nextpnr-xilinx / Artix-7 支持现状（ORConf'19 *Scaling Up nextpnr*：时序数据有限、布线慢）：https://ds0.me/orconf19.pdf