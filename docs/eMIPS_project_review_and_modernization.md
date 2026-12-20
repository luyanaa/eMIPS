# Microsoft eMIPS v1.1 项目解读与现代化研究报告

> 分析对象：`/Users/yanlu/Downloads/emips-emips_v1`（含 `Microsoft eMIPS.pdf` 251 页手册、RTL 源码、预编译比特流、BBTools 二进制、测试程序）
> 分析日期：2026-12-17
> 方法：手册通读 + 全部 RTL 静态扫描（模块/原语/黑盒/时钟/接口统计）+ 公开资料（MSR 项目页与论文、AMD UG909、RISC-V 扩展接口资料）
>
> **注意（2026-12-20、2026-12-21 补充）**：本文描述的是清理前的原始发行包。文中提到的预编译比特流（`eMIPS_Configurations/`）、Win32 BBTools/m2v 二进制、`tb/` 预编译镜像、`bram2.coe` 与 VPI DLL 已从仓库移除并存档于仓外（`~/emips-ms-archive/`）；当前仓库用 `tools/mmchain`（mips-linux-gnu-gcc-14）按需从 `tb/` 源码重建全部测试镜像与 bram2 引导 hex，见 `docs/eMIPS_toolchain_port_report.md`。原 `eMIPS_Sources/Scripts/*.bat`（ISE 8.2i PR 流程）已从工作树删除（仍可在初始 git 提交中找回）；其临时跨平台替代 `scripts/emips_pr.py`、`scripts/README.md`、`tests/scripts/test_emips_pr.py` 与 ISE 残余约束 `eMIPS_Sources/Contraints/` 也已于 2026-12-21 清理（均可在 git 历史中找回），当前流程不再保留或依赖 ISE/运行时 PR。手册 `Microsoft eMIPS.pdf` 也已移至仓外 `~/emips-ms-archive/Microsoft eMIPS.pdf`。

---

## 0. 一页结论（TL;DR）

- **eMIPS 是什么**：Microsoft Research（Rick Pittman、Alessandro Forin 等，2006–2010）的"动态可扩展处理器"原型。固定部分叫 **TISA（Trusted ISA）**——一条 5 级顺序、单发射、大端 MIPS 流水线；可变部分是 **Extension 槽**——通过 Virtex-4 的 FPGA 部分重配置（Partial Reconfiguration），在运行时由软件加载/卸载"扩展指令"、在线监视器、甚至**可热插拔的片上外设**。核心卖点是：无需改编译器、只需给二进制打补丁（在热基本块前插入一条扩展指令）；扩展不在时该指令退化为 NOP，原始代码块继续执行（透明回退）。论文报告 2×–3× 加速。
- **这份仓库是什么**：2007 年 12 月发布的 **Release v1.1** 原始快照（ML401 板，Virtex-4 LX25 `xc4vlx25-10ff668`），无 git 提交历史；许可证为 Microsoft Shared Source License 1.0（仅非商业；衍生分发必须同许可）。后续版本（MSR 项目页）曾跑 NetBSD 4.0.1 于 ML402 / XUP(V5) / BEE3(4×V5)，并衍生出 M2V 编译器、eBug、可扩展外设、安全模型、比特流重定位、多核 eMIPS 等工作，但**这些后续代码不在此仓库**。
- **RTL 读出的最关键事实**（手册里未必展开）：
  1. **PCLK 不是自由运行时钟，而是"流水线节拍"同步信号**。全设计在 100 MHz `CLK` 上运行，`clockmaster` 用一个 4-bit 计数器和 `MDNE`（memory done）来翻转 `pclk_reg`；无访存等待时每 10 个 CLK 翻转一次 → **PCLK 满周期 20 个 CLK（200 ns ≈ 5 MHz）**，有任何未完成存储事务时还会继续拉低。所有流水级用 `pclkcnt` 边沿检测来"看"PCLK 边沿。整个 CPU 实际上是一个被内存握手拖住的多周期机器——这是 2007 年为简化调试做的折中（手册 6.3.3 原文承认"future work will decouple these"）。
  2. **扩展边界极宽**：顶层 `MIPSPL_FPGA3.v` 实例化了 **71 个 Virtex-4 8-bit LUT bus macro**（45 个 `r2l_async_narrow` + 26 个 `l2r_async_enable_narrow`），跨区信号约 568 根线；靠"端口时分复用"（同一组引脚在不同阶段扮演不同含义，如 `EXTADD` 复用为 NextPC/异常地址/PC_EX/PC_MA）才压到 71 个。
  3. **源码包不自洽**：3 个 Xilinx CoreGen 生成的黑盒未随包提供——`blockram_br`（bootloader+PMT 的 128×32 BRAM，初值在 `Bootloader/bram2.coe`）、`regfileblock`（32×32 寄存器堆 RAM）、`wrregfifo_fg`（84→42 bit 写缓冲 FIFO）。另依赖若干 Virtex-4 原语（`DCM_ADV`、`PMCD`、`BUFGMUX_VIRTEX4`、`BUFG`、`IBUFG`、`IOBUF`）。重新构建前必须先补齐/重写这些。
  4. **无 MMU、无 cache、无分支预测**；`memory_management_unit.v` 存在但未被实例化，`address_translation.v` 只做 kseg 地址换算（0x8/0x9/0xA/0xB 段）。
  4. 没有自带的 CPU Verilog testbench；验证靠外部 Giano 全系统模拟器和板级测试程序（`tb/` 192 个文件）。
- **现代化建议**：推荐"**先忠实移植到现代 FPGA DFX，再 RISC-V 重宿主**"两段式路线（详见第 6 节路线图）；如果只做一件事——先把**仿真复活 + 3 个黑盒重建 + PCLK→时钟使能**做掉，这一步成本最低、解锁一切后续工作。

---

## 1. 项目背景与定位

### 1.1 出处与时间线

| 时间 | 事件 |
|---|---|
| 2006-10 | Technical Report MSR-TR-2006-143《eMIPS, A Dynamically Extensible Processor》（Pittman, Lynch, Forin） |
| 2006–2007 | eMIPS 项目建立（MSR 项目页标注 Established: 2007-02-12）；ML401/Virtex-4 LX25 原型 |
| 2007-08-21 | Release 0.0（pre-release to Xilinx） |
| 2007-10-08 | Release 1.0（first release to TAMU） |
| 2007-12-21 | **Release 1.1（加入 eBug 调试器、扩展外设、软件文档，公开发布）← 本仓库** |
| 2007–2008 | 配套论文/报告：Extensible On-Chip Peripherals (TR-2007-120)、M2V (TR-2007-128)、eBug (TR-2007-155)、M2V 中断感知版 (TR-2008-110)、Security Model (TR-2008-121)、比特流重定位与自动布局 (TR-2008-111)、Where's the Beef?（TR-2008-130） |
| 2009–2010 | Multicore eMIPS (TR-2009-113)、可重配置自定义浮点指令 (TR-2009-157)、运行时部分重配置节能 (TR-2009-2017)、ICAP 流式 DMA 降低重配置开销 (TR-2009-150)、在线调度器 (TR-2009-41) |
| 后续平台 | MSR 项目页："eMIPS runs NetBSD on the Xilinx ML401/2 (Virtex V4) XUP (V5), and on the BEE3 (4×V5)" |

### 1.2 它要解决的工程问题

固定 ISA 的通用 RISC 处理器在嵌入式/专用场景里有三个结构性浪费：

1. **不灵活**：指令集在流片时固化，应用领域变化后无法演进；
2. **低效**：通用核心为覆盖最大应用空间而堆功能，多数嵌入式应用用不到；
3. **浪费**：不用的功能（如 FPU、某些外设）仍然占面积、耗电。

eMIPS 的答案是 **"固定核心 + 可运行时重配置的扩展槽"**：
- 固定区 = **TISA**（Trusted ISA）：最小可用的 MIPS-1 流水线 + 系统协处理器 + 自扩展所需的一切控制逻辑（包括安全敏感资源），永远在场；
- 可重配置区 = **Extensions**：由若干槽位组成（v1.1 只实例化 1 个槽，但 CP0 控制寄存器设计给 4 个槽留了位置），可在运行时由软件加载/卸载，既能**加指令**（加速基本块）、也能当**监视器/调试器**、还能当**外设**。

### 1.3 论文声称的贡献（手册 §1.1）

- 第一台完全基于动态可扩展处理器的、对通用多用户应用"安全"的工作站级实现；
- 把流水线**每一级**暴露给扩展，因此能做到此前做不到的优化：扩展内部**安全且一致的访存**、**多分支基本块**的优化、扩展内部**精确且可重启的异常**；
- 演示：OS、游戏、SPEC2000 integer 等，仅用少量扩展指令（每个应用几条）即得 **2×–3×** 加速。

---

## 2. 仓库解剖（有什么、缺什么）

### 2.1 目录清单

