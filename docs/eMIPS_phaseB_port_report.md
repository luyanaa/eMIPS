# Phase B 报告：eMIPS 静态 ECP5 / ULX3S-85F 板级移植

> 日期：2026-12-19；范围：`docs/eMIPS_open_flow_runbook.md` 的 Phase B（静态、可上板的 nextpnr-ECP5 版本）。
> 原则：`eMIPS_Sources/` 保持只读原始快照不变；所有移植/修正 RTL 放在 `rtl/ecp5/`，脚本和仿真平台放在 `sim/`，保留 Microsoft Shared Source 1.0 许可头。
>
> **2026-12-21 更新**：顶层新增复位同步器与 `uart_rx`/`sw[3:0]` 2-FF 同步器、LPF `uart_rx` 上拉（见 `rtl/ecp5/top/MIPSPL_ECP5.v:270-313`）；`rtl/ecp5/tisa/timer_controller.v` 改为单时钟 50 MHz + 5 周期 `tmr_tick` CE 并将时序块全部改为非阻塞赋值（原 10 MHz `TMRCLK` 域消除，`TMRCLK` 端口保留但未用）。重新构建后为 **11,975 LUT4 / 9,126 FF / 33 DP16KD / 1 EHXPLLL**，`SYSCLK` Fmax **78.51 MHz @ 50 MHz**（时序报告已无 TMRCLK 时钟域），Verilator `tdiv`/`techo` 回归通过。新板约束、ASIC 正确实现研究与 FABulous 四 PDK 初步实验见 `docs/eMIPS_new_board_asic_implementation_research.md` 与 `rtl/asic/fabulous/README.md`。

## 1. 结论与产物

Phase B 已经实现并验证了一条**不再依赖原 `MIPSPL_FPGA3`/Virtex-4 原语/外部 SRAM 的 ECP5 顶层**：

| 产物 | 路径 | 说明 |
|---|---|---|
| 板级顶层 | `rtl/ecp5/top/MIPSPL_ECP5.v` | ULX3S-85F 顶层：clk25/reset/UART/DIP/LED；由原 `MIPSPL_FPGA3` 结构生成并展开 |
| ECP5 时钟 | `rtl/ecp5/top/top_dcm_ecp5.v` + `pll_50_10.v` | `EHXPLLL`：25 MHz → 50 MHz core/memory/SRAM/USART + 10 MHz timer（timer 改单时钟 CE 后 10 MHz 输出保留但无消费者） |
| Boot BRAM | `rtl/ecp5/mem/blockram_br.v` | `bram_wrap` AW=7（128×32）+ `sim/models/bram2.hex` → 1×`DP16KD` |
| SRAM 窗口 | `rtl/ecp5/mem/sram_bridge.v` | 替换 ZBT `sram_bridge`：64 KB（16K×32，AW=14）BRAM，保留 `0xFFFD0000` SRAM 控制器寄存器语义 → 32×`DP16KD` |
| 引脚约束 | `rtl/ecp5/top/ulx3s_85f.lpf` | ULX3S-85F CABGA381 speed6：25 MHz 时钟、FIRE 复位、FTDI UART、4 DIP、8 LED、`PULLMODE`/`DRIVE`/`FREQUENCY` |
| 无三态 TISA 副本 | `rtl/ecp5/tisa/*.v` | 控制器内部 `DATA_OUT/REG_M_0`、`tomem`、`tocp0`、`toif/toma/torg/towb` 的内部三态 → 显式 mux/OR；保留 8 个控制器副本（flash/sysace 已从构建删除） |
| 扩展选择 | `rtl/ecp5/ext/extension0_noext.v` | 修掉未驱动的 `fspecial`；`mmldiv64` 仍用原 `extension0_mmlite_div64.v` + `mmlite_div64.v` 静态编入 |
| 构建脚本 | `sim/run_ecp5.sh` | Yosys `synth_ecp5` → nextpnr-ecp5（带板级 LPF）→ ecppack；`EXT=noext|mmldiv64` |
| 仿真脚本 | `sim/run_ecp5_sim.sh`、`sim/tb/tb_ecp5_prog.v` | Verilator 对 Phase B RTL 做 bootloader→UART→BRAM 程序回归；`EXT=mmldiv64` 跑静态扩展 |
| 主机加载脚本 | `sim/host_uart_boot.py` | 真实板卡通过 FTDI USB-UART 发送 bootloader 协议的 Python 脚本（默认 18600 baud） |

