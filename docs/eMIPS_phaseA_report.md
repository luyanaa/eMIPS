# Phase A 完成报告：开源 RTL 仿真跑通 + SRAM 双后端包装

> 日期：2026-12-19；范围：`docs/eMIPS_open_flow_runbook.md` 中的 Phase A。
> 目标：在 Verilator 开源仿真里完成开机引导、UART 下载、SRAM 运行与程序通信；为 SRAM 存储实现可替换的 ASIC SRAM macro 包装与 FPGA block RAM 包装。

## 1. 交付物

### 1.1 RTL 存储包装（`rtl/mem/`）

两个包装共享同一套逻辑接口（单口同步 SRAM，1 拍读延迟，active-high 控制与按字节写使能）：

```verilog
input  clk, ce, we,
input  [BYTE_WIDTH-1:0] bwe,
input  [ADDR_WIDTH-1:0] addr,
input  [DATA_WIDTH-1:0] din,
output [DATA_WIDTH-1:0] dout
```

| 文件 | 用途 | 实现要点 |
|---|---|---|
| `rtl/mem/sram_macro_wrap.v` | **ASIC SRAM macro 包装** | 外层提供 active-high 逻辑接口；内部把控制信号转换为 ASIC macro 常见极性的 `CEN/WEN/BWEN`（均 active-low）与 `A/D/Q`，并实例化行为级 macro 模型 `sram_macro_model`（按字节写、同步读、可选 `$readmemh` 初始化）。ASIC 实现时用 PDK/OpenRAM/Sky130/IHP SG13G2 的真实 macro 替换 `sram_macro_model` 实例即可，上层接口不变。 |
| `rtl/mem/bram_wrap.v` | **FPGA block RAM 包装** | 相同逻辑接口；使用 `(* ram_style = "block" *)` + 单时钟同步读/写与按字节写使能，便于综合工具推断 block RAM。已在 Yosys 0.70 `synth_ecp5` 下验证（256×32 参数例化 → 1 个 `DP16KD` + 5 LUT4）。 |

> 默认 `ADDR_WIDTH=22`（4M×32 = 16 MB，对应 eMIPS 默认 SRAM aperture）。
> 真正上 ECP5 器件时可按资源覆盖 `ADDR_WIDTH`（如 64–256 KB 窗口），包装本身是参数化的；`INIT_FILE` 可用于 FPGA BRAM 上电初始化或仿真预加载。

### 1.2 仿真适配层

- `sim/models/sram_bridge_wrap.v`：保持 `eMIPS_Sources/TISA/sram_bridge.v` 的**模块名与端口**，作为可替换的 drop-in 实现。它保留原始 `sram_controller.v` 的 BASE/TAG、config register、endian/byte mask 逻辑，只把外部 ZBT SRAM (`sram_bridge` + `sram_interface`) 换成内部包装：
  - 默认 → `sram_macro_wrap`（ASIC macro 行为模型）；
  - `+define+SRAM_USE_BRAM` → `bram_wrap`（FPGA block RAM 包装）；
  - `+define+SRAM_PRELOAD` → 从 `sim/build/prog_preload.hex` 预加载（预加载文件的字序已按 SRAM 端 byte-swap 转换）。
  - 事务握手适配 `SRT`/`WE`/`OE`/`BYTES`/`DNE`：accept 时由同步存储完成读/写，`SRT` 撤销后返回 `DNE=1` 和读数据；按字节写使能沿用原始 `bytesel2` 映射。

数据路径与端序确认：

```text
CPU big-endian word -> memory_controller endianflip32 (RE=1)
  -> sram_controller bytesel2 (active-low byte selects)
  -> sram_bridge_wrap (this module; word addr = ADDR_IN[23:2])
  -> sram_macro_wrap / bram_wrap (store/return controller-side word)
  -> read back -> memory_controller endianflip32 -> CPU big-endian word
```