| 路径 | 内容 | 规模 |
|---|---|---|
| `Microsoft eMIPS.pdf` | Release v1.1 手册（251 页）：工具安装、ISE 8.2i PR 流程逐步截图、构建、软件流程、架构（§5）、扩展接口（§6）、参考（107 篇）、附录（示例扩展+构建脚本） | 6.1 MB |
| `eMIPS_Sources/Top/` | 顶层 `MIPSPL_FPGA3.v`（2182 行）；`top_dcm.v`（DCM_ADV×2 + PMCD + BUFGMUX_VIRTEX4×3，100/50 MHz 切换）；`iobuf4/16/32.v`；`bus_macros_pr.v` / `bus_macros_nonpr.v`（Xilinx 总线宏的行为模型，16 种方向×宽/窄×async/enable）；`*_ice.v`（仿真用简化版） | 11 个 .v，约 4.7k 行 |
| `eMIPS_Sources/TISA/` | 73 个 Verilog 文件，约 27k 行：五级流水线、冒险/前递、CP0、寄存器堆、存储接口与 11 个控制器、扩展控制器、LOCK、Giano 钩子、`to*` 边界汇集/多路复用模块 | 27,017 行 |
| `eMIPS_Sources/Extensions/` | 6 个示例扩展 + 模板：`mmldiv64`(3)、`load_return`(2)、`timer`(5)、`usart`(14)、`eBug`(35，含 `hw_watch`/`all_breaks`/`std` 变体)、`noext`(1)、`black_box`(1，即扩展端口模板 `extension0_black_box.v`) | 61 个 .v，约 6.0k 行 |
| `eMIPS_Sources/Contraints/` | `mips_fp.ucf`（PR floor-plan 约束：引脚 LOC、AREA GROUP、bus macro LOC）、`mips.ucf`、`mips_base.xcf`/`mips.xcf`（PlanAhead 约束）、`mips_fp.ucf` | 4 个文件 |
| `eMIPS_Sources/Bootloader/bram2.coe` | Bootloader 的 BRAM 初始化向量（128×32） | 131 行 |
| `eMIPS_Sources/Scripts/` | 16 个 `.bat`：ISE PR 流程命令（`ngdbuild/map/par`、`PR_VERIFYDESIGN`、`PR_ASSEMBLE`） | — |
| `eMIPS_Sources/Simulation/` | `testMIPS_ICE.v`（冒烟 testbench）、`decoder.v`（Icarus VPI 反汇编器）、`vvp.dll` 等 5 个 Windows DLL | — |
| `eMIPS_Configurations/` | 预编译比特流：`*_full.bit`（base、ebughw2、ebughw8）、`*_partial.bit`（mmldiv64、timer、usart、l_r、ebughw2、ebughw8、blank）、`pblock_ext0_blank.bit`；SystemACE CF 镜像 `emips_cf/` 及各 `.ace`、`xilinx.sys` | 6.7 MB |
| `bbtools/` | 10 个 Win32 PE 可执行文件（`bbfind` `bbmatch` `bbsort` `bbdump` `bbselect` `bbcat` `bbuniq` `bbmerge` `bbrewrite` `m2v`，另有 12 个 VC8 manifest）+ 2 个 DLL（`bbs.dll`/`bbw.dll`）；`m2v` 是 MIPS→Verilog 编译器 | 无源码 |
| `tb/` | 192 个文件：外设/指令/扩展测试的 C 与汇编源码 + 预编译 `.bin`/`.rel.bin`（`tsysace*`、`tgpio`、`tflash`、`thfs*`、`threads`、`tusart*`、`mmldiv64_test2`、`loadreturn`、`llsc_test`、`ext_test`、`snake`、`pload*`、`pmt` …）；`Software/BramLoader`（`bram2.s`、`bin2coe`、`download.c`）；`Software/eBug`（`emips2gdb.cpp` + exe）；链接脚本 `emips.x`（`OUTPUT_FORMAT("elf32-bigmips")`，起始 0x4000，默认 `-mips2`） | 2.9 MB |
| `LICENSE` | Microsoft Shared Source License 1.0 for Microsoft eMIPS | — |

### 2.2 缺失的依赖（重建前必须补齐）

| 名称 | 类型 | 用途 / 从 RTL 反推的规格 |
|---|---|---|
| `blockram_br` | Xilinx CoreGen BRAM（未提供 .xco/.ngc） | 128×32 深（`addr[6:0]`），单时钟 `clk = CLK_OUT_BRAM`，`we=MWE`，`din/dout` 32 位；初值为 `bram2.coe`（bootloader 代码，128 字） |
| `regfileblock` | 双口 RAM | 32×32 寄存器堆；端口 A 只读（`addra/clka/douta`），端口 B 读写（`addrb/clkb/dinb/web/doutb`），`rst` 复位；另有 32 个 `regfile00..31` 影子输出（调试/监视用） |
| `wrregfifo_fg` | 异步/双时钟 FIFO | 84-bit 入、42-bit 出（`fifo.v` 外层包装，`rd_clk=wr_clk=CLK`，同步使用），带 `empty/full`；用于寄存器写缓冲，`REGRDY` 依赖 `~full` |
| `DCM_ADV` / `PMCD` / `BUFGMUX_VIRTEX4` / `BUFG` / `IBUFG` / `IOBUF` | Xilinx UNISIM 原语 | 仅 `top_dcm.v`、`iobuf*.v` 使用；已有 `top_dcm_ice.v`、`iobuf*_ice.v` 无原语仿真替代 |
| `busmacro_xc4v_*` | Xilinx PR 总线宏库（NMC） | 顶层实例化 71 个；`bus_macros_pr.v` 只是空壳 module（真实现随 ISE PR 库交付），`bus_macros_nonpr.v` 是带逻辑的行为模型，可用于静态/仿真构建 |

---

## 3. 架构与微架构详解（结合 RTL）

### 3.1 系统框图（文字版）

```
                      ┌─────────────────────────── Virtex-4 LX25 (ML401, 100 MHz) ───────────────────────────┐
  RESET/CLK ──► top_dcm (DCM_ADV×2 + PMCD + BUFGMUX_VIRTEX4) ──► SYSCLK/MEMCLK/SRAMCLK/TMRCLK(10M)/USARTCLK  │
                      │                                                                                        │
                      │   ┌──────────── 固定区 TISA (mips) ─────────────┐      ║ 71× busmacro ║   ┌── 可重配置区 ──┐  │
                      │   │ clockmaster(pclk)  pipeline_arbiter  hazard   │      ║ (8-bit × 45 r2l║   │ extension0     │  │
                      │   │ instruction_fetch → instruction_decode →      │◄════►║  + 26 l2r)     ║◄═►│  (mmldiv64 /   │  │
                      │   │ execute → memory_access → write_back          │  ~568 wires            │  load_return / │  │
                      │   │ dataforward, registerfile4(4R/2W), CP0(r16)   │                        │  timer / usart │  │
                      │   │ memory_interface3: arbiter → bus_front →      │                        │  eBug / noext) │  │
                      │   │   memory_controller ──┬─ blockram_controller  │                        └────────────────┘  │
                      │   │                       ├─ sram_controller      │                                │
                      │   │                       ├─ flash_controller     │                           Pblock (≈12%)     │
                      │   │                       ├─ sysace_controller    │                                            │
                      │   │                       ├─ gpio/usart/timer/ic   │                                            │
                      │   │                       └─ extension_controller │                                            │
                      │   └───────────────────────────────────────────────┘                                            │
                      └────────────────────────────────────────────────────────────────────────────────────────────┘
                        外部引脚：ZBT SRAM 32b+4b parity、StrataFlash 32b、SystemACE(CF+JTAG)、USART、GPIO、DIP/LED
```

### 3.2 TISA：固定区里的东西

**流水线（5 级，顺序、单发射）**

| 级 | 模块 | 说明 |
|---|---|---|
| IF | `instruction_fetch.v` | 维护 PC，向存储接口发取指请求；PC 更新用 `pclkcnt` 测到 PCLK 上升沿才写 |
| ID | `instruction_decode.v` + `decode.v` | 用 `decode.v` 的 opcode 宏解码为控制信号；读寄存器堆（2 个普通读口）；分支判定；与扩展的 ID 解码器**并行竞争**（见 §3.4.1） |
| EX | `execute.v` / `datapathcontrol.v` / `alu.v` / `multiplier.v` / `shift.v` | ALU、32×32 乘除（HI/LO）、移位；逐级控制寄存器（`datapathcontrol.v` 1226 行，是整个控制路径的"数据通路控制表"） |
| MA | `memory_access.v` | load/store 地址计算；通过 `memory_interface3` 发数据访存请求 |
| WB | `write_back.v` | 写回寄存器堆（`registerfile4`） |

- **冒险/前递**：`hazard.v`（互锁停顿）、`dataforward.v`（MA/WB 前递到 ID/EX 的两个多路器）。
- **异常/中断**：`coprocessor0_sim.v`（约 1200 行；CP0 寄存器集合 + 异常向量 `RESET_EV=0xffff0000`、`GenExcEV=0x80000080`；含 `BD` 延迟槽位）；`interrupt_controller.v`；`tocp0.v` 把扩展的异常（`EXC/EXCADDR/EXCCODE/EXCPC`）汇入 CP0，支持扩展内部抛精确、可重启异常。
- **寄存器堆 `registerfile4.v`**：文档与端口给扩展 **4 读 + 2 写**（端口 1/2 读写复用，3/4 只读），但物理实现是**时间复用**：普通模式下 `rdstate` 在 2 个读口间 00↔01 交替；`GR`（扩展获授权）时在 4 个读口间 00→01→10→11 轮转（每 CLK 换一个读地址，结果存到 `RDDATA1..4reg`）；写走 `fifo wrbuf`（`wrregfifo_fg`）写缓冲，`REGRDY = GR & ~FULL_WRBUF & ~REGWRITE_WB & ~REGWRITE_MA`。手册给的延迟：读 4 个 CLK，写 5–7 个 CLK。
- **访存**：`memory_interface3.v` = `memory_arbiter`（锁存三路请求并串行化：**取指最优先 > 数据次之 > 扩展最后**）→ `memory_bus_front`（生成总线时序）→ `memory_controller`（地址译码到各外设控制器）。所有存储事务都是多 CLK 握手（`SRT` 开始、`DNE` 完成）。
- **地址映射（`memory_controller.v` L61–77）**：