结论：Phase B 的 RTL 改动在 Verilator 中通过 bootloader + `tprintf`（noext）与 `mmldiv64_test2`（静态扩展，`Errors=00000000`）；Yosys `synth_ecp5` 报告 **0 problems**（只剩旧 RTL 的 `casex` 等风格类 lint 警告），把 2 个 memory 窗口准确推断为 **33 个 `DP16KD`**。nextpnr-ecp5 在 ULX3S LPF 下完成布局布线/时序签核；细节见 §5。

## 2. 目标板与引脚

目标：**ULX3S-85F**（`LFE5U-85F`，`CABGA381` / `BG381`，speed grade 6），板载 25 MHz 时钟 `clk25`。

| 顶层信号 | ULX3S 引脚 | 说明 |
|---|---|---|
| `clk25` | G2 | 25 MHz 晶振；LPF `FREQUENCY PORT "clk25" 25 MHz` |
| `btn_reset` | R1 | FIRE 按键（按下为高；LPF 内部 `PULLMODE=DOWN`）；顶层取反为 eMIPS 的 active-low `RESET` |
| `uart_rx` | M1 | FTDI USB-UART RX（FPGA 输入） |
| `uart_tx` | L4 | FTDI USB-UART TX（FPGA 输出） |
| `sw[3:0]` | E8 D8 D7 E7 | 4 个板载拨码开关（低 4 位映射到 GPIO[3:0]；全 0 → UART 启动） |
| `led[7:0]` | B2 C2 C1 D2 D1 E2 E1 H3 | GPIO[15:8] 经原 GPIO 方向/使能极性驱动用户 LED |

L3（FTDI 辅助/SLEEP 线）未作为逻辑端口使用；原板 `program`（M4）等配置脚不占用。UART 只保留 `TORX/TX` 两脚；原外部 SRAM/Flash/SystemACE/Parity/Peripheral 数据总线引脚全部删除。

## 3. RTL 结构与清理

### 3.1 顶层与 bus macro 拉平

`MIPSPL_ECP5.v` 保留原 `MIPSPL_FPGA3` 的信号/实例命名以便逐行对照，但做了以下结构性替换：

1. **删除 `top_dcm` Virtex-4 原语**，实例指向新的 `rtl/ecp5/top/top_dcm_ecp5.v`（同端口名，内部 `pll` → `EHXPLLL`）。
2. **拉平全部 71 个 `busmacro_xc4v_*` 实例**：
   - 45 个 `busmacro_xc4v_r2l_async_narrow`（纯 pass-through，354 bit）→ 直接 `assign out = in;`；
   - 26 个 `busmacro_xc4v_l2r_async_enable_narrow`（205 bit，带 enable 门控）→ `assign out = enable ? in : 1'b0;`，逐 bit 保留原 `enable0..7`（包含 `LDEXT_EXT0e` 与 `EXTCLK_EN_EXT0e` 混合位）。
   - 顶层文件中已无任何 `busmacro_xc4v_*` 模块实例；`extension0` 直接通过 `*_EXT0e/i` 线连接 TISA，与静态 PR 仿真版功能等价。
