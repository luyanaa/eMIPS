# eMIPS v1.1 开源工作流 bring-up 调研与实测

> 检查日期：2026-12-19；对象：当前工作区 `/home/yanlu/emips-emips_v1`（原始 eMIPS v1.1 快照 + 新加入的 `deps/FABulous` 子模块）。
> 配合阅读：`docs/eMIPS_project_review_and_modernization.md`（主报告）、`docs/eMIPS_open_flow_port_addendum.md`（nextpnr/OpenROAD/FABulous 路线）、`docs/eMIPS_toolchain_faithful_port_design.md`（BBTools/M2V/MMLite）。

## 0. 一页结论

**当前 RTL 已经可以用开源工具链跑起来，而且不需要先做完整的 ECP5/ASIC 重写。** 本次实际验证了三条链路：

| 链路 | 结果 | 用途 |
|---|---|---|
| Verilator RTL 仿真 | ✅ 0 error（修 `fifo_ICE.v` 字面量并修复 84→42 FIFO 语义后）；bootloader 从 BRAM 0xffff0000 执行到 USART 等待循环 | 最快跑通真实程序/回归，建议先做 |
| Yosys + nextpnr-ecp5 + ecppack（静态 FPGA） | ✅ `synth_ecp5` + `nextpnr-ecp5 --85k` + `ecppack` 全通，产出 `.bit`；12.7k LUT4 / 9.2k FF（15% / 10%） | 全开源静态 eMIPS；当前是“可行性证明”，还不是板级 ECP5 移植 |
| FABulous eFPGA（帧级动态重配置） | ✅ 默认工程 `run_fab` + `compile_design` 成功生成 bitstream；默认 fabric 约 672 LUT4 | eMIPS 扩展槽的长期研究路线；把 TISA 当硬核，extension 槽换成 eFPGA |

快速入口（本轮新增的最小可复现脚手架在 `sim/`）：

```bash
bash sim/run_verilator.sh    # lint + Verilator bootloader 冒烟测试
bash sim/run_ecp5.sh         # Yosys synth_ecp5 -> nextpnr-ecp5 -> ecppack
```

本轮没有修改 `eMIPS_Sources/` 原始只读文件；仿真兼容模型/补丁副本放在 `sim/`。

---

## 1. 当前 repo 与机器环境盘点

### 1.1 仓库状态

- 根 git 仓库 **尚无任何 commit**（`git status` 显示全部为 untracked/staged），`.gitmodules` 已把 `deps/FABulous` 作为 submodule 加入；建议先做一次基线 commit（保留 `LICENSE` 与版权声明）。
- `deps/FABulous` 实际检出在 `245e1cab`（`git describe` = `v2.3.1-53-g245e1cab`，即 v2.3.1 之后 53 个提交，CLI 报 `2.3.2.dev53`）；FABulous 官方 README 明确提醒 main 分支在活跃开发，生产/可复现实验建议固定到 tagged release（当前为 `v2.3.1`）。
- `eMIPS_Sources/` 为原始只读快照（`-r--r--r--`），没有自带可自检 CPU testbench；`eMIPS_Sources/Simulation/testMIPS_ICE.v` 只是时钟/复位壳。
- 原缺失的 3 个 CoreGen 黑盒中，仓库自带仿真替代：
  - `TISA/registerblock_ICE.v`：行为级 32×32 寄存器堆，模块名同为 `registerblock`；
  - `TISA/fifo_ICE.v`：行为级 84→42 写 FIFO，模块名同为 `fifo`；
  - **`blockram_br` 完全没有行为模型**（本次在 `sim/models/blockram_br.v` 补了一个 128×32、由 `Bootloader/bram2.coe` 转换来的 `bram2.hex` 初始化的模型）。
- 已有仿真壳：`Top/top_dcm_ice.v`（无 DCM/PMCD，所有时钟等同输入 CLK）、`Top/iobuf{4,16,32}_ice.v`、`Top/bus_macros_nonpr.v`（71 个 bus macro 的行为模型，静态/仿真用）。

### 1.2 机器上可用的开源工具