| 基地址 | 外设 | v1.1 默认启用 |
|---|---|---|
| `0xFFFD0000` | SRAM（ML401 板载 ZBT SRAM） | ✅ |
| `0xFFFC0000` | DDRAM（预留） | ❌ |
| `0xFFFB0000` | Flash（StrataFlash） | ✅ |
| `0xFFFA0000` | Interrupt Controller | ✅ |
| `0xFFF90000` | USART | ✅ |
| `0xFFF80000` | Timers（2×64-bit：down + free） | ✅ |
| `0xFFF70000` | Watchdog | ❌ |
| `0xFFF60000` | GPIO（DIP/LED） | ✅ |
| `0xFFF50000` | IDE（System ACE CF 磁盘接口） | ✅ |
| `0xFFF40000`/`0xFFF30000`/`0xFFF20000`/`0xFFF10000` | LCD / PS2 / VGA / Ethernet（未实现/关闭） | ❌ |
| `0xFFF00000` | Power Management（stub） | ✅ |
| `0xFFEF0000` | AC97 | ❌ |
| `0xFFEE0000` | **Extension Controller**（外设扩展的配置/发现空间） | ✅ |
| `0xFFDF0000` | BlockRAM（bootloader + PMT） | ✅ |

- **片上存储**：`blockram_controller.v` → `blockram_br`（128×32，bootloader + 外设映射表 PMT）；`sram_controller.v`（ZBT SRAM 时序）、`flash_controller.v`、`sysace_controller.v`（System ACE 的 CF/IDE 接口，用于**运行时读比特流并用 JTAG 重配置 FPGA**）、`gpio_controller.v`、`usart_controller.v`、`timer_controller.v`、`interrupt_controller.v`、`power_management_controller.v`（stub）、`extension_controller.v`。
- **启动**：硬复位 → 从 BRAM 运行 bootloader（`bram2.s` 编译来的 `bram2.coe`）→ 读 GPIO/DIP 决定"从 USART 下载到 SRAM"或"跳 Flash"→ 扫描各外设 `BASETAG` 建立 PMT（Peripheral Mapping Table）→ 跳转到 0x4000/0x80000000 的映像（独立测试或 RTOS/NetBSD）。下载工具 `download.exe` / `serplexd`。

### 3.3 时钟体系（关键发现：PCLK 是同步节拍，不是时钟）

- 参考时钟：`top_dcm` 从 100 MHz 板钟派生 `SYSCLK`、`MEMCLK`（100/50 可切）、`SRAMCLK_INT`、`SRAMCLK`（带板级反馈去 skew）、`TMRCLK`(10 MHz)、`USARTCLK`，以及 System ACE 的 33 MHz `CLK_IN_PER_BUF`。
- **所有流水线触发器都挂在 `CLK/SYSCLK` 上**（全库只有 1 处 `always@(posedge PCLK)`，且在 `TISA.v` 的注释里）。各模块用移位寄存器 `pclkcnt <= {pclkcnt[0], PCLK}` 检测 PCLK 的上升/下降沿（`2'b01`/`2'b10`）来产生"写使能"。
- `clockmaster.v` 产生 `pclk_reg`：`4-bit dnecount` 在 `MDNE=1` 时递增；`dnecount==8` 时翻转 `pclk_reg` 并把计数置 15。**稳态下每 10 个 CLK 翻转一次 → PCLK 周期 20 CLK = 200 ns ≈ 5 MHz**；`MDNE=0`（还有存储事务没完）时计数停住、PCLK 保持低。本笔分析用小脚本按 RTL 精确复现了这一节拍。
- 含义：每条指令实际上要等所有访存（取指、数据、扩展访存）全部完成，才推进一拍；整个设计相当于"每拍 20 个 CLK 的多周期机"。手册 §6.3.3 明确说这是为了简化调试，并列为 future work。
- **若干半周期约定**（手册 §6.3.3–6.3.5）：扩展必须在 PCLK 上升沿驱动信号、保持到下降沿（存储接口在下降沿采样）；`PCNEXT`/`REMA`/`REWB` 在 PCLK 下降沿拉起、上升沿生效。这些"边沿上的协议"是全设计最脆弱的部分之一。

### 3.4 扩展子系统（eMIPS 的核心创新）

#### 3.4.1 CP0 寄存器 16：Extension Control Register（`coprocessor0_sim.v`、`TISA.v` L633）

32 位 = 4 个 8 位切片（EXT0..EXT3 基址 0/8/16/24），v1.1 只实现切片 0。每切片字段：

| bit | 字段 | 含义 |
|---|---|---|
| 0 | `EN` | 使能执行：高则扩展可参与指令竞争，并可访问 RF/存储接口 |
| 1 | `LD` | 已加载（image 装入槽位、可被调用）；LD 1→0 会给非外设扩展一个 PCLK 周期复位 |
| 2 | `TR` | Trap Enable：扩展被禁用（EN=0）时，属于它的指令若 TR=1 则触发 TISA 的 Reserved Instruction 异常；TR=0 则当 NOP |
| 4:3 | `PR` | 2-bit 优先级；**TISA 固定优先级 2'b10**；仲裁用 `>=`，所以扩展 PR≥2 即可在冲突中胜出 |
| 5 | `PER` | Peripheral 模式：扩展作为内存总线外设响应访存（占用地址空间） |
| 6 | `PRIV` | 信任模式：允许打开寄存器和存储监视口（snoop/监控端口）；默认 0 不信任 |
| 7 | `CLK` | 扩展时钟/复位控制：为 0 时拉复位并关扩展时钟（省电/隔离坏扩展）。

#### 3.4.2 流水线仲裁协议（`pipeline_arbiter.v` + 手册 §6.3.1）

1. 每个 PCLK 上升沿，PC 与 INSTR 同时给 TISA 解码器和各扩展的 ID 解码器。
2. 认识该指令的解码器把 `RI` 拉低（低有效）。`pipeline_arbiter` 按 `PR` 做菊花链式优先级比较，决定赢家：`EXT0_W = ~TISA_W & EN_EXT0 & (RI_ID | EXT0VTISA) & (~EN_EXT1 | EXT0VEXT1)` 等。
3. 扩展赢 → `EN` 拉高一个 PCLK 周期；若扩展需要多拍，就拉高 `ACK` → 仲裁器给 `GR` 并把流水线停顿（`EXTSTALL`），把 RF/存储/PC 接口切给扩展；扩展完成后清 `ACK`，下一拍 `GR` 落下、流水线恢复。
4. 输给扩展的那条指令在 TISA 里被替换成 **NOP**（bubble）；若扩展置 `PI`（Passive/Parallel Instruction），则 TISA 仍照常执行该指令、扩展只是旁路观察/并行做事（eBug 就靠这个）。
5. 重新进入流水线：扩展可在释放流水线前把结果直接写进 TISA 的**流水线寄存器**：
   - `REMA`（Re-enter at MA）：在最后一拍把要写进 MA 级寄存器的信号驱动到复用端口上（`RDREG2[0]=REGWRITE_EX`、`WRDATA1=ALURESULT_EX`、`EXTADD=PC_EX` …，手册 p.236 有完整映射表）；
   - `REWB`（Re-enter at WB）：同理注入 WB 级。
   这避免再花一个完整 PCLK 周期。
6. 若 TISA 和所有扩展都不认识该指令 → `RI_PA` 触发保留指令异常。
7. 异常冲刷：`EXC / EXC_OUT / EXCEXT` + `EXCADDR / EXCCODE / EXCPC` 进 `tocp0`，支持精确、可重启异常（M2V 的"事务化写回"论文进一步把扩展内部的中断/异常做到可恢复）。

#### 3.4.3 扩展的接口面（`extension0_black_box.v`、`toext.v`、`to*` 系列）

| 接口 | 信号（经端口复用） | 能力 |
|---|---|---|
| 解码/仲裁 | `PC(32)`, `INSTR(32)`, `RI`, `PI`, `EN`, `ENEXT`, `ACK`, `GR`, `EXTNOP_EX/MA` | 认领指令、并行/被动执行、请求/获得流水线 |
| 寄存器堆 | `RDREG1..4(5b)` + `RDREG1..4DATA(32b)`、`REGWRITE1/2` + `WRDATA1/2(32)`、`REGRDY/FULL/EMPTY`、`fspecial`；以及监视口 `REGWRITE1/2_RG`、`WRDATA1/2_RG`、`WRREG1/2_RG` | 最多 4 读 2 写；写经 FIFO 缓冲（5–7 CLK 延迟）；PRIV=1 才可开监视 |
| 存储 | `MOE/MWE/BLS/HLS/RNL/MLOCK`、`MADDR_OUT(32)`、`MDATA_OUT(32)`、`MDATA_IN(32)`、`MDATA_VLD`；外设模式：`MY_ADDR`, `DNE`, `SRT`, `WE`, `OE`, `BYTES` | 直接发 load/store（PCLK 上升沿驱动、下降沿被采样）；可做 unaligned/byte/half；外设模式下当总线从设备 |
| PC/异常 | `PCNEXT` + `EXTADD(32)`、`EXC/EXC_OUT/EXCEXT` + `EXCADDR/EXCCODE/EXCPC` | 改 PC（分支/跳转）；抛异常 |
| 重入 | `REMA`, `REWB` | 注入 MA/WB 级流水线寄存器 |
| 外设热插拔 | `PRESENT_OUT`（串行 key）、`WANT_INTR_OUT`、`PRIVILEGE_OUT`、`INT_OUT`、`EXTCLK_EN` | 发现/中断/特权声明/时钟控制 |
| 时钟/复位 | `CLK`, `PCLK`, `RESET`, `LDEXT`, `EXTCLK_EN` | — |