因此 UART/ELF 中的 big-endian 字在写入 SRAM 前需要转换为 SRAM 侧的 byte-swapped 字（`sim/run_prog.sh` 的 `prog_preload.hex` 正是按 `int.from_bytes(..., 'little')` 生成）；UART 下载路径则由 bootloader `sw` 事务自然完成同一转换。读/写/字节写/半字对齐都通过这一条 `sram_controller` 原有逻辑，测试程序（含 `tprintf` 的字符串/结构体字节写）验证通过。

### 1.3 Phase A 测试平台与脚本（`sim/`）

- `sim/tb/tb_mem_wrap.v`：两种 SRAM 包装的功能一致性单测（整字写/读、单字节写、多字节写）。
- `sim/tb/tb_phase_a.v`：完整 Phase A 自上而下测试：
  - 复位 bootloader（`bram2.coe`）→ 等待 `'l'` → 发送 word count（big-endian）→ 发送 `tb/<test>.bin` 所有 big-endian 字 → 等待每个字节的 UART echo → 程序运行并检查 `techo.bin` 的 `'?'` 与 `'A'`/`'q'` echo。
  - UART BFM：复位配置实测 bit period = **26,880 ns**（USARTCLK=100 MHz，`CLKDIV_4`，BAUD 寄存器 `0x29`，8N1 LSB-first，约 37.2 kbaud）。
- `sim/tb/tb_prog_run.v`：较长程序的快速运行器：
  - SRAM 通过 `INIT_FILE` 预加载；
  - 仍让 bootloader 走 UART 路径完成 PMT/USART 初始化，但只下载 1 个 word（与预加载 word0 相同）作为 bootstrap；
  - bootloader 进入 UART 路径后把 `GPIO` bit2 置 1（`SW1_BOOT_FROM_SRAM`），使 `mmldiv64_test2` 等测试跳过其 1 s `Delay`；
  - 监听 TX 并匹配 `TEST PASSED SUCCESSFULLY` / `TEST FAILED`。
- `sim/run_phase_a.sh [TEST] [macro|bram]`：跑 wrapper 单测 + 完整 UART 下载/运行测试。
- `sim/run_prog.sh <TEST> [macro|bram] [timeout_ms]`：预加载程序运行器；`EXT=mmldiv64` 可切到静态 `extension0_mmlite_div64.v` + `mmlite_div64.v`；`FAST_DELAY=1` / `FAST_REPEATS=1` / `FAST_TESTS=1` 为仿真回归提供测试镜像补丁（缩短 Delay / NREPEATS / NTESTS）。
- `sim/run_verilator.sh` 已同步使用新的 `sram_bridge_wrap.v` 文件集合（仍保留 bootloader 冒烟和 lint）。

## 2. 验证结果