| 工具 | 位置/版本 | 备注 |
|---|---|---|
| OSS CAD Suite | `/opt/oss-cad-suite`（`source /opt/oss-cad-suite/environment`） | Yosys **0.70+221**、nextpnr-ecp5 / nextpnr-generic **0.11.1-80**、ecppack、Verilator **5.053**、iverilog 12、sby/eqy 等都在里面 |
| 系统 PATH 上的 verilator | Verilator 5.032 | 可用；脚本优先 source OSS CAD Suite |
| 系统 PATH 上的 yosys | Yosys 0.52 | 偏旧，且不能单独 parse `giano_controller.v`；用 OSS Suite 的 0.70 更稳 |
| nextpnr-ecp5 | 仅在 `/opt/oss-cad-suite/bin` | 默认 PATH 上 `MISSING`，脚本会 source 环境 |
| FABulous Python 环境 | 仓库 `deps/FABulous` + 临时 `uv` venv | `uv sync` 成功（需联网补 scipy 等）；`FABulous 2.3.2` |
| LibreLane / OpenROAD / KLayout | `/opt/librelane`（3.0.17 源码）；`/opt/IIC-OSIC-TOOLS`（容器化工具镜像） | 没有直接进入当前 PATH；GDS 物理流程本轮未验证，FABulous 日志也提示 `openroad/klayout not found` |
| 旧工具链 | 无 `wine`、无 MIPS binutils/gcc | 重编 `tb/*.c` 和跑原版 BBTools 需要后续补（见主报告/工具报告） |

---

## 2. 实际跑过的验证与结果

### 2.1 Verilator lint / bootloader 冒烟测试

输入文件集合（`sim/run_verilator.sh` 自动生成）：
- `eMIPS_Sources/TISA/*.v`（排除 `TISA_black_box.v`、原始 `fifo.v`、`registerblock.v`、`fifo_ICE.v`、`giano_controller.v`）；
- `sim/models/fifo_ICE_fixed.v`（Verilator 报错的两处越界字面量 `4'hff`→`4'hf`、`5'hff`→`5'h1f` 已修正；另修复了原模型 84→42 FIFO 的指针/读输出语义，否则扩展寄存器写回路径出错）；
- `sim/models/blockram_br.v`（行为级 BRAM，加载 `sim/models/bram2.hex`）；
- `Top/MIPSPL_FPGA3.v`、`Top/bus_macros_nonpr.v`、`Top/top_dcm_ice.v`、`Top/iobuf{4,16,32}_ice.v`、`Extensions/noext/extension0_noext.v`。

结果：

- `verilator --lint-only --timing ... --top-module MIPSPL_FPGA3`：**0 error**；只剩 warning（46× `CASEX`、4× `CASEOVERLAP`、5× `IMPLICIT`，均为老式 Verilog 风格提示）。
- `verilator --binary --timing ... --top-module tb_boot`：成功构建；运行 2 ms（200,100 个 100 MHz 时钟周期）耗时约 0.6 s，输出：

```text
sim done cyc=200100 RESET_G=1 PC=ffff010c INSTR=2529ffff PCLK=1 TX=1 TX2=0
PASS: bootloader entered the 0xffff0000 boot region
```

- `RESET_G=1` 说明 `clockmaster` 复位去抖/释放完成；`PC=0xffff010c` 落在 `bram2.coe`（bootloader 代码）的 `GetWord` 超时等待循环内，即 CPU 已从 BRAM 复位向量启动、执行完 PMT/外设初始化，并进入 USART 下载等待。**这说明 TISA 核心 + BRAM + 基本外设逻辑在开源仿真器里已经“活”了。**
- 注意：这是用 `noext` 空扩展和 BRAM-only 环境跑的最小冒烟，还没有外挂 SRAM/UART 数据模型来跑 `tb/*.bin` 完整程序；这是下一步（见 §3）。

### 2.2 Yosys `synth_ecp5` → nextpnr-ecp5 → ecppack

同一套非 PR RTL（`_ice` 时钟/IO 壳 + `bus_macros_nonpr` + `noext` + 行为级 BRAM）：

- `yosys -p "read_verilog -I ... <RTL>; synth_ecp5 -top MIPSPL_FPGA3 -json mips_ecp5.json"`（Yosys 0.70）：成功，约 47 s；
  - 11,498 `LUT4`、9,165 `TRELLIS_FF`、564 `CCU2C`（nextpnr 最终映射报告中的 `TRELLIS_COMB` 为 12,889），145 个 IO 端口位；
  - **警告 1,104 条唯一消息 / 1,368 条总数**，主要来自内部三态/多驱动（例如 `blockram_controller.v:153` 的三态 `DATA_OUT` 多驱动）、若干隐式 wire，以及 `ext0.fspecial` 在 noext 下无驱动；不是阻断错误，但做正式板级/ASIC 必须清理。
  - 目前 BRAM 未推断到 `DP16KD`（利用率 0 / 208），因为行为模型被映射成了逻辑/寄存器；正式 ECP5 顶层需要让 Yosys 推断 block RAM（或例化 `DP16KD`）。