**外设热插拔协议（`lock.v` + `extension_controller.v`）**：扩展外设上电（CLK 打开）后，在 `PRESENT_OUT` 上**串行发送一段 key 比特流**；`lock.v` 把它与系统 key 比对，匹配才 Assert `PRESENT` → Extension Controller 产生中断 → OS 通过扩展控制器的配置空间（BASETAG 寄存器 `0x0000`、CONTROL 寄存器 `0x0004`：slot、peripheral/privilege/intr 请求、size=0x20 等）询问需求、分配地址空间/中断、写 `EN` 进入运行态；卸载时清 `PRESENT` 并回收资源。该机制把"外设"也变成可运行时插拔的扩展（timer、usart 两个示例即此模式）。

#### 3.4.4 物理边界与布局

- `MIPSPL_FPGA3.v` 里 **71 个 bus macro 实例**（`busmacro_xc4v_r2l_async_narrow` ×45、`busmacro_xc4v_l2r_async_enable_narrow` ×26，每个 8 bit）把 `TISA` 的 `_EXT0e` 信号与 `extension0` 的 `_EXT0i` 信号跨边界相连；`mips_fp.ucf` 用 `INST "bmi*bm*" LOC = SLICE_X..Y..` 手工把它们钉在可重配置区域边界上（要求 x 能被 4 整除、y 能被 2 整除）。
- 手册 §6.4：baseline eMIPS 约占 LX25 **80%** 面积，扩展槽约占 **12%**（一条左侧长竖条 Pblock），空间非常紧。
- `Scripts/eMIPS_PR_*.bat` 的流程：`ngdbuild → map → par` 生成 base routed ncd / 各扩展 routed ncd → `PR_VERIFYDESIGN` → `PR_ASSEMBLE` 得到 full/partial bit 文件；然后用 System ACE 打包成 CF 镜像（`emips_cf.iaf/ipf` + `xilinx.sys`）。

### 3.5 示例扩展（附录 A）

| 扩展 | 类型 | 认领方式 | 用到的接口 | 干什么 |
|---|---|---|---|---|
| `mmldiv64` (`mmlite_div64.v` 1227 行) | 加速器 | opcode `6'b011110`（0x1E，`SLL128`） | 4 读 2 写 RF、PCNEXT、REWB | 把 MMLite 64 位除法里的"4 寄存器 128-bit 左移一位 + 条件分支"做成一条扩展指令：并读 4 个寄存器→1 拍移位→分两次写回→必要时改 PC→从 WB 重入 |
| `load_return` (`ext_op7c_instr_v2.v`) | 加速器 | opcode `6'b011111`（0x1F，`OP7C`） | RF、memory read、PCNEXT、REMA | 一条指令完成"从栈取返回地址、更新 SP、跳转"三条指令；从 MA 重入 |
| `timer` | 外设 | 热插拔 key → 外设模式 | 存储从口、扩展控制器、中断、`PER` | 追加一个与内置 timer 软件接口一致的双 64-bit 计数器 |
| `usart` | 外设 | 同上 | 存储从口、GPIO 引脚 (`RX/TX`)、中断 | 用板上空闲引脚提供第二个固定波特率 USART |
| `eBug hw2 / hw8` (`Extensions/eBug/hw_watch/`) | 调试/监视器 | `BREAK` 指令 + `PI` 被动并行 + PRIV 监视口 | 全部监视口、RF、memory、PC | 进程内 GDB 风格的断点/单步/2 或 8 个硬件 watchpoint；通过 `emips2gdb` 与 GDB 串口协议对话 |
| `noext` / `blank` | 占位 | — | — | PR 空槽（防止综合优化掉区域）；`pblock_ext0_blank.bit` |

### 3.6 工具链与端到端工作流

**编译/打补丁/生成硬件（手册 §2.3、§4）**：
1. `gcc 4.2.0` + `binutils 2.17` + `gdb 6.6`（均以 `--target=mips-elf` 自建；GDB 需打一个"software single step"小补丁），Cygwin/Windows XP，`MMLITE_SDK` 环境变量，`compile4.cmd` / `c_compile4.cmd` 产出 `.bin` 与 ELF（`emips.x`：`elf32-bigmips`，默认 `as -mips2`）。
2. **BBTools**（Win32 闭源二进制）：`bbfind -b foo.rel` 生成基本块数据库 `.bbs` → 在 **Giano** 全系统模拟器（带 `BBS_SUPPORT`）跑程序，按 `DynamicReplicationCount` 回写 `.bbs` → `bbsort/bbsdump/bbselect/bbcat/bbmatch` 选出热块生成 `.bbw`（基本块模式文件）→ 编辑 `.bbw` 选扩展指令编码 → `bbfind -m foo.bbw foo.rel foo.exe` 把扩展指令**插到**热块前（原块保留）。
3. **M2V**（`m2v foo.bbw foo.v`）：把 MIPS 基本块直接编译成 Verilog 扩展（后续 TR-2008-110 加了访存与中断的"事务化"支持；手册诚实警告 "first version has many and rather severe limitations"）。
4. Xilinx ISE 8.2i + PR 工具 + PlanAhead：综合 Top/TISA/Extension → PR 流程（bus macro 固定、路由数据库、`PR_VERIFYDESIGN`/`PR_ASSEMBLE`）→ full bit + 各扩展 partial bit。
5. 打包：`.ace` → System ACE CF 镜像；`ace2se` 把"软件 ELF + 扩展 ACE + 签名"合成 **SE（Secure Executable）镜像**，由 MMLite 的 loader 识别：先加载扩展 image（但不使能），再装软件、开线程、使能扩展。
6. 板级：Impact/JTAG、DIP 开关、或 RTOS 下 `tsysace.exe` 通过 System ACE 读 CF 里的 `.ace` 做动态重配置。
7. RTOS：**Microsoft Invisible Computing (MMLite)**，`nmake TARGETCPU=mips TARGETTYPE=release TOOLS=gnu`；NetBSD 4.0.1 移植是后续版本（不在本仓库）。

**一条典型"扩展加速"的完整因果链**：编译 → 插桩/打补丁 → 扩展 bit 流加载进槽 → 写 CP0 r16（LD=1, EN=1, PR=2/3 等）→ 程序执行到扩展指令 → 仲裁胜出 → TISA 插 NOP → 扩展读 4 寄存器/访存/移位 → 写回 FIFO → REWB/REMA 注入流水线 → 没有该扩展时指令按 TR 位决定 NOP 回退或陷阱。

---

## 4. 设计评析：亮点、隐患与时代痕迹

### 4.1 亮点（值得继承的思想）

1. **"固定信任基 + 可运行时替换的全部其余功能"**：TISA/Extension 的分区边界就是安全边界——CP0、配置、仲裁都在固定区，扩展只能通过被仲裁的接口做事；`PRIV`/`KEY`/`PER` 是 2007 年就出现的"加速器权限/发现/隔离"模型，和今天的 DFX shell/role、secure boot、IOMMU 思路同脉。
2. **暴露全部流水级**：扩展可以拿 4 读 2 写寄存器口、直接访存（经仲裁）、改 PC、从 MA/WB 重入、抛精确异常——比今天大多数"紧耦合协处理器接口"（CFU / CV-X-IF 只给操作数+结果）激进得多，能覆盖"多分支基本块/函数返回序列/带分支的循环块"。
3. **透明二进制补丁 + NOP 回退**：不改编译器、不重编译，扩展缺失时仍然正确运行——工程上很优雅。
4. **外设也可动态插拔**：把"扩展"概念从指令扩展到 I/O 和调试。
5. **完整的"研究闭环"**：profile→选块→自动生成硬件→打补丁→动态加载→安全模型→能耗，全套论文/工具链齐备，是很好的研究脚手架。

### 4.2 局限与现代化障碍（RTL 静态扫描证据）