3. **删除 4 组顶层 `iobuf32/iobuf4/iobuf16/iobuf32`**，改用板级直接映射：
   - `GPIO_OUT`（pin→core）= `{28'b0, sw}`；`led = (~GPIO_TR[15:8]) & GPIO_IN[15:8]`（保留原 iobuf 的 `~T` 输出极性与 `GPIO_IN = gpio_data` 语义）；
   - `MDATA_OUT/MDATAP_OUT/PDATA_OUT = 0`（外部 memory bus 已由片上 BRAM 取代）；
   - `CLK_EXT` 端口留空（Timer 外部时钟输出已不再使用，`timer_controller` 副本置 0）。
4. **旧 MIPSPL_FPGA3 板级输出变内部 wire**（`BYTE/BYTESEL/CE_FLASH/MADDR_OUT/.../MODE/NADVLD/NBW/NCE_*/NOE_*/NRP/NWE_*/PADDR_OUT/SCLK/ZZ/TX2`），只保留真正到板的 `clk25/btn_reset/uart_rx/uart_tx/sw/led`（共 16 个 IO bit；见 PnR 报告 `TRELLIS_IO=16`）。

### 3.2 时钟/PLL

`tl;dr`: 用 `ecppll` 生成一个 `EHXPLLL`（`CLKI_DIV=1`, `CLKOP_DIV=12`, `CLKOS_DIV=60`, `FEEDBK_PATH=CLKOP`, `CLKFB_DIV=2`）：

| 输出 | 频率 | 用途 |
|---|---|---|
| `CLKOP` (`clk50`) | 50 MHz | `SYSCLK`/`MEMCLK`/`MEMCLK2`/`SRAMCLK`/`SRAMCLK_INT`/`BRAMCLK`/`USARTCLK` |
| `CLKOS` (`tmr`) | 10 MHz | 原 `TMRCLK`（timer_controller）；timer 改为单时钟 CE 后无消费者 |
| `locked` | — | `LOCKED_OUT` → `DCMLOCK` → `clockmaster` 复位去抖释放 |

- 初始 100 MHz 版本的 nextpnr-ecp5 时序显示只有 USART 内部 100 MHz 路径差一点（**97.04 MHz vs 100 MHz**，critical path 在 `baudclk_generator.freqcounter`/`clk_outr` → receiver 的组合链）；把整个 TISA 子系统统一降到 runbook 目标范围内的 **50 MHz** 后无需改 USART 代码，所有时钟域有充裕余量，同时软件可继续使用原 bootloader 配置（波特率随 USARTCLK 线性减半，见 §6）。
- 原 `clockmaster` `PCLK` 本来就是 `SYSCLK` 采样的逻辑节拍（`pclkcnt` 边沿检测），没有被任何寄存器当作时钟；所以 Phase B 不需要先做大规模 PCLK→CE 改写，留作后续 Phase 2/ASIC 现代化项。

### 3.3 内部三态 → 显式 mux/OR（新 RTL 副本）

原设计大量使用 `assign X = cond ? val : 32'bz;` 的内部三态总线（外设读总线、CP0 仲裁、扩展/流水线合并、tomem 的 ext0/ext1 合并）。Yosys 的 `tribuf -logic` 对“多驱动+常量0”处理会导致读总线被常量化（最初原型中 `DP16KD` 因此被优化掉、CPU 读路径失效）。本次在 `rtl/ecp5/tisa/` 建立只读源副本并全部改为显式逻辑：