- `nextpnr-ecp5 --85k --package CABGA381 --speed 6 --json mips_ecp5.json --textcfg mips_ecp5.config --lpf-allow-unconstrained --report ...`：成功完成，`Program finished normally`；
  - `Total LUT4s: 12,626 / 83,640 (15%)`；`Total DFFs: 9,165 / 83,640 (10%)`；`TRELLIS_IO: 145 / 365 (39%)`；`DP16KD: 0 / 208`；
  - 时序（未给 LPF，nextpnr 默认约束 12 MHz）：`CLK_IN_PER` 时钟域 ~128.9 MHz，`SRAMCLK` 时钟域 ~65.4 MHz（都 PASS at 12 MHz）。注意这里 `top_dcm_ice` 把所有时钟直连 CLK，且 `PCLK` 仍是逻辑产生的信号；**这不是实际 ECP5 板级时序签核**。
- `ecppack mips_ecp5.config mips_ecp5.bit`：成功生成约 1.9 MB `.bit`。

结论：**开源 FPGA 静态流在现有 RTL 上已经能走通“综合→布局布线→打包”**，而且资源远小于 ECP5-85F 容量（15% LUT4）。但离“真实板子运行”还差 §3 的 ECP5 顶层/PCLK→CE/三态清理/引脚与时钟约束。

### 2.3 FABulous 默认流程验证

用 `deps/FABulous` 建临时 venv（`UV_PROJECT_ENVIRONMENT=/tmp/opencode/fab-venv uv sync`，仅用于验证，未写进仓库），并 source `/opt/oss-cad-suite/environment`：

```text
FABulous CLI 2.3.2
FABulous create-project /tmp/opencode/fabdemo         # OK
FABulous -p fabdemo run "run_fab"                      # OK：生成 Fabric/Tile/.FABulous 模型
FABulous -p fabdemo run "compile_design user_design/sequential_16bit_en.v"
                                                       # OK：生成 sequential_16bit_en.bin（12,024 B）
```

- 默认 `fabric.csv`：14 行 × 10 列、`frame_based` 配置；含 84 个 `LUT4AB` tile（每 tile 8 LUT4 → 672 LUT4）、14 个 `RegFile`（32×4）、14 个 `RAM_IO`、7 对 `DSP`、28 个 IO。
- 生成的 `Fabric/eFPGA_top.v` 暴露并行配置端口：`SelfWriteData[31:0]`、`SelfWriteStrobe`、`ConfigWriteData/Strobe`、`FrameAddressRegister`、`LongFrameStrobe`、`RowSelect`（`eFPGA_Config.v` 中还有 UART/bitbang 配置）。**这正是将来把 eMIPS `extension_controller`/MMIO 接到 FABulous 帧级重配置的接口。**
- 本次用的 Yosys 是 0.70；FABulous 上游 README 警告“Yosys 0.66 或 6 月 29 日之前构建”，默认 demo 在 0.70 下能跑通，但正式项目应固定 FABulous release + 对应 Yosys 版本以规避兼容风险。
- GDS 流程（`gen_macro` / LibreLane）本轮没跑：FABulous 初始化提示当前 PATH 缺 `openroad`、`klayout`；文档要求用 Nix 环境（`FABulous nix-env`）或容器，且采用定制 LibreLane。

---

## 3. 当前缺口与优先修复顺序