| # | 问题 | 证据 | 影响 |
|---|---|---|---|
| 1 | **PCLK 伪时钟 / 全局内存互锁**：稳态 ~5 MHz，任何访存未完成都不推进 | `clockmaster.v` L100–140；`pclkcnt` 边沿检测遍布 73 个 TISA 文件 | 性能上限极低；与现代单时钟 + 时钟使能/多级流水设计范式冲突，是重构最大手术 |
| 2 | **缺失 3 个 CoreGen 黑盒** | `memory_controller.v` 例化 `blockram_br`；`registerblock.v` 例化 `regfileblock`；`fifo.v` 例化 `wrregfifo_fg`，全库无模块定义 | 没有原厂 `.xco/.ngc` 无法直接重建；必须按行为反推重写 |
| 3 | **依赖 Virtex-4 专有原语与工具** | `DCM_ADV`/`PMCD`/`BUFGMUX_VIRTEX4`/`BUFG`/`IBUFG`/`IOBUF`；71 个 bus macro；ISE 8.2i + PlanAhead + System ACE | 现代 Vivado 不支持 Virtex-4；必须换原语 + 换 DFX 流程 |
| 4 | **跨区接口过宽（≈568 根）且靠复用** | 71 个 8-bit busmacro；端口注释里同一信号有 4–5 种含义（`EXTADD`、`RDREG2`、`RDREG4`…） | DFX 下 partition pin 数量/跨区时序压力巨大；复用协议让验证/调试极其痛苦（用错阶段就全错） |
| 5 | **时钟/边沿约定脆弱** | 「PCLK 上升沿驱动、下降沿采样」「下降沿拉起 REMA、上升沿锁存」；PCLK 低时保持 | 一旦改成 CE 架构必须重定协议；在时序收敛/CDC 分析里是雷区 |
| 6 | **老式 Verilog 风格** | 全库 147 个 .v，Verilog-2001；`initial` 块 87+（含复位初值）；`defparam` 32 处；`casex` 72 处；无 package/interface/struct；`to*` 系列大部分是纯搬运的 wrapper | 需系统迁移到 SystemVerilog；lint/形式化/可综合审计需要清理 |
| 7 | **无 MMU/无 cache/无分支预测**；无虚拟内存 | `memory_management_unit.v` 未实例化；`address_translation.v` 只做 kseg；多用户"安全"只能靠软件/扩展约定 | 无法跑现代 Linux/虚拟内存工作负载（NetBSD 版是另一个未发布的版本） |
| 8 | **工具链闭源/失传** | BBTools、M2V 只有 Win32 PE；Giano 需单独下载（旧版 Windows）；GCC 4.2/Cygwin 1.5；GDB 6.6 要手工打补丁；`.bat` 构建 | 复现门槛高；BBTools/M2V 需重写或替代 |
| 9 | **验证资产薄弱** | 仅 `Simulation/testMIPS_ICE.v`（跑个复位+clk 的冒烟 TB）+ `decoder.v` + Windows VPI DLL；无自检 testbench、无断言、无覆盖率 | 现代化前要先把验证地基补上 |
| 10 | **许可约束** | `LICENSE` = Microsoft Shared Source 1.0：非商业可用（含分发衍生），商业只能引用参考；衍生源码须同许可、保留版权 | 公开发布/商业方向前必须确认；商业化考虑 clean-room 重写 |
| 11 | 其它 | `coprocessor0_sim.v` 命名；注释里 "Revision 1.1 Bug Fixes"；`ext_op7c` 等文件名带版本；`eMIPS_Sources` 内文件为只读权限；仓库无 commit 历史 | 维护/追溯需要先 `git init` 基线提交 |

---

## 5. 现代化：目标、约束与可选路线

### 5.1 先定目标（决定一切后续取舍）

| 目标 | 说明 | 推荐路线 |
|---|---|---|
| **A. 研究平台/论文**：保留 eMIPS 的"动态可扩展"灵魂，跑在现代 FPGA 上，可继续做扩展/安全/调度研究 | 需要 DFX 动态重配置 + 可运行软件栈 | 推荐 **路线 B（RISC-V 重宿主 + DFX）** 或 **A（忠实移植）** |
| **B. 复现/教学**：在真实硬件上重现 2007 年的 demo（mmldiv64 加速、eBug、热插拔 timer） | 时间最短、最可控 | 路线 A，且先做"静态扩展"再上 DFX |
| **C. 做成可用的现代 SoC 组件**：性能、生态、可维护性优先 | 不必固守 MIPS/细粒度流水线接口 | 路线 C（解耦加速器） |

**硬约束**：
- 许可：Microsoft Shared Source 1.0（非商业、衍生同许可）。学术/个人研究 OK；任何商业产品或对外商业服务需另做干净室实现或取得授权。
- 原板 ML401 / Virtex-4 / ISE 8.2i / PlanAhead / System ACE 均已停产或不再被现代工具支持（Vivado 从 7 系列起支持，不含 Virtex-4）。
- BBTools / M2V / Giano 只有旧 Win32 二进制，无源码。

### 5.2 三条路线对比

| 维度 | **路线 A：忠实移植（MIPS 保留）** | **路线 B：RISC-V 重宿主** | **路线 C：现代解耦 SoC** |
|---|---|---|---|
| 做法 | 保留 TISA+RTL 与扩展接口协议；把 Virtex-4 原语/黑盒/总线宏/System ACE 换成现代等价物；单时钟 CE 化；Vivado DFX | 换 RV32IM 核（Ibex / CV32E40X 等）+ CFU/XIF/custom opcode 槽，重写扩展接口与 CP0→CSR/MMIO，DFX 槽保留 | 把扩展变成 AXI 主/从加速器（RoCC 风格/DMA），保留 PR 动态加载 |
| 保留 eMIPS 思想 | ★★★★★（寄存器 4R2W、PC 修改、MA/WB 重入、PI 并行、外设模式全保留） | ★★★☆（寄存器/访存保留，**改 PC 不支持**，重入语义要丢/改写；PI 可做 trace） | ★★（细粒度流水线耦合丢失，只剩"可重配加速器"） |
| 工作量 | 中（RTL 改造 + 3 黑盒 + DFX + 板级外设） | 中大（新核 + 新接口 + 新工具链 + 新 OS/调试） | 中（新 SoC 集成，但要重写扩展） |
| 生态/前景 | 旧 MIPS 软件栈仍可用（现代 mipsel-elf GCC/LLVM 还在），学术复现价值高 | RISC-V 生态（GCC/LLVM/QEMU/Spike/GDB/OpenOCD/Ebrick/riscv-dv）现成，论文/合作最友好 | 工业界最易落地 |
| 风险 | 协议时序语义（半周期/边沿）迁移易错；扩展端口宽；社区小 | CB-X-IF/CFU 不支持分支/PC 修改 → load_return 类扩展要重设计；需重建 BBTools/M2V 替代 | 失去 eMIPS 最独特的东西 |
| 建议 | **第一步都先做**（Phase 1–3） | **二期目标**（Phase 4） | 作为可选分支 |

> **推荐**：Phase 0–3 走路线 A（把工程、仿真、DFX 链路打通，跑起 mmldiv64/eBug 复现）；Phase 4 启动路线 B（RV32 + CFU/XIF，DFX 槽）作为"eMIPS-RV"新研究平台；路线 C 只在需要落地到产品时考虑。

---

## 6. 现代化逐维度指南（旧 → 新 对照）

### 6.1 HDL / 语言 / 验证

| 现在 | 现代化做法 |
|---|---|
| Verilog-2001，`initial` 初值、`defparam`、`casex`、手工多路器 | SystemVerilog-2012：`logic`/`always_ff`/`always_comb`/`typedef enum`/`package`/`interface`/`unique case`；去掉 `defparam`（参数覆盖）；`initial` 只留给 BRAM/FIFO 初值；显式同步复位（复位树 + `xpm_cdc`） |
| `to*.v` 纯搬运 wrapper + 端口复用 | 用 `interface` 把"扩展<->TISA"协议打包（如 `ext_pipe_if`, `ext_rf_if`, `ext_mem_if`, `ext_cfg_if`），在边界统一打拍/断言 |
| 无自带 TB，靠 Giano | Verilator + cocotb / SystemVerilog UVM-lite 自检 TB：外设模型（SRAM/BRAM/UART/ICAP）；把 `tb/*.c` 用现代 `mipsel-elf-gcc` 重编为回归；`riscv-arch-test`/`riscv-tests`（若走 B 路线） |
| 无断言/形式化 | 对 `pipeline_arbiter`（互斥/优先级/公平）、`extension_controller`（配置状态机）、`memory_arbiter`（优先级/饥饿）写 SVA；SymbiYosys/Jasper 可选 |
| Lint 缺位 | `verilator --lint-only -Wall`、`slang`、`svlint`；Vivado `report_drc`；CI 里跑（GitHub Actions / 本地脚本） |

### 6.2 时钟与复位

- **把 PCLK 变成时钟使能**：`pclk_tick`（单拍脉冲）取代 `pclk_reg` 的物理翻转；所有 `casex({pclkcnt,...})` 改成 `if (pclk_rise) / if (pclk_fall)`；保留"上升沿/下降沿"语义时用两相 CE（`pclk_rise_en`、`pclk_fall_en`），不要再造一个时钟。
- 时钟域清单（需要 CDC 审计）：`CLK/SYSCLK`（100 M）、`MEMCLK`（100/50 M）、`SRAMCLK_INT`（至 100 M）、`SRAMCLK`（板外去 skew 回环）、`USARTCLK`（100 M）、`TMRCLK`（10 M）、`CLK_IN_PER`（33 M，System ACE）。现代化后大多可合并为单时钟 + CE，只保留 UART/外部接口的同步器。
- 复位：统一为异步置位、同步释放（或 `xpm_cdc` 复位同步）；删除"用 initial 当复位"的逻辑（ASIC/仿真更干净）。
- 若上 7 系列/UltraScale+：用 `clk_wiz`/MMCM 替代 DCM+PMCD+BUFGMUX；跨区（RP 边界）控制信号按 UG909 要求寄存/单扇出。

### 6.3 FPGA 原语与 IP 对照表