| 文件 | 处理 |
|---|---|
| `memory_controller.v` + 10 个控制器副本 (`blockram_controller`, `extension_controller`, `flash_controller`[后被瘦身删除], `gpio_controller`, `interrupt_controller`, `power_management_controller`, `sram_controller`, `sysace_controller`[删除], `timer_controller`, `usart_controller`) | 每个控制器 `REG_M_0` 三态赋值改为优先级 `always @*` mux（默认 0）；`DATA_OUT` 三态改为 `(OE&en_reg)?data:(OE&men_reg)?cfg_read:0`；`memory_controller` 把所有非三态 `DATA_OUT_*` 与 extension periph 数据 `MDATA_BUS_IN` 显式 OR 成 `DATA_OUT_0`（同一时刻只选通一路）。 |
| `tomem.v` | `ext_to_mem` 输出由 tri-state 改为条件门控 0；`tomem` 顶层给 `ext_mem0/ext_mem1` 各建独立输出 wire，再逐位 OR 成原共享 `EXT*_OUT` / `MDATA_OUT_PER_EXT`。 |
| `tocp0.v` | 扩展/EX 共享 CP0 端口改为显式优先级 mux：`GR_EXT0_PA/GR_EXT1_PA` 选 ext0/ext1/EX；保留 `CP0REGWRITE_EX`/`RFE_EX` 的优先规则。 |
| `toif.v`, `toma.v`, `torg.v`, `towb.v` | 所有内部 tri-state 驱动改为“非激活时输出 0”，顶层按实例拆出 `PA_/EX_/EXT0_/EXT1_/ID_/WB_/MA_` 本地线并逐位 OR 合并；同时把原来在各 stage 之间靠三态合并的 CP0/流水线共享线变为明确的 OR。 |
| `timer_controller.v` | 外部 timer clock 三态输出 `CLK_EXT` 置 0（板级不使用），其余 `REG_M_0/DATA_OUT` 按上。 |
| `extension_controller.v` | 补上原设计缺失的 `assign STATUS = control;`，消除未驱动端口。 |

结果：`synth_ecp5` 不再报任何 `multiple conflicting drivers`、`Drivers conflicting ... constant`、`Yosys has only limited support for tri-state logic` 警告；`check` 输出 **0 problems**。

### 3.4 外设瘦身与片上存储

- **保留**：`sram_controller`（其 backend 被替换为 `rtl/ecp5/mem/sram_bridge.v` 64 KB BRAM 窗口，保留 `0xFFFD0000` SRAM 配置/数据语义）、`blockram_controller`（boot/PMT，backend `blockram_br`）、`usart_controller`、`timer_controller`、`gpio_controller`、`interrupt_controller`、`extension_controller`、`power_management_controller`。
- **砍掉板级控制器**：`flash_controller`/`flash_bridge`/`flash_interface` 与 `sysace_controller`/`sysace_bridge`/`sysace_interface`（相关文件不再加入 Phase B 综合文件列表）。`memory_controller` 中删除这两个实例，并把它们的 `DNE_*=1`、`DATA_OUT_*=0`、外部地址/控制/选中/数据默认 tie-off；bootloader 对 Flash/SystemACE 旧配置地址的写入会按无外设超时路径快速返回，不影响 UART 启动、GPIO 检查与 SRAM/USART/扩展流程。
- **片上 SRAM 窗口**：`sram_bridge` 用 `ADDR_IN[15:2]` 作为 16K×32 字地址（64 KB），高位地址在窗口内镜像；`SRAM_PRELOAD` 预处理器宏仅在 Verilator 仿真时把 `sim/build/prog_preload.hex` 装入 BRAM（综合时不定义）。大小足够承载 `tb/tprintf.bin`（2.2 KB）与 `tb/mmldiv64_test2.bin`（19.9 KB）及其栈/全局数据（程序 SP 位于 `0x80000840`/`0x80001e20`）。
- **Boot/PMT BRAM**：`blockram_br` 使用 `bram_wrap #(.ADDR_WIDTH(7), .DATA_WIDTH(32), .INIT_FILE("sim/models/bram2.hex"))`，1-cycle sync read，写行为与原 `sim/models/blockram_br.v` 一致；ECP5 推断为 1×`DP16KD`。
- **扩展槽静态化**：`EXT=noext` 使用 `rtl/ecp5/ext/extension0_noext.v`（修 `fspecial`）；`EXT=mmldiv64` 使用原始 `eMIPS_Sources/Extensions/mmldiv64/{extension0_mmlite_div64,mmlite_div64}.v`。`extension0` 与 TISA 之间 71 个 bus macro 已拉平，因此静态扩展零额外 glue。