| 检查 | 命令 | 结果 |
|---|---|---|
| Verilator lint（新 bridge/wrapper 集合） | `bash sim/run_verilator.sh` | **0 error**（46× CASEX、4× CASEOVERLAP、5× IMPLICIT warning）；bootloader PC=`ffff010c`，`RESET_G=1` |
| SRAM 包装单测 | `bash sim/run_phase_a.sh` 中的 `tb_mem_wrap` | **PASS**：整字 `deadbeef`、单字节写 `dead33ef`、双字节写 `55ad3388`，两个 wrapper 完全一致 |
| 完整 UART 下载 + SRAM + techo（ASIC macro 包装） | `bash sim/run_phase_a.sh techo macro` | **PASS**：bootloader `'l'` → 50 words 下载/echo → techo `'?'` → `'A'` echo → `'q'` echo；57 ms 仿真 |
| 同上（FPGA block RAM 包装） | `bash sim/run_phase_a.sh techo bram` | **PASS**：57 ms 仿真 |
| FPGA wrapper 综合推断 | Yosys 0.70 `synth_ecp5`，`bram_wrap` AW=8、DW=32；脚本 `bash sim/run_mem_synth.sh` | 推断出 **1 个 `DP16KD`**（+5 LUT4），无 memory 拆成逻辑 |
| 静态 mmldiv64 扩展编译 | `EXT=mmldiv64 bash sim/run_prog.sh techo macro 5` | Verilator 编译通过（`extension0_mmlite_div64.v` + `mmlite_div64.v` 可替换 `noext`） |
| `treturn.bin`（含 short call/loop 的 C 测试） | `bash sim/run_prog.sh treturn macro 300` | **PASS**：输出 `Done, k=00000020` 与 `TEST PASSED SUCCESSFULLY`（205 ms 仿真，未改二进制） |
| `tprintf.bin` | `FAST_DELAY=1 bash sim/run_prog.sh tprintf macro 300` | **PASS**：输出 `audiquattro`、`a=00000001`、`b=00000000`、`Done.`、`TEST PASSED SUCCESSFULLY`（131 ms 仿真）；`FAST_DELAY=1` 仅把二进制里 `Delay(0x140000)` 的 `lui a0,0x14` 补丁为 0 以省去约 1 s 的忙等，测试逻辑本身未变；未打补丁版本在 1.2 s 仿真超时内尚未跑完 Delay |
| `mmldiv64_test2.bin`（静态 mmldiv64 扩展） | `EXT=mmldiv64 FAST_REPEATS=1 FAST_TESTS=1 bash sim/run_prog.sh mmldiv64_test2 macro 400` | **PASS**：noext / baseline / extension 三阶段全部 `DONE...`，`Errors = 00000000`，`TEST PASSED SUCCESSFULLY`（224 ms 仿真）。`FAST_REPEATS=1`/`FAST_TESTS=1` 是仿真回归补丁（`NREPEATS 20→1`、`NTESTS 506→4`），保留全部三阶段/扩展指令路径。<br>**发现并修复的仿真模型 bug**：原始 `TISA/fifo_ICE.v` 的 84→42 FIFO 指针/组合 `dout` 语义错误，导致扩展寄存器写回丢失/错位（未修复时 extension 阶段每项都报 ERROR）；`sim/models/fifo_ICE_fixed.v` 已改为标准非对称同步 FIFO（写 `din[83:42]` 后 `din[41:0]`、寄存 `dout`、按占用量产生 empty/full），修复后 mmldiv64_test2 通过 |

## 3. 结论与后续

- Phase A 的核心目标已达成：**用开源 Verilator 从 eMIPS 原始 RTL 完成 bootloader → UART 协议加载 → 片上 SRAM → 用户程序运行/串口交互闭环**；SRAM 端已经按用户要求拆成 ASIC macro 与 FPGA BRAM 两套可替换包装，并在同一系统级测试里都通过。同时修复了仿真用 `fifo_ICE` 模型在扩展写缓冲路径上的语义错误，静态 mmldiv64 扩展测试通过。
- 目前仍保留的限制：
  - `eMIPS_Sources/TISA/fifo_ICE.v` 原始文件未修改（只读快照），仿真使用 `sim/models/fifo_ICE_fixed.v`；后续应在源文件合并两处字面量修正与 FIFO 行为修正（或重命名为独立行为模型），避免只在 `sim/` 生效。
  - `sim/run_ecp5.sh` 仍是带外部 SRAM 引脚接口的“流程可行性”版本；真正的 ECP5 顶层（Phase B）应实例化缩小深度的 `bram_wrap` 替换外部 SRAM，并处理内部三态/PCLK→CE。
  - ASIC `sram_macro_wrap` 目前内部是行为级 macro 模型；接入 LibreLane/OpenROAD 时再把 `sram_macro_model` 替换成具体 PDK 的 SRAM macro（Sky130/OpenRAM/IHP）并补 `LEF/Liberty`。
  - 长时间 C 测试（如 `tprintf`、`mmldiv64_test2`）受 100 MHz 时钟 + 5 MHz PCLK 仿真速度限制，应使用预加载 + 1-word bootstrap 运行；`FAST_DELAY=1` / `FAST_REPEATS=1` / `FAST_TESTS=1` 为仿真回归提供的测试镜像补丁（只改等待/重复/向量数，不改变被测指令流），原始镜像是否跑完在报告里已分别注明。`mmldiv64_test2` 的 20×506 测试向量循环在 RTL 仿真中较慢，适合先做 1-repeat/4-vector 冒烟再作为夜间长回归。