| 2007（Virtex-4） | 现代（AMD 7-series / UltraScale+ / Versal） | 备注 |
|---|---|---|
| `DCM_ADV` ×2 + `PMCD` + `BUFGMUX_VIRTEX4`×3 + `BUFG/IBUFG` | `MMCME2_ADV`/`MMCME4_ADV` 或 `clk_wiz` IP；`BUFGCE`/`BUFGMUX_CTRL`；`IBUFG`/`IBUF` | 100 MHz 输入 → 100/50/10 MHz；`SLOW_FASTN` 可删（固定 100 M） |
| `IOBUF`（4/16/32 位） | 顶层 `IOBUF` 原语或 `inout` + 属性；三态总线在片内建议改 AXI 不复用双向总线 | ML401 的外设总线可整体替换 |
| `busmacro_xc4v_*`（71 个） | **不再需要**：Vivado DFX 用 Pblock + partition pin 自动跨区布线；用 `DFX Decoupler`（AXI4-Lite/AXI4-Stream/自定义接口）在重配置期间隔离 | 这是流程变化最大的一处：旧 bus macro 是硬约束路由，新流程由工具自动插 partition pin |
| `blockram_br`（128×32, coe 初始化） | `xpm_memory_spram` / `xpm_memory_sdpram`（或 `(* ram_style="block" *)` 推断）+ `INIT_FILE("bram2.coe")` | 先写行为模型，Phase 3 再换 XPM |
| `regfileblock`（32×32 双口） | 两个 `xpm_memory_sdpram`（或 1 个 simple-dual-port + 寄存器旁路） | 注意 read-during-write 语义与 `rst` 清零；保留 32 个影子输出做监视 |
| `wrregfifo_fg`（84→42） | `xpm_fifo_sync`（FWFT 模式待核实）/ 自己写环缓冲+gray 指针 | 需要从 `registerfile4.v` 的用法反推空满时序 |
| `IBUFG` 板级 SRAM 时钟反馈 | 现代板不适用（用内部 MMCM 反馈） | — |
| `coprocessor0_sim.v` 命名 | 统一重命名为 `coprocessor0.sv` | — |

### 6.4 存储/外设/总线

- 旧模型：单一内存总线 + 每外设固定基址（`BASETAG` 寄存器 + `memory_controller` 内译码）；外设的 `PMT` 由 bootloader 探测。
- 现代替代（推荐）：**AXI4-Lite 互连**（`axi_interconnect`/`axi_crossbar`）+ `axi_bram_ctrl`/`AXI DDR (MIG)` + `axi_uartlite`（或 16550）+ `axi_timer` + `axi_gpio` + `axi_intc`；保留原 `memory_controller` 作为“legacy bridge”（包一层 AXI4-Lite slave→原总线），这样 TISA 的存储接口一行不用改，Phase 3 可以先这么干再逐步替换。
- 启动/加载：去掉 System ACE 与 CF；bit 流放 BRAM/DDR（或通过 UART/JTAG 下载）；bootloader 改从 BRAM 或 ROM 启动，`download.exe`/serplexd 换成简单 UART/serial 或 JTAG 下载脚本；Flash 驱动可删。
- 若保留 ML401 外设做"复古复现"：原板 UCF 引脚/电压（Virtex-4 3.3V/2.5V）与现代 7 系列开发板电平/引脚不同，需重排引脚；不推荐。

### 6.5 动态重配置：Virtex-4 PR → Vivado DFX

| 2007 做法 | 现代 DFX 做法（UG909） |
|---|---|
| ISE 8.2i PR + PlanAhead：bus macro 硬 LOC；静态路由数据库；`ngdbuild/map/par` + `PR_VERIFYDESIGN/PR_ASSEMBLE` | Vivado：对 RP 设 `HD.RECONFIGURABLE`；Pblock 画区域；partition pins 由工具插入（不需要 bus macro）；RM 单独综合/实现；`pr_verify`/`report_dfx` 验证所有配置；`write_bitstream` 出 full + partial `.bit` |
| 边界**硬性**由 bus macro 固定 | 边界由分区引脚 +（强烈建议）**DFX Decoupler** 隔离：重配置期间把 RP 输出钳到中性值；7 系列可设 `RESET_AFTER_RECONFIG` 用 GSR 复位 RM；UltraScale+ 对 RP 输入要求单扇出、在 RM 内先寄存再扇出 |
| System ACE（CF+JTAG）+ 33MHz 的 `sysace_controller` 在芯片内读 CF 喂 JTAG | 片内 **ICAP** 自配置：7-series `ICAPE2`；UltraScale/UltraScale+ `MCAP`；Zynq `PCAP`；IP：**AXI HWICAP** / DFX Controller / Partial Reconfiguration Controller IP；用一个小 DMA/FIFO 把 partial `.bit` 从 BRAM/DDR 流给 ICAP；PS 侧用 Linux `FPGA Manager` + device tree overlay（Zynq/MPSoC），裸机写 ICAP 驱动 |
| 寄存器控制：CP0 r16 + Extension Controller | 保留（CSR 或 MMIO 控制块）；加载/卸载流程 = OS 驱动写控制块 + ICAP 控制器 + decoupler 握手；`RESET_AFTER_RECONFIG` 后按 `EN/LD/PR/TR` 恢复 |
| 器件：Virtex-4 LX25（DFX 需整片手工布局 12%） | 器件支持（UG909）：几乎全部 7 系列 V/K/A/Zynq-7000（**不含 Spartan-7、Artix-7 A12T/A25T**）；UltraScale 全量产；UltraScale+ 全量产（含 Zynq MPSoC/RFSoC）；Versal（受限器件除外）。吞吐/工具：`pr_verify`、abstract shell（RM 编译提速，可 3–10×，内存低一个量级，且不暴露静态设计细节）。 |
| 安全：PRIV 位 + LOCK key | 现代原语：bitstream 加密 + RSA 认证（注意：**部分比特流的认证在 7 系列上仅限 Zynq 经 PCAP**；加密 partial bit 只可在整片加密封装前提下用同一 key；Zynq 的加密 partial 不可走 ICAP/MCAP）→ 做"扩展权限"时要结合 secure boot/attestation 设计；RP 隔离靠 decoupler + 软件权限。 |

> 实务建议：**先做"static extension"（无 PR）版本**——用 `bus_macros_nonpr.v` 或直接拉平层次、去掉 `extension0` 边界，在单板上把 mmldiv64 跑通并测速；再把同一个 `extension0` 包成 RP 做 DFX。DFX 的坑集中在 decoupler/复位/时钟与 partition pin 上，分层推进最省时间。

### 6.6 自定义指令接口：eMIPS vs 现代方案

| 接口 | 形态 | 寄存器访问 | 访存 | 控制流（改 PC） | 动态加载 |
|---|---|---|---|---|---|
| **eMIPS extension**（2007） | 自定义端口、跨 PR 边界、时分复用、每流水级可插 | 4R+2W（含监视口） | 直接（仲裁后的总线主口） | ✅ `PCNEXT`/分支，可从 MA/WB 重入 | ✅ 运行时 PR + CP0 r16 |
| **CFU-LI**（Composable Custom Function Unit spec，2020s） | 紧耦合、valid/ready、可组合 | CFU-LI 操作数/结果（rs1/rs2/rs3 → rd） | 可选 CFU memory 接口 | ❌（无分支类指令） | 静态实例为主（可结合 DFX） |
| **CV-X-IF**（OpenHW，CV32E40X） | 指令 offload 到外部协处理器（issue/commit/memory/result 接口） | GPR 读写 | 可选 load/store 接口 | ❌ | 静态 |
| **RoCC**（Rocket/Chipyard） | 解耦协处理器（2 读 1 写，可扩展共享 D-cache/TLB，可中断） | 2 in / 1 out | TileLink 直连 | ❌（中断/异常有） | 静态（可配 PR） |
| **RISC-V custom opcode** | 编码层：custom-0 0x0B、custom-1 0x2B、custom-2 0x5B、custom-3 0x7B | — | — | — | — |

启示：
- eMIPS 的"全流水级暴露 + 控制流 + 重入"在今天的接口里**没有完全等价物**；映射到 RISC-V 时：`mmldiv64` 类（纯数据+写回）可直接做 CFU/XIF 指令；`load_return` 类（改 PC）要拆成"扩展给返回地址 + 核内 jalr"，或保留一个"核内分支扩展"通道（自制，不在标准 CFU/XIF 范围）。
- 若目标是发"动态可扩展 RISC-V"论文：**RISC-V 核 + CFU/XIF 槽 + DFX RP 槽 + OS 驱动动态加载**本身就是有辨识度的组合——现有 CFU/XIF 文献大多不做运行时 PR 加载/卸载，eMIPS 的思想在这里正合适。
- 同时保留 eMIPS 的"扩展缺失→NOP 回退"语义需要设计：RISC-V 上未实现自定义指令默认是 **illegal instruction 异常**，不是 NOP。可选：(a) 用 TR 位/trap handler 模拟 NOP；(b) 运行时由 loader 改写指令字（启用时才写入自定义指令，禁用时写回 NOP）；(c) 编译器/链接器配合生成两套代码段。这是路线 B 必须先决策的语义问题。

### 6.7 工具链与软件栈现代化