| # | 缺口 | 位置/证据 | 影响 | 处理 |
|---|---|---|---|---|
| 1 | `fifo_ICE.v` 越界字面量 | `TISA/fifo_ICE.v:63,88`：`5'hff`、`4'hff`；Verilator 报 `Too many digits for 4 bit number` | Verilator 直接失败 | 上游改为 `5'h1f`/`4'hf`（`sim/models/fifo_ICE_fixed.v` 已示范）；或后续 SV 化时清理 |
| 2 | 缺 `blockram_br` 行为模型 | `memory_controller.v:631` 例化；原 CoreGen `.xco/.ngc` 缺失 | 无法仿真启动 | `sim/models/blockram_br.v` + `bram2.hex`（已补）；正式仓库可移入 RTL 兼容目录 |
| 3 | `giano_controller.v` 不能被 Yosys 解析 | `giano_controller.v:208` 引用 `$PassMemHandle` task；该模块在 `memory_controller.v` 中已注释、未实例化 | Yosys 构建设障 | 构建文件列表排除它（脚本已做）；或标记为不参与综合/移除 |
| 4 | 大量内部三态/多驱动 | Yosys 1,105 warnings；`blockram_controller.v:153` 等 `assign ... 32'bz`；映射出 85 个 `$_TBUF_` | 静态 FPGA 能过但告警噪声大，ASIC 不可接受 | Phase 2 改 mux；顶部 IO 用 `TRELLIS_IO`/IO cell；保留 `_ice` 仅用于仿真 |
| 5 | `top_dcm_ice` 非真实时钟 | `Top/top_dcm_ice.v` 把所有时钟 `assign` 成 `CLKIN_IN`；`clockmaster` 仍把 `PCLK` 当逻辑节拍 | 不能直接用于 ECP5 板级时序；原 ~5 MHz 架构未变 | Phase 2 做 `PCLK`→单拍使能 CE；ECP5 用 `EHXPLLL` 或板载 25/50 MHz 直驱；加 LPF 频率/引脚约束 |
| 6 | 缺外挂 SRAM/UART/GPIO 仿真模型 | `tb/*.bin`（链接地址 `0x80000000`）、`bram2.s` 的 UART 下载协议；当前只跑到 USART 等待 | 不能自动跑 `t1/t2/tprintf/mmldiv64_test2` | **已解决（2026-12-19/20）**：行为级 SRAM 包装 + UART 注入/捕获 + DIP 模型已实现，见 `docs/eMIPS_phaseA_report.md` / `docs/eMIPS_phaseB_port_report.md`；镜像由 mmchain 按需自动重建（原预编译 `.bin` 已从仓库移除并存档于仓外） |
| 7 | 旧测试的交叉工具链/头文件缺失 | `tb/*.c` 引用 `<mips/ml40x.h>`、`print.s` 引用 `mips_asm.h`；系统无 MIPS gcc/binutils | 不能重编新测试 | **已解决（2026-12-20）**：`tools/mmchain` 用 `mips-linux-gnu-gcc-14` + 净室重建头文件重编全部 47 个测试及 bram2 引导镜像，见 `tools/mmchain/README.md` 与 `docs/eMIPS_toolchain_port_report.md` |
| 8 | 许可/版本基线 | 根仓库无 commit；eMIPS 仍为 Microsoft Shared Source 1.0；FABulous 子模块在 main 上 | 追溯与复现风险 | 固定 FABulous tag（如 `v2.3.1`）+ 记录工具版本；保留 `LICENSE`，衍生发布同许可 |
| 9 | GDS / OpenROAD 尚未实测 | `/opt/librelane` 3.0.17、`/opt/IIC-OSIC-TOOLS` 存在但不一定与 FABulous 定制版本配套；当前缺 `openroad`/`klayout` PATH | ASIC/流片路线尚未验证 | 后续用 `FABulous nix-env` 或 `IIC-OSIC-TOOLS` 容器，选 sky130A/IHP SG13G2，先做默认项目 GDS 冒烟 |

---

## 4. 推荐的开源跑通路线（按投入产出排序）

### Phase A（1–2 天，先做）：把 RTL 仿真回归跑成自检

> **状态：已完成（2026-12-19）** — 已实现 ASIC `sram_macro_wrap` / FPGA `bram_wrap` 双后端、`sram_bridge_wrap` 适配层、UART 下载/预加载测试平台；`techo.bin` 在两种 SRAM 后端均通过，详见 `docs/eMIPS_phaseA_report.md` 与 `sim/`。

1. 采用 `sim/` 脚手架，把 `sim/models/blockram_br.v`、修好的 `fifo_ICE` 固定下来（建议直接对源文件做最小修正并记录）。
2. 在 `sim/` 增加测试平台，二选一：
   - **推荐**：写一个行为级 `sram_controller` 替换模型（直接连到 `memory_controller` 的内部接口），内部用 16 MB `reg [31:0]` 内存；省掉外部 ZBT 时序细节；
   - 或写外部 ZBT SRAM 引脚模型（`MADDR_OUT/MDATA/NBW/NCE_SRAM/NOE_MEM/NWE_MEM` 等）以更忠实复现 `sram_controller`/`sram_bridge`。