## 4. 验证结果

### 4.1 Verilator（Phase B RTL）

测试平台 `sim/tb/tb_ecp5_prog.v` 直接实例化 `MIPSPL_ECP5`；仿真时用 `sim/models/pll_sim.v` 替代 `EHXPLLL`，所有时钟跟随 `clk25`，测试台以 100 MHz 驱动以复用 Phase A 的 26,880 ns UART BFM；`sram_bridge` 通过 `SRAM_PRELOAD` 从 `sim/build/prog_preload.hex` 预加载，bootloader 仍走完整 UART/PMT 初始化并只下载 word0。

| 测试 | 命令 | 结果 |
|---|---|---|
| Phase B lint | `verilator --lint-only ... --top-module MIPSPL_ECP5` (见 `run_ecp5_sim.sh` 文件集合) | **0 error**；仅旧 RTL `CASEX` 等风格告警 |
| `tprintf.bin` (noext) | `FAST_DELAY=1 bash sim/run_ecp5_sim.sh tprintf 300` | **PASS**：bootloader `l` → `'s'` → 程序输出 `audiquattro` / `a=00000001` / `b=00000000` / `Done.` / `TEST PASSED SUCCESSFULLY`（131 ms 仿真，约 36 s walltime） |
| `mmldiv64_test2.bin` (静态 mmldiv64) | `EXT=mmldiv64 FAST_DELAY=1 FAST_REPEATS=1 FAST_TESTS=1 bash sim/run_ecp5_sim.sh mmldiv64_test2 500` | **PASS**：noext / baseline / extension 三阶段完成，`Errors = 00000000`，`TEST PASSED SUCCESSFULLY`（224 ms 仿真，约 64 s walltime） |
| `techo.bin` 完整 UART 下载（无预加载） | `bash sim/run_ecp5_boot.sh techo 500` | **PASS**：bootloader `'l'` → 50 words 计数/镜像逐 byte echo → `'s'` → 写入 64 KB BRAM SRAM 窗口 → 程序输出 `'?'` / echo `'A'` / echo `'q'`；57 ms 仿真（约 15 s walltime） |

完整 UART 下载测试复用了 `tb_phase_a.v` 的 bootloader 协议/回声检查，但实例换成 `MIPSPL_ECP5`（`sim/tb/tb_ecp5_phase_a.v`），不定义 `SRAM_PRELOAD`，因此所有程序字都经 bootloader UART 协议写入 64 KB BRAM 窗口；该测试同时验证了删除 Flash/SystemACE 控制器后的 bootloader 超时路径不会阻滞启动。

> 说明：Phase B 修改后的 `sram_bridge` 64 KB 窗口和 `blockram_br` 在仿真中同时支撑：UART bootloader 读 BRAM bootrom、写 SRAM 配置寄存器、UART 写入 word0、程序读预加载指令/数据以及 C 测试对全局/栈的写入。`FAST_*` 是仿真回归的既有镜像补丁（缩短 Delay / 重复次数 / 向量数），不改变被测指令流；真实板卡使用未补丁镜像，DIP 全 0 走 UART boot，程序内部约 1 秒 Delay 只需等待。

### 4.2 Yosys 综合

命令：`bash sim/run_ecp5.sh` 第 1 步（默认 `EXT=noext`）：

- `synth_ecp5 -top MIPSPL_ECP5`：**0 problems**；无内部三态/多驱动/常量驱动冲突警告。
- 资源（trimmed 版）：**11,934 `LUT4`、9,111 `TRELLIS_FF`、`DP16KD` 33、`EHXPLLL` 1**；`DP16KD` 来自 boot ROM 1 + SRAM 窗口 32（64 KB 窗口在 ECP5 上正好占 32 个 18 kbit block）。
- 日志：`sim/build/yosys_ecp5_phaseb.log`；JSON：`sim/build/mips_ecp5_phaseb.json`。