| 2007 | 现代建议 |
|---|---|
| GCC 4.2 / binutils 2.17 / GDB 6.6，Cygwin，Windows XP | 路线 A：现代 `mipsel-elf-gcc`/LLVM（或 `mips-elf` 大端，确认 endianness 与 `-mips2`）；路线 B：`riscv32-unknown-elf-gcc`/LLVM；GDB multiarch / OpenOCD；Linux/macOS/WSL 脚本（Makefile/CMake + Python） |
| 手工 `.bat` + ISE GUI 步骤 | 版本化 Tcl 脚本：Vivado 批处理 `vivado -mode batch -source build.tcl`；`make`/`just` 驱动；CI（Verilator 回归 + lint + 综合审计） |
| **BBTools**（闭源 Win32） | Python 重写：`pyelftools` 读 ELF + `capstone` 发现基本块/生成 `.bbs`/`.bbw` 等价物 + 打补丁；或 LLVM tool/pass；profile 用 QEMU plugin / Spike / Verilator coverage / `perf` 替代 Giano 的 `DynamicReplicationCount`；`bbfind -m` 的"插入扩展指令"用 `objcopy --update-section`/自写 ELF patcher（或直接在 `.text` 偏移处重写指令） |
| **M2V**（MIPS 基本块→Verilog） | 方案一：Vitis HLS（C 描述块→IP，但要注意其接口不是 eMIPS 的流水线耦合接口，需包一层 extension wrapper）；方案二：CFU Playground 的 `cfu-gen`/Chisel/nMigen 生成器或 Calyx/XLS 类工具；方案三：自研 LLVM IR/Dataflow graph→FSM+datapath（学术上最可控，可复用 M2V 论文的 path-based scheduling 思路） |
| **Giano** 全系统模拟器 | QEMU（有自定义指令插件/CFU 插件机制，如 Nuclei NICE plugin 模式）、Spike（RISC-V）、**Verilator + cocotb**（RTL 级，速度快）、Renode（多节点系统仿真） |
| **MMLite** RTOS + `ace2se` SE 镜像 + `tsysace` + SERPLEXD | 裸机（现有 tb 测试）+ Zephyr/FreeRTOS；或 Linux + `FPGA Manager` + DT overlay（Zynq/MPSoC）；镜像封装 = ELF + partial bitstream + JSON/DTBO + 可选签名（替代 SE 格式）；调试：eBug → RISC-V Debug Spec（DM/hart）+ OpenOCD，或把 eBug 的监视器扩展映射到 trace 端口 |
| 串口下载 + 串口 GDB | JTAG/UART 下载 + OpenOCD；或 Vivado `program_hw_devices` 脚本 |

### 6.8 性能/微架构现代化（"不只是移植"的部分）

1. **PCLK→CE 重构后**：给 IF/ID/EX/MA/WB 真正的单周期（或分级多周期）节拍，引入通用 hazard/forwarding 已存在；下一步是给 IF 加指令 cache/BRAM，数据侧用 BRAM/DDR 的流水化 AXI。
2. 目前每取一条指令都要走一次多 CLK 的内存仲裁；现代做法是 IF 侧独立 instruction memory port（Harvard BRAM），D 侧独立 data port，扩展访存做成 FIFO/AXI 主口（不再和取指抢同一条串行仲裁）。这样 PCLK 的"等内存"耦合自然消失。
3. 多扩展槽：原 CP0 r16 有 4 个 8-bit 切片，v1.1 只实例化 1 个（面积所限）。现代器件资源充裕 + DFX 天然支持多个 RP：可做 2–4 个独立 RP（每槽一组 bitstream），回到手册设想的多槽架构。
4. "接口瘦身"：把 ~568 根复用时序线重构为带 valid/ready 的窄接口（例如：ID 请求/响应、RF 请求/响应、MEM 请求/响应三组握手，每组几十 bit），跨 RP 边界在 static 侧打一拍；寄存器化后 DFX partition pin 少、时序好、验证简单。代价是延迟增加 1–2 周期、需要重写所有示例扩展（约 6 个 + eBug）。
5. 安全性：保留 CP0 r16 的 `PRIV/TR/PER` 语义到 CSR/MMIO；在 DFX 上补充 decoupler + 重置策略 + bitstream 认证/加密；现代器件有 secure boot。

---

## 7. 推荐路线图（分阶段、可验收）

> 假设人力：1–2 名有 FPGA+RTL 经验的研究者；周期为粗估。每阶段都是可独立交付/可回退的。

### Phase 0 — 资产固化与基线（2–3 天）
- `git init` + 首次基线提交（保留原 LICENSE/版权）；在 `docs/` 写 README（本报告可作起点）；记录缺失黑盒/AXIL 原语清单（见 §2.2）。
- 跑一遍统计脚本（模块/黑盒/原语/时钟），把结果写进 `docs/inventory.md`。
- **验收**：仓库可 clone、可读、manifest 完整；决策记录（选路线 A→B、目标板）。

### Phase 1 — 仿真复活（2–3 周，最关键、性价比最高）
1. 写行为模型（SystemVerilog 或 Verilog）：`blockram_br`（128×32 双读/写，`$readmemh`/coe 初始化）、`regfileblock`（32×32，端口 A 只读 + 端口 B 读写，`sinit` 清零）、`wrregfifo_fg`（84→42，同步 FIFO，empty/full；先用深度 8–16 的环形缓冲实现）。
2. 仿真环境：用 `top_dcm_ice.v`、`iobuf*_ice.v`；把 71 个 bus macro 换 `bus_macros_nonpr.v`（或直接 `assign` 直连）→ 得到 **non-PR 静态可仿真顶层**。
3. TB：Verilator（推荐）+ C++/cocotb 外设模型：SRAM（足够装下 test bin）、UART（捕获 TX 打印）、DIP 开关（设启动模式）；从 `tb/*.bin` 载入 SRAM/BRAM 后跑。
4. 跑 `t1..t4`、`tprintf`、`ctimer` 等最小测试；然后跑 `mmldiv64_test2`（用预编译 full bit 对应的静态 ext 源码 `Extensions/mmldiv64` 编译进去）验证扩展链路；测 PCLK 节拍与预期 5 MHz 是否一致（验证我们对 clockmaster 的解读）。
- **验收**：Verilator lint 通过（允许 warning 清单）；至少 5 个 `tb/` 测试在 RTL 仿真里打印 PASS；`mmldiv64_test2` 静态扩展测试通过。
- **风险**：`initial` 块在 Verilator 需 `--timing`/特定开关；4-state X 传播（`casex` 的 x 语义）需小改。

### Phase 2 — RTL 现代化（3–6 周）
- SystemVerilog 化（分模块增量，保持每步可回归）：`always_ff/always_comb`、`unique case` 替 `casex`、去 `defparam`、显式复位。
- **PCLK→CE 重构**：`clockmaster` 输出 `pclk_rise_en / pclk_fall_en / pclk_en`；全库 `pclkcnt` 边沿检测改为脉冲；明确"半周期"语义（上升 CE vs 下降 CE 仍可在同一时钟上做两拍，但不再有物理 PCLK 时钟）。
- 组合逻辑/时序审计：Vivado 综合报告 0 latch；建立 `report_timing_summary` 的时钟约束（单时钟）；CDC 清单归零（或加同步器后标注 waived）。
- 形式/断言：`pipeline_arbiter`、`extension_controller`、`memory_arbiter` 的 SVA（互斥、无饥饿、优先级、状态机合法转换）。
- **验收**：lint 0 error；综合 0 latch；Phase 1 的回归测试全部仍 PASS；关键模块形式属性通过。

### Phase 3 — 现代 FPGA + DFX 移植（6–10 周）
1. 选板（依可及性）：**Kintex-7 KC705** / **Zynq-7000 ZedBoard/Zybo**（生态好、支持 DFX、资料多）或 **UltraScale+ ZCU104/102**（更现代、DFX 更强，nested DFX/abstract shell；亦可跑 Linux + FPGA Manager）。避免 Spartan-7 / Artix-7 A12T/A25T。
2. **先 static**：去掉 bus macro（拉平 `extension0`），用 AXI4-Lite 桥接原 `memory_controller`（或直接 AXI BRAM/UART/Timer/GPIO/INTC），`top_dcm` 换 `clk_wiz`；在板上跑通 bootloader + 测试 + mmldiv64。
3. **再 DFX**：`extension0` 设为 RP（`HD.RECONFIGURABLE`，Pblock）；先 `noext/blank` + `mmldiv64` 两个 RM；加 **DFX Decoupler**（或手写 decouple + 复位门控 + `RESET_AFTER_RECONFIG`）；ICAP 控制器（7-series `ICAPE2` 或 AXI HWICAP/PR Controller IP）从 BRAM/DDR 读 partial `.bit`；写一个裸机/驱动"加载槽"函数替换原来 System ACE 那一套。
4. 测：`pr_verify`；在板加载 mmldiv64 → 跑 `mmldiv64_test2` → 卸载 → 加载 `load_return`/blank → 再测；测量 Fmax、LUT/FF/BRAM 利用率、重配置耗时（与 2007 的 5 MHz / 12% 区做对照）。
- **验收**：base bit + ≥2 个 RM 可通过 ICAP 现场切换且静态区不断电不重启；功能测试通过；资源/时序报告存档；文档 `docs/DFX_port.md`。