3. 加 UART 串行模型（按 `USART` 寄存器/波特率或直接监视 `emips.mips.memory_controller` 的 `TX`/`RX`），实现 `bram2.s` 的下载协议：host 发 `'l'` 触发、4 字节 big-endian word count、随后连续 32-bit word；bootloader 把 word 写入 SRAM 起始物理地址 0，再从虚拟 `0x80000000` 跳转执行。也可把 GPIO DIP 置成 `SW1_BOOT_FROM_SRAM`（或直接用自定义 BRAM trampoline 跳到 `0x80000000`）来跳过 UART 加载。
4. 验收：
   - `bash sim/run_verilator.sh` lint 0 error + bootloader PASS；
   - 加载并运行 `tb/t1.bin`、`tb/t2.bin`、`tb/tprintf.bin` 中至少 2–3 个，检查 SRAM 结果/UART 输出；再把 `extension0_mmlite_div64.v` 替换 `extension0_noext.v` 跑 `mmldiv64_test2`。
   - 回归日志入 `sim/` 或 CI 脚本。

### Phase B（1–2 周）：静态 nextpnr-ECP5 可上板版本

> **状态（2026-12-19）：已完成静态 ULX3S-85F / ECP5 移植的 RTL、板级 LPF、nextpnr PnR 与 bitstream 打包**；Verilator 通过 bootloader 完整 UART 下载（techo）及 `tprintf`、静态 `mmldiv64_test2`，`EXT=noext` / `EXT=mmldiv64` 均在 50 MHz 约束下通过 nextpnr 时序（0 warnings/0 errors）。详见 `docs/eMIPS_phaseB_port_report.md`；上板文件 `sim/build/mips_ecp5_phaseb.bit` 与 `mips_ecp5_phaseb_mmldiv64.bit`。

在 `sim/run_ecp5.sh` 已证明综合/P&R/打包能过的基础上：

1. 新建 ECP5 顶层（如 `rtl/MIPSPL_ECP5.v`）：
   - 拉平 `extension0` 边界：删除 71 个 `busmacro_xc4v_*`，直接用 `assign` 或保留层次连线；
   - 用 `EHXPLLL`（或先直接 25 MHz）替换 `top_dcm`/`DCM_ADV`/`PMCD`/`BUFGMUX`；删除 `SLOW_FASTN`；
   - 内部三态 → mux，顶层只保留板级 IO（UART TX/RX、LED、按键、可选 SPI Flash/SD）；板级三态用 `TRELLIS_IO`；
   - `PCLK` 保留兼容期可先在 LPF 里限定低频率；正式版按主报告 §6.2 改为 `pclk_rise_en`/`pclk_fall_en` CE。
2. 外设瘦身：先只保留 `blockram_controller`（boot BRAM，改造成 `DP16KD` 推断或 ROM case）、`usart_controller`、`timer_controller`、`gpio_controller`、`interrupt_controller`、`extension_controller`；砍掉 sysace/flash/sram/lcd 等的板级控制器，用片上 BRAM 窗口替代 `0xFFFD0000` SRAM 测试（或保留 85F 外部 SDRAM 以后再做）。
3. 约束与验收：写 ULX3S/ECP5 LPF（引脚 + `FREQUENCY`）；目标先 25–50 MHz；`yosys synth_ecp5 -> nextpnr-ecp5 --85k --package CABGA381 --speed 6 --lpf ... -> ecppack`；检查 `nextpnr-ecp5 --report` 的 LUT/FF/DP16KD/时序；上板跑 bootloader + `tprintf` + 静态 `mmldiv64_test2`。
4. 这阶段可继续使用 `sim/` 的 Verilator 回归做每次改动验证。

### Phase C（研究路线）：FABulous eFPGA 扩展槽

目标不是把整颗 TISA 塞进 fabric（~19k LUT4 等效，成本高、调试慢），而是：