## 5. nextpnr-ecp5 与打包

命令：`bash sim/run_ecp5.sh` 第 2/3 步：

```bash
nextpnr-ecp5 --85k --package CABGA381 --speed 6 \
  --json sim/build/mips_ecp5_phaseb.json \
  --lpf rtl/ecp5/top/ulx3s_85f.lpf \
  --freq 50 \
  --textcfg sim/build/mips_ecp5_phaseb.config \
  --report sim/build/mips_ecp5_phaseb_report.json
ecppack sim/build/mips_ecp5_phaseb.config sim/build/mips_ecp5_phaseb.bit
```

结果（`EXT=noext`，ULX3S-85F LPF 全约束；以下为 timer 单时钟修复前的历史记录，最新数值见顶部 2026-12-21 更新）：

- **0 warnings, 0 errors**，`Program finished normally`；全部时钟时序通过：
  - `$glbnet$ext0.CLK`（50 MHz core/memory/USART 域）：**achieved 74.42 MHz (PASS at 50 MHz)**；
  - `$glbnet$mips.mem.mc.TMRCLK`（10 MHz timer 域）：**achieved 139.14 MHz (PASS at 10 MHz)**；
  - `clk25` 25 MHz 输入约束通过（PLL 派生 50/10 MHz）。
- 资源利用率（`nextpnr-ecp5 --report`）：`Total LUT4s: 12,960 / 83,640 (15%)`，`Total DFFs: 9,111 / 83,640 (10%)`，`DP16KD: 33 / 208`，`TRELLIS_IO: 16 / 365 (4%)`，`EHXPLLL: 1 / 4`。
- 产物：`sim/build/mips_ecp5_phaseb.json`（25 MB）、`.config`（7.7 MB）、`.bit`（2.0 MB，可直接 `openFPGALoader -b ulx3s`）；日志 `sim/build/nextpnr_ecp5_phaseb_noext.log`、`sim/build/yosys_ecp5_phaseb_noext.log`。

`EXT=mmldiv64` 静态扩展版本（命令 `EXT=mmldiv64 bash sim/run_ecp5.sh`，输出带 `_mmldiv64` 后缀）：

- Yosys：`14,815 LUT4`、`10,574 TRELLIS_FF`、`DP16KD 33`、`EHXPLLL 1`、**0 problems**。
- nextpnr-ecp5（同一 `ulx3s_85f.lpf`，`--freq 50`）：**0 warnings, 0 errors，Program finished normally**；
  `$glbnet$ext0.mmldiv64.CLK`（50 MHz 域）final **achieved 64.50 MHz (PASS at 50 MHz)**，
  `TMRCLK`（10 MHz 域）achieved 153.23 MHz (PASS at 10 MHz)；
  `Total LUT4s: 16,013 / 83,640 (19%)`，`Total DFFs: 10,574 / 83,640 (12%)`，`DP16KD: 33 / 208`，`TRELLIS_IO: 16 / 365`。
- 产物：`sim/build/mips_ecp5_phaseb_mmldiv64.json`（32 MB）、`.config`（9.0 MB）、`.bit`（2.0 MB）；日志 `sim/build/{yosys,nextpnr}_ecp5_phaseb_mmldiv64.log`。

> 注：最初 PLL 采用 25→100 MHz（USARTCLK=100 MHz）版本时 nextpnr 只有 USART baud 发生器一条路径 **97.04 MHz vs 100 MHz** 不过；降到 50 MHz 后 noext 核心 74.42 MHz、静态扩展 64.50 MHz 都通过。`.bit` 是 Trellis `.config` 直接 `ecppack` 打包（未加压缩选项），2.0 MB 体积与 ULX3S 85F 容量一致。

## 6. 上板流程（ULX3S-85F）