### Phase 4 — RISC-V 重宿主（"eMIPS-RV"，6–12 周，可与 Phase 3 并行/延后）
1. 选核：**Ibex**（SV，低复杂度，已有 CFU 支持、文档丰富）或 **CV32E40X**（CV-X-IF，商用级，带 XIF 协处理器接口）。先用无 PR 版本：RV32IM(C) + custom-0/1 扩展槽（CFU）。
2. 语义映射表：CP0 r16 → 自定义 CSR（如 `0x800 ext_ctrl0`）或 MMIO 控制块；RI/EN/ACK/GR → CFU/XIF 的 req/valid/ready；RF 4R2W → CFU 操作数/结果口（CFU-LI 只提供 rd 结果，写两个寄存器需拆两条或扩展自定义口）；MEM → CFU memory 接口 或 AXI master DMA；PCNEXT/REMA/REWB → 不支持时改软件序列（例如 load_return → CFU 返回返回地址 + 核内 `ret`），或保留一个自定义"分支"通道。
3. 工具：RISC-V GCC/LLVM + 内联汇编宏（CFU Playground `cfu_op` 风格）；Python 版 BBTools（ELF+capstone：基本块发现/热块选择/打补丁）；profile 用 QEMU plugin 或 Spike；验证用 `riscv-tests`/`riscv-arch-test` + 自写 CFU 指令测试。
4. DFX：CFU/RP 做成可重配置分区，Linux/裸机驱动按需加载 CFU bitstream（Zynq: `FPGA Manager` + DT overlay；裸机: ICAP）。
5. 重做 1–2 个 eMIPS 示例（mmldiv64、load_return）在 RV32 上的等价物，给出 speedup 与资源对比。
- **验收**：在 RV32 核上跑通至少一个 CFU 加速基准；两个 RM 动态切换成功；文档 `docs/eMIPS-RV.md`。
- **风险**：CFU/XIF 无分支、无重入、无监视口 → 需要"接口不足"的取舍说明（这本身可成为论文点：给出"动态可扩展 RISC-V 的接口缺口与扩展方案"）。

### Phase 5 — 文档、发布与复现（持续）
- 复现包：脚本一条命令跑通"综合仿真回归 + Vivado 批处理 DFX 构建 + 比特流打包"；教程：从 0 写一个 hello-world Extension（照 `extension0_black_box.v` 模板，30 行就能做 NOP 之外的东西）。
- 许可检查：所有衍生发布带原始 LICENSE/版权声明；对外说明 non-commercial 限制。

---

## 8. 关键风险登记（Top Risks）

| 风险 | 触发点 | 缓解 |
|---|---|---|
| 3 个黑盒语义与推测不符（如 FIFO FWFT vs 标准、写后读行为） | Phase 1 测试失败 | 从 `registerfile4.v` 状态机的 `wrstate` 反推时序，先做功能等价再用形式等价检验（如 `yosys equiv` 或仿真对比） |
| PCLK 语义重构引入隐蔽 bug | Phase 2 回归 | 保留"golden PCLK 仿真模型"与旧 RTL 并行跑同一批测试做锁步比对；对每条跨级握手加 SVA |
| DFX 跨区时序/partition pin 问题 | Phase 3 | 先 static 再 DFX；接口打拍/寄存器化；UG909 DRC（`report_drc` DFX 检查）；`RESET_AFTER_RECONFIG`、decoupler |
| 扩展接口过宽导致 DFX 不可布通 | Phase 3 | 减端口/复用/加 FIFO；必要时先用 AXI 总线把"扩展"外化（路线 C 的子集） |
| 许可问题 | 对外发布/商业合作 | 研究用途注明 Shared Source 1.0；商业化另做 clean-room（架构思想可复用，代码不可） |
| 工具链断档（BBTools/M2V 只有 exe） | Phase 4 | 一开始就把"二进制工具"当黑盒行为规格重写，不要试图在 macOS/Linux 跑 PE |
| 旧器件资料缺失（Virtex-4/ML401 文档） | 需要核对 | 手册 §5 已足够；保留真实开发板仅作参考 |
| 期望管理：原设计 ~5 MHz | 评审 | 把"性能"拆成两阶段：忠实移植（功能/研究）→ 微架构改造（去掉 PCLK 等待、加哈佛存储） |

---

## 9. 30 天 MVP 建议（如果现在动手）

1. **D1–D3**：`git init` 基线；写 `docs/inventory.md`（可复制 §2.2/§4.2 的清单）；装 Verilator（`brew install verilator` 或源码），确认 `tb/*.bin` 的加载地址与 UART 输出方式（`print.s`/`tprintf.c`）。
2. **D4–D10**：补齐 3 个黑盒的行为模型 + `top_dcm_ice`/`bus_macros_nonpr` 的 non-PR 顶层；先让 `testMIPS_ICE.v` 时代的最小 TB 跑起来（`clk/reset` 波形对齐 `clockmaster` 的 PCLK 节拍）。
3. **D11–D20**：写 Verilator+cocotb/C++ 的 SRAM+UART 测试平台；跑通 `t1.s`/`t2.s`/`tprintf.c` 中任意 2–3 个最小程序；确认 UART TX 打印与预期一致。
4. **D21–D30**：以静态（non-PR）方式编译 `extension0_mmlite_div64`，跑 `mmldiv64_test2`；写一页 `docs/phase1_report.md`（含 PCLK 实测节拍、面积/时序、失败点与下一步 DFX 计划）。

---

## 10. 参考资料

1. Microsoft Research eMIPS 项目页：https://www.microsoft.com/en-us/research/project/emips/
2. Microsoft eMIPS Release v1.1 手册（`Microsoft eMIPS.pdf`，251 页，2007-12-21；现存放于仓外 `~/emips-ms-archive/`）
3. Pittman, Lynch, Forin. *eMIPS, A Dynamically Extensible Processor.* MSR-TR-2006-143. https://www.microsoft.com/en-us/research/uploads/prod/2016/02/emips-emipsreport1.pdf
4. Pittman. *Extensible Microprocessor without Interlocked Pipeline Stages (eMIPS), The Reconfigurable Microprocessor.* Texas A&M thesis, 2007. https://oaktrust.library.tamu.edu/bitstream/handle/1969.1/5976/etd-tamu-2007A-CECN-Pittman.pdf
5. Sukhwani, Forin, Pittman. *Extensible On-Chip Peripherals.* MSR-TR-2007-120.
6. Meier, Forin. *MIPS-to-Verilog, Hardware Compilation for the eMIPS Processor.* MSR-TR-2007-128.
7. Sekar, Forin. *Automatic Generation of Interrupt-Aware Hardware Accelerators with the M2V Compiler.* MSR-TR-2008-110.
8. Busonera, Forin. *eBug: Debugging Extensions for the eMIPS Dynamically Extensible Processor.* MSR-TR-2007-155.
9. *Relocation and Automatic Floor-planning of FPGA Partial Configuration Bit-Streams.* MSR-TR-2008-111；*A Security Model for Reconfigurable Microcomputers.* MSR-TR-2008-121；*Multicore eMIPS.* MSR-TR-2009-113；*Reconfigurable Custom Floating-Point Instructions.* MSR-TR-2009-157；*Energy Reduction with Run-Time Partial Reconfiguration.* MSR-TR-2009-2017（均见 MSR 项目页 publications）
10. AMD. *Vivado Design Suite User Guide: Dynamic Function eXchange (UG909)*，中文 2026.1 版：https://docs.amd.com/r/zh-CN/ug909-vivado-partial-reconfiguration/
11. AMD. *Technology Advancements for Dynamic Function eXchange in Vivado ML Edition*（WP534，abstract shell / nested DFX）。
12. OpenHW Group. *Core-V eXtension interface (CV-X-IF) Specification*：https://docs.openhwfoundation.org/_/downloads/openhw-group-core-v-xif/en/latest/pdf/
13. *Composable Custom Function Unit (CFU) Specification*：https://cfu.readthedocs.io/en/latest/
14. *CFU Playground: Full-Stack Open-Source Framework for TinyML Acceleration on FPGAs.* arXiv:2201.01863. https://arxiv.org/pdf/2201.01863v3
15. Asanović et al. *The Rocket Chip Generator.* EECS-2016-17（RoCC 接口）. https://people.eecs.berkeley.edu/~krste/papers/EECS-2016-17.pdf
16. lowRISC. *Ibex Reference Guide.* https://ibex-core.readthedocs.io/en/latest/
17. The RISC-V Instruction Set Manual（custom-0..3 主操作码 0x0B/0x2B/0x5B/0x7B）：https://riscv.org/technical/specifications/

---

### 附：本报告用到的几个关键 RTL 位置速查

| 主题 | 文件:行（约） |
|---|---|
| 顶层端口 / TISA / bus macro | `eMIPS_Sources/Top/MIPSPL_FPGA3.v:37`, `:314`, `:464` |
| 时钟树（DCM/PMCD/BUFGMUX） | `eMIPS_Sources/Top/top_dcm.v` |
| PCLK 生成 | `eMIPS_Sources/TISA/clockmaster.v:95–135` |
| PCLK 边沿使用示例 | `TISA/instruction_fetch.v:186–246`, `toex.v:392`, `toid.v:283` |
| 仲裁与优先级 | `TISA/pipeline_arbiter.v:31–260`（`TISA_PR 2'b10`） |
| CP0 r16 字段 | `TISA/coprocessor0_sim.v:382–390`, `TISA/TISA.v:633–635` |
| 扩展控制/外设热插拔 | `TISA/extension_controller.v`, `TISA/lock.v`, `TISA/toext.v:149–299` |
| 寄存器堆时间复用 + FIFO | `TISA/registerfile4.v:160–230, 292–360` |
| 地址映射 | `TISA/memory_controller.v:61–77` |
| 扩展模板 / mmldiv64 / load_return | `Extensions/black_box/extension0_black_box.v`; `Extensions/mmldiv64/{extension0_mmlite_div64.v,mmlite_div64.v}`（opcode 0x1E）；`Extensions/load_return/ext_op7c_instr_v2.v`（opcode 0x1F） |
| 仿真顶层 / 反汇编器 | `eMIPS_Sources/Simulation/testMIPS_ICE.v`, `decoder.v` |
| 构建脚本 | `eMIPS_Sources/Scripts/eMIPS_PR_*.bat`；`tb/compile4.cmd`, `tb/mkall.bat`, `tb/Software/emips.x` |