1. **TISA 固定硬核** + 一个 `extension0` eFPGA 壳（静态/ASIC 均可）。
2. 先做一个**最小 fabric 集成验证**：用 FABulous 默认工程（或裁剪到几列 LUT4AB）接到 `extension0` 的一个简单“硬件直通/异或”adapter，由 TISA 通过 `eFPGA_Config` 的并行端口（`SelfWriteData`/`SelfWriteStrobe`/`FrameAddressRegister`/`LongFrameStrobe`/`RowSelect`）写入帧，验证能改写 LUT4 真值表/输出。
3. 再做 `mmldiv64` 子集：
   - 接口子集：`RDREG1..4/RDREG*DATA`、`REGWRITE1/2 + WRDATA1/2`、`REGRDY`、`PCNEXT`、`REWB`（`mmldiv64` 还需要 `INSTR/PC/RI/EN/ACK/GR` 握手、`PI`）；`load_return` 再加 `MADDR/MDATA/MOE/MWE` 与 `REMA`。
   - FABulous 默认 tile 有 `LUT4AB`（8 LUT4 + FF）、`RegFile_32x4`、`DSP`、`RAM_IO`；eMIPS 接口较宽，建议先在 fabric 边界用普通 IO/自定义 `EXT_IF` tile 把端口打拍/分组，再在 fabric 内实现状态机与数据通路；不要直接套 RISC-V `CPU_IF` 假设（它没有改 PC/MA-WB 重入）。
   - 规模估算：默认 14×10 模板仅有 672 LUT4；原扩展槽按 LX25 的 ~12% 估算约 2.5k LUT4，需要约 4× 的 LUT4AB 数量（例如把行/列扩到 20+×?，仍远低于 FABulous 32×32 上限），并加若干 RegFile/RAM_IO/DSP tile。具体先在 Verilator 里用小 fabric 跑通闭环再扩。
   - 配置协议映射：把 `eFPGA_Config` 并行口接到一个小 MMIO/extension controller wrapper（基址 `0xFFEE0000` 附近），CPU 写 32-bit 帧数据 + 低 5 位列选/罗马位（看 `ConfigFSM` 对 `FrameAddressRegister` 的解析）；帧级 `FrameStrobe` 天然支持只重配特定 tile 列，对应 eMIPS 的“加载/卸载扩展”；`LD/EN/TR/PR` 仍需由 CAP 控制 wrapper 映射到新 fabric 的复位/隔离（不能直接复用原 `busmacro` 握手）。
4. 验收里程碑：
   - M0：TISA 仿真 + FABulous 默认流程（已完成工具验证）；
   - M1：Verilator 中 CPU 写帧 → fabric 内 LUT4 输出变化；
   - M2：fabric 实现一条 `mmldiv64` 等价扩展，TISA 加载后跑 `mmldiv64_test2` 通过（先 noext/静态对照）；
   - M3：可选 `FABulous nix-env` + LibreLane → sky130/IHP GDS，做面积/时序/重配置时间评估；当前 `/opt/oss-cad-suite` 只覆盖 RTL→bitstream，GDS 还需补 OpenROAD/KLayout/PDK 环境。

### Phase D（可选）：OpenROAD 静态 ASIC

若目标是流片而非快速可运行：在 Phase A/B 的单时钟、去三态、去 `initial` 复位、存储宏化、外设瘦身基础上，再走 LibreLane/ORFS + sky130A 或 IHP SG13G2；本机目前只有 `/opt/librelane` 源码与 `/opt/IIC-OSIC-TOOLS` 镜像，需按 FABulous/OpenROAD 文档配置 Nix/容器后再验证。

---

## 5. 本轮验证命令与环境备注

```bash
# 1) Verilator 仿真可行性（本仓库新增脚本）
cd /home/yanlu/emips-emips_v1
bash sim/run_verilator.sh
# 结果：lint 0 error；bootloader PC=ffff010c / RESET_G=1；PASS

# 2) ECP5 静态开源流可行性（约 3 分钟）
bash sim/run_ecp5.sh
# 结果：Yosys synth_ecp5 -> nextpnr-ecp5 85k -> ecppack 产出 sim/build/mips_ecp5.bit

# 3) FABulous 默认流程（/tmp 下演示，需联网装 Python 依赖；未改仓库）
cd deps/FABulous
UV_PROJECT_ENVIRONMENT=/tmp/opencode/fab-venv uv sync
source /opt/oss-cad-suite/environment
export PATH=/tmp/opencode/fab-venv/bin:$PATH
FABulous create-project /tmp/opencode/fabdemo
FABulous -p /tmp/opencode/fabdemo run "run_fab"
FABulous -p /tmp/opencode/fabdemo run "compile_design user_design/sequential_16bit_en.v"
```

说明：
- 脚本优先使用 `/opt/oss-cad-suite`；若换机器，需把 `yosys`、`nextpnr-ecp5`、`ecppack`、`verilator` 加入 PATH。
- `sim/build/` 是生成目录（已加入 `sim/.gitignore`），可随时删除重跑。
- `run_ecp5.sh` 的 `--lpf-allow-unconstrained` 仅为流水线走通证明；实际上板需替换为板级 LPF（引脚 + `FREQUENCY`）。
- `docs/` 中已有的三份报告仍可作为架构取舍、BBTools/M2V 重写和完整阶段规划的依据；本文件只补充“本轮实际跑通了什么、还缺什么、下一步怎么接”。