1. 连接 USB 到 `US1`（FTDI USB-UART + JTAG）；确保 DIP 开关全部为 0（GPIO boot 位全 0 → 从 USART 下载）。
2. 生成/烧写 bitstream（SRAM 易失）：
   ```bash
   EXT=mmldiv64 bash sim/run_ecp5.sh
   openFPGALoader -b ulx3s sim/build/mips_ecp5_phaseb_mmldiv64.bit
   ```
   无扩展版本：`bash sim/run_ecp5.sh`（`EXT=noext`，产物 `sim/build/mips_ecp5_phaseb.bit`）。
3. 确认 USB-UART 设备（如 `/dev/ttyUSB0`；FTDI 厂商标识 0403:6015）。由于 Phase B 的 `USARTCLK=50 MHz`、bootloader 仍写 `CLKDIV_4` + `baud=0x29`，位周期为 **53,760 ns（约 18.6 kbaud）**；`sim/host_uart_boot.py` 默认用 18600 baud。运行：
   ```bash
   python3 sim/host_uart_boot.py /dev/ttyUSB0 tprintf        # 约 1 s Delay 后打印
   python3 sim/host_uart_boot.py /dev/ttyUSB0 mmldiv64_test2 # 需先烧 EXT=mmldiv64 bitstream
   ```
   脚本先等 bootloader 的 `'l'`，发送 big-endian 字计数 + 程序镜像并校验 bootloader echo，最后实时显示 UART TX，再按 `TEST PASSED SUCCESSFULLY` / `TEST FAILED` 判定。
4. 复位：按一下 ULX3S 的 FIRE 按键（R1）会拉高 `btn_reset`，使 core 的 `RESET=~btn_reset=0` 进入复位；松开释放（经 PLL lock + `clockmaster` 去抖约 1.3 ms）。LED[7:0] 显示 GPIO[15:8] 输出；DIP 开关映射到 GPIO[3:0]（低 4 位），可用于 boot 模式/测试标志。
5. 若换 100 MHz USART 版本或其他 PLL 配置，请相应调整脚本 `--baud`（100 MHz 时约 37200）。

> 上板注意：原板级 Flash/SystemACE 控制器已删，不会从 SPI Flash/SD 启动；当前 Phase B bitstream 固定从 BRAM bootloader 启动并走 UART。UART TX 仅接 L4，FTDI 辅助脚 L3 未使用。

## 7. 已知限制与后续（Phase 2/ASIC 衔接）

- 这一阶段完成了静态 ECP5 板级移植、三态清理、外设瘦身和 BRAM 映射；**PCLK→显式 CE** 尚未做：现有 `PCLK` 是 `SYSCLK` 采样的逻辑节拍（不是真实时钟），在 50 MHz 下工作正常，但为 ASIC/形式化/更干净 STA，后续仍应按主报告 §6.2 改成 `pclk_rise_en/pclk_fall_en` 单拍 CE，避免 5 级流水整个依赖 `pclkcnt` 边沿检测。
- 大量 `initial` 块仍用于寄存器上电初值（原 FPGA/仿真风格）；ECP5 配置会加载初值，ASIC/形式化前应改为显式复位。
- FM/Flash 与 SystemACE 已从 Phase B 构建中删除；若将来需要外部 SPI Flash/SD/SDRAM，应在新顶层按板级需求另行加回（当前板载 SDRAM/SPI Flash 引脚未约束）。
- `tb/` 测试镜像中的 `Delay(20*0x10000)` 在真实板卡上约 1 秒（未补丁二进制）；仿真回归通过 `FAST_DELAY/FAST_REPEATS/FAST_TESTS` 补丁缩短等待；补丁不改变被测功能。
- 原 `eMIPS_Sources/TISA/fifo_ICE.v` 的语义修复仍只存在于 `sim/models/fifo_ICE_fixed.v`（Phase A 已记录）；Phase B 仿真/静态扩展也使用该修正副本。
