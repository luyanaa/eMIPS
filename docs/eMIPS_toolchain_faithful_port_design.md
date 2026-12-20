# 专题报告：eMIPS 忠实移植的周边工具拆分与重写方案（BBTools / M2V / MMLite）

> 承接 `docs/eMIPS_project_review_and_modernization.md`（主报告）与 `docs/eMIPS_open_flow_port_addendum.md`（open-flow 补充）。
> 本报告回答：走**忠实移植**路线时，周边软件工具先拆哪些、BBTools 怎么重写、M2V 用开源工具链怎么做、MMLite 怎么处理。
> 证据来源：手册 §2.3/§4.2/§4.5–4.8、`bbtools/*.exe|*.dll` 的二进制字符串、`tb/bbtools/patts.bbw`、`tb/compile4.cmd` / `c_compile4.cmd`、`eMIPS_Sources/Extensions/*`、MSR 技术报告（文末参考）。

---

## 0. 一页结论

1. **"先拆分周边工具"是对的，而且顺序几乎不由你选**：`bbtools` → `m2v` 是硬依赖（`bbmatch -c` 产出的 BBW 文件就是 `m2v` 的输入）；`bbtools` 本身完全不依赖 RTL，是唯一能立刻动手、且可以在 **Wine 里跑原版 exe 当测试预言机（oracle）** 做逐字节比对的包。**第一个交付物 = BBS/BBW 读写库 + `bbfind/bbdump/bbmatch/bbsort/bbselect` 5 个命令的忠实重写。**
2. **BBTools 重写 = clean-room Python**：格式已经能从字符串和样例倒推出 80%（BBS 二进制头含 `BasicBlocksOffset/Size/MetadataOffset/Size`，块记录 `Offset/Size/Hash[4]/SRep/DRep/LAddr`，哈希走 Windows CryptoAPI **MD5**；BBW 是纯文本，有 `[bbname]/[encoding]/[code]/[disasm]/[registers]/[values]` 六节）。剩下的 20%（文件头魔数/对齐、MD5 究竟对哪些字段做、`bbfind -m` 改写方式）**必须靠 Wine 跑原版生成 golden 样本来标定**，不要凭猜。
3. **M2V 重做的骨架是"前端复用 + 开源求解器换掉原版手写调度 + 开源形式验证当安全带"**：BBW→DFG→调度→SystemVerilog。调度器用 **OR-Tools CP-SAT**（约束可解释，原版那句 `Unsolvable constraints...` 在这里变成可读的冲突报告）；等价性用 **Yosys/SymbiYosys(eqy)** + Verilator 随机差分。原版 m2v.exe 运行时读的 **3 个模板 (`m2v_ex_bp.v` / `m2v_state_mc.v` / `m2v_mod_bp.v`) 在仓库里缺失**——这是 M2V 线真正的"移植工作量"，要从 `Extensions/*/extension0_*.v`（尤其是 `mmldiv64` 的 wrapper，端口面 4 读 2 写）反向归纳重建。
4. **MMLite 不是移植的必要条件，先别在它身上卡住**：仓库**没有 MMLite 源码**（只引用 `%MMLITE_SDK%`），但有 **`tb/Ml.bin`（67,664 B，基础 RTOS 镜像）和 `tb/Mlfs.flp`（1 MB flash 文件系统镜像，strings 里能看到 shell 工具 `ll.exe`/`lsmodule.exe`/`sock.exe`/`ping.exe`/`srfs/`/`mmldiv64_ext.exe`…）**——它俩可以直接当"黑盒黄金镜像"验证你的新板/新 RTL。`tb/` 的 33 个裸机测试（只依赖 `print.h` + `<mips\ml40x.h>`）**根本不需要 MMLite**。三条路：**A 找源码重建 / B 黑盒用现成镜像 / C 自写 1–2k 行 `nano-ml` 最小运行时**；建议"限时 1 周试 A，B 当基线，C 按需长出来"。
5. **额外发现（不在你三问里但同属工具线）**：Giano 只被手册用于 §4.6 的 DRep profiling，不参与构建 → 不必重写 Giano 本体，用 **Unicorn Engine** 写 ~300 行 `bbsprof`（块入口计数→回写 BBS）即可，或直接用 Verilator testbench 计数。

**建议工期（1 人半职）**：W1 环境+golden+格式定型 → W2–3 bbtools-ng 核心闭环 → W3–5 m2v-ng M0→M1（模板重建）→ W4–6 mmchain（现代 gcc 重编 tb 测试）+ MMLite 决策落地。

---

## 1. 周边工具全景：拆分边界与依赖

### 1.1 现状盘点（仓库里有什么、缺什么）

| 资产 | 位置 | 原始形态 | 忠实替代 | 缺口 |
|---|---|---|---|---|
| BBTools 10 个 exe + `bbs.dll`/`bbw.dll` | `bbtools/`（Win32 PE，VC8，2007-12） | 闭源二进制 | Python 重写 `bbtools-ng` | 源码；格式细节需标定 |
| M2V | `bbtools/m2v.exe`（192 KB） | 闭源二进制 | Python 重写 `m2v-ng` | **3 个模板文件缺失** |
| 样例 BBW | `tb/bbtools/patts.bbw`（3 个 pattern：`return`/`__ull_div`/`R_DrawColumnLoop_c`） | 文本 | 作为语法与黄金用例基准 | — |
| 交叉工具链 | `%MMLITE_SDK%\tools\emips\bin`（gcc 4.2.0 / binutils 2.17 / gdb 6.6，mips-elf） | 缺失 | 现代 `mips-unknown-elf-gcc` + 适配层 | 见 §4.3 |
| 链接脚本 | `tb/Software/emips.x`（`elf32-bigmips`，`. = 0x4000`）+ 脚本里 `-Ttext 80000000` | 在 | 原样用 | — |
| SDK 头 | `<mips\ml40x.h>` 等（`tb/*.c` 33 处 `#include`） | 缺失（只留 `print.h`） | 从 RTL 地址表 + TB 引用反推重建 | 反斜杠路径要处理 |
| Giano 模拟器（ML401.plx） | 不在仓库 | 二进制 | `bbsprof`（Unicorn）或 RTL 计数 | — |
| MMLite RTOS 源码 | 不在仓库（原址 research.microsoft.com/invisible，build≥112） | 缺失 | 路线 A/B/C（§4） | 可获取性未知 |
| MMLite 运行镜像 | `tb/Ml.bin`、`tb/Mlfs.flp` | 二进制 | **可直接当黄金镜像** | — |
| host 服务/工具 | `tb/serplexd.exe`、`download.exe`、`strataflash.exe`、`win_testit.exe`、`Software/eBug/emips2gdb.exe`（C++ 源码在） | Win32 | Wine 直接跑；`emips2gdb` 可重编对接现代 GDB | — |
| 比特流/打包 | `eMIPS_Configurations/`：`*_routed_full.bit`、`*_routed_partial.bit`、SystemACE `.ace`（ASCII hex 文本，iMPACT 产） | 在 | 新 flow 不需要 `.ace`（JTAG/ICAP 直载，见 open-flow 报告） | — |

### 1.2 端到端数据流（工具箱在流里的位置）

```
 [mips-elf gcc/as]  prog.c -> prog.o
        |
        v  ld -r -T emips.x -Ttext 80000000 -estart -d -g   (compile4 / c_compile4.cmd)
     prog.rel  (可重定位 ELF，带 .rel/.symtab/.gstabs)
        |
        +--> bbfind -b prog.exe.bbs -s prog.nm [-T 80000000] prog.rel
        |        └─ 切基本块 / 规范化(-c) / 算 hash(MD5 分层) / 写 BBS + 文本符号表
        |
        +--> bbfind -T 80000000 -m patts.bbw -s prog.rel.nm prog.rel prog.rel.out
        |        └─ 按 BBW 模式匹配基本块，重写指令字（"Will rewrite %d matching basic blocks"），再 objcopy -O binary -> .bin
        |
   [Giano + BBS_SUPPORT] 运行 prog，逐块累加 DRep 并回写 prog.exe.bbs
        |
   bbsort -r -dynamic -> bbdump -> bbselect -hash:X.Y.W.Z -> bbmatch -c ignore blk.bbs > blk.bbw
        |
        v  (人工编辑 bbw：选 opcode / encoding)
   m2v blk.bbw blk.v  ──(模板 m2v_ex_bp.v / m2v_state_mc.v / m2v_mod_bp.v)──>  可综合 Verilog "ext_id"
        |
   [Yosys 综合 -> nextpnr/OpenROAD]；老 flow：ISE 8.2i PR -> partial .bit -> .ace -> System ACE / tsysace / ace2se(SE) 
        |
   MMLite:  Ml.bin + Mlfs.flp（shell/srfs/serplexd）；ace2se 把 exe+ace+签名 包成 .se
```

**结论**：拆分边界天然是 4 个包 —— `bbtools-ng`（含 BBS/BBW 库）、`m2v-ng`、`mmchain`（编译/链接/头文件的工具链胶水）、`mmlite`（RTOS 路线）。`bbsprof` 是 `bbtools-ng` 的附属小工具。

---

## 2. BBTools 重写规格（`bbtools-ng`）

### 2.1 包结构

```
tools/bbtools/
  pyproject.toml                 # pipx install -e .，暴露 10 个入口点 + 统一 `bb`
  bbtools/
    cli.py                       # 10 个命令的 argparse，usage 逐字对齐原版
    image.py                     # ELF32 MSB（可重定位 .o/.rel，ld -r 产物）+ PE 装载；段/符号/重定位
    mips.py                      # 指令解码 / 反汇编（十六进制数无 0x 前缀）/ 指令属性（读写寄存器、分支、延迟槽）
    cfg.py                       # 基本块划分、分支分析(-p)、规范化(-c)、块内指令排序(-C)
    bbs.py                       # BBS 二进制读写（FileHeader / BlockInfo / blockmap）
    hashing.py                   # 分层 MD5（opcode / register / value 三层，见 §2.3）
    bbw.py                       # BBW 文本 解析/序列化/匹配/实例化
    rewrite.py                   # bbfind -m / bbrewrite：在镜像里匹配 BBW 块并按 encoding 重写
    prof.py                      # DRep 汇总/归一化（bbsprof / Giano 产物）
  tests/
    golden/                      # Wine 跑原版 exe 的产出（.bbs/.nm/.bbw/.out）
    test_bbs_roundtrip.py  test_bbw_roundtrip.py  test_bbfind_match.py
    test_cli_golden.py           # 每个命令：输入 -> 与原版输出逐字节对比
```

依赖只用标准库（`hashlib`、`struct`、`argparse`、`bisect`）+ `pytest`（dev）。没有性能压力（镜像 < 1 MB；Ml.bin 67 KB）。

### 2.2 命令规格（来自二进制 usage 字符串）

| 命令 | 原版 usage | 行为要点 | 验收 |
|---|---|---|---|
| `bbfind` | `bbfind [-c[n]] [-p] [-d] [-z] [-T hexAddr] [-v Flags] [-s sym] [-b bbs] [-m macro] InFile [OutFile]` | 三合一：①从 ELF/PE/`.rel` 切基本块写 BBS(-b)、符号文件(-s)；②反汇编(-d)、分支分析(-p)、规范化(-c[n])、块内排序(-C)、`-P<n>` 处理器、`-T` 重定位基址；③`-m BBW` 模式匹配并**重写镜像**，统计 "Will rewrite %d matching basic blocks"。`-v` 位标志：0x1 重定位前反汇编、0x2 打印符号、0x4 重定位、0x8 指令属性、0x10 trace `.REL`、0x20 内存分配 trace、0x40 计算基本块。内部 blockmap 出错报 `WARNING blockmap corrupted? slot %d status %x` | `bbfind -T 80000000 -m patts.bbw -s t.rel.nm t.rel t.rel.out` 与原版 `.out` **逐字节相等** |
| `bbdump` | `bbdump BasicBlocksFileName [SymbolsFileName]` | 人读输出：`[%d] Off %2x Size %2d Hash [%8x %x %x %x] SRep %d DRep %d LAddr +%x`，带符号名 | 输出文本与原版一致 |
| `bbmatch` | `bbmatch [-v] [-c] PattFilename BBSFilename` | `-c`：从 BBS 生成 BBW 骨架到 stdout（`bbmatch -c ignore MyBlock.bbs > MyBlock.bbw`，第一个位置参数会被忽略）；非 `-c`：用 PattFilename 的 pattern 去匹配 BBS | `-c` 生成物与原版一致；`bbw.py` 可回读 |
| `bbsort` | `bbsort [-v] [-r] [-<how>] SourceBbs1 [DestBbs]` | `<how>`：`-hash`（默认）/ `-dynamic`（按 DRep）；`-r` 反向 | 排序结果顺序一致（同值 tie-break 需用样本确认） |
| `bbselect` | `bbselect [-v] [-p<n>] <How> SourceBbs1 [DestBbs]` | 条件 5 族 × 两种运算符：`-hash:h1.h2.h3.h4` / `-hash?h...`；`-size:n` / `-size?n`；`-static:n` / `-static?n`；`-dynamic:n` / `-dynamic?n`；`-address:h` / `-address?h`。`?` = greater than（严格性待标定） | 子集选取一致 |
| `bbcat` | `bbcat [-v] SourceBbs1 SourceBbs2 CatBbs` | 拼接；手册用法 `bbcat MyBlocks.bbs Block3.bbs MyBlocks.bbs` ⇒ **必须支持 dst == src1**（先全读再写） | |
| `bbmerge` | `bbmerge [-v] [-V] [-p<n>] SourceBbs1 SourceBbs2 [MergedBbs]` | 合并两个 BBS（按 hash 对齐，`-p<n>` binds to processor `<n>`） | 语义待原版对照 |
| `bbuniq` | `bbuniq [-v] [-V] [-p<n>] SourceBbs1 [DestBbs]` | 单文件去重（同上 `-p<n>`） | 语义待原版对照 |
| `bbrewrite` | `bbrewrite [-v] PattFilename BBSFilename ImageFilename` | 用 pattern + BBS 重写镜像（与 `bbfind -m` 同族，差别待标定） | |

> "忠实"定义为**文件格式 + CLI 行为兼容**，不追求复刻 DLL 的 C API（`bbs.dll`/`bbw.dll` 的导出函数不用逐个抄）。
> `bbsort` 是否支持 `-static`：仅 `bbselect` 的帮助文本里有 `-static:`，`bbsort` 的字符串里只见 `-hash`/`-dynamic` —— 用 Wine 试一下即可定。

### 2.3 BBS 二进制格式（从 `bbs.dll` 字符串提取的字段级事实）

- **文件头**：`BasicBlocksOffset`、`BasicBlocksSize`、`MetadataOffset`、`MetadataSize`；有架构 tag（`MIPSBE` / `ARMLE` / `PPCBE`…，错 tag 报 `Bad machine tag`）；读入时打印 `Read BBS file %s [%d:%d] %d basic blocks`（方括号里像是 offset:size 的 span）。元数据区 = blockmap（hash 槽 + 状态，见报错串 `slot %d status %x`）。
- **块记录**：`Offset`、`Size`、`Hash[4]`（h1 h2 h3 h4，打印 `%8x %x %x %x`）、`SRep`（static replication count）、`DRep`（dynamic replication count）、`LAddr`（load address）。
- **哈希**：`bbs.dll` 含 `CryptAcquireContextA/CryptCreateHash/CryptHashData/CryptGetHashParam` 与字符串 **"Acquisition of MD5 context failed."** ⇒ 128-bit **MD5**，正好 4 个 32-bit word。
- **分层匹配**：函数名 `MipsMatchOpcodes / MipsMatchRegisters / MipsMatchValues`、`BbsMakeHash`、`MipsCanonical`、`RelocateMipsEntry`、`SwapHalf/SwapWord` ⇒ 哈希按"操作码序列 / 寄存器序列 / 立即数(value)序列"分层参与（`-c` 规范化程度 `n` 决定哪几层进 hash 还是先做符号化）。**输入到底怎么喂给 MD5 需要标定**（见 §2.6 步骤 3）。
- 待标定项：magic/version 字段与宽度、各段对齐、字符串（`MIPSBE`）是定长 char[8] 还是变长、头是 x86 原生 little-endian。

### 2.4 BBW 文本格式（从 `tb/bbtools/patts.bbw` + `bbw.dll` 字符串归纳）

样例（`patts.bbw`，CRLF）：

```
[bbname return]
MIPSBE
[encoding]
[v1=v0+8]b26.6:c011111;b21.5:r1;b16.5:r2;b0.16:v1;
[code 12]
1000228c
8004000
18002124
[disasm]
lw      r2,10(r1)
jr      r2
addiu   r1,r1,18
[registers 3]
0,29,31
[values 2]
{0,6,10}
{8,6,18}
```

归纳语法（EBNF 风格）：

```
bbwfile   := block+
block     := "[bbname" NAME "]" NL NL? ARCH section+
ARCH      := "MIPSBE" | "ARMLE" | "PPCBE" ...          # 每块一行
section   := "[encoding]"   encLine
           | "[code" N "]"  N/4 个 32-bit hex word（N = 字节数）
           | "[disasm]"     每条指令一行（原 objdump 风格文本）
           | "[registers" N "]"  一行 0..31 的逗号分隔寄存器号
           | "[values" N "]" | "[valuess" N "]"   N 行 "{a,b,c}" 三元组
encLine   := [ "[" precond "]"] field (";" field)* ";"
precond   := expr (";" expr)*          运算符 ∈ { '=', '<', '>', '!' }（bbw.dll: "Bad operator, must be one of '=' '<' '>' '!'"）
field     := 'b' POS '.' WIDTH ':' ( 'c' BITSTR | 'r' INDEX | 'v' INDEX )
```

细节与坑：

- `[code]` 的 hex 是**小端数值**：`1000228c` 对应指令字节 `8c 22 00 10`（MIPS BE 的 `lw r2,0x10(r1)`）；`[disasm]` 里数字是**十六进制且不带 0x**（`10` = 0x10）。
- `b26.6:c011111` = bit 26 起 6 位放常数 `011111`（0x1F）；`r1/r2` 占 5 位寄存器号；`b0.16:v1` 占 16 位 value 字段。三个样例的 opcode 分别是 `0x1D/0x1E/0x1F`（MIPS-I 里留给 SPECIAL2/SPECIAL3 的空间）——**扩展指令 opcode 就取自这里**。
- **`[valuess 1]` 是样例里的拼写变体**（第二块），而 `bbw.dll` 合法节名表只有 `'bbname' 'encoding' 'code' 'disasm' 'registers' 'values'`（错名报 `Bad section name, one of ... required.`）。解析器两种都要接受；写回用哪种待用原版验证。
- 报错串还有 `First section must be the 'bbname' one.`、`Section expected, missing '['`、`{ENC %d,%s}`、`{CODE %d}`、`{REGS %d}`、`{VALS %d}`、`ClonePattern`、`MatchBbwFileToBbs`——可作为解析器错误信息的对齐清单。
- **学习 `[encoding]` 语义最稳的办法**：`bbmatch -c` 就是从 BBS **自动生成**这些 encoding 行的工具 → 对几个已知块跑原版 `bbmatch -c`，看它怎么把块里的"可变位"（寄存器号、value）翻译成 `rN/vN` 与 precond，就不用猜。

### 2.5 `bbfind -m` 改写的待标定问题

手册 §4.7 只说 "patch all occurrences of the blocks in the image"，字符串说 "Will rewrite %d matching basic blocks"。**到底是把整块原地覆盖成一条扩展指令 + 若干 NOP，还是插到块首并用 `PCNEXT` 跳过原块，必须跑一次原版看 `.out` 的字节**。这直接决定 `rewrite.py` 的实现，也是 `m2v-ng` 生成的扩展如何被调用（`PCNEXT`/`JMPADD` 信号在扩展口上）的契约。

### 2.6 逆向与对齐工作流（约 3–5 天）

1. 装 Wine（`brew install --cask wine-stable`）→ 直接跑 `bbtools/*.exe`（`bbdump.exe`、`bbfind.exe`…），确认 32 位 PE 在 macOS Wine 下能起。
2. 生成 golden 集：`bbfind -b t1.bbs tb/t1`、`-s`、`-T 80000000 -m patts.bbw tb/t1.rel ...`（仓库里的 `tb/*.rel.bin`、`tb/t1` 是 ELF32 MSB、未 strip，有符号表，可直接当输入；需要 `.rel` 时用 `c_compile4.cmd` 的 ld 命令重造一个）。
3. **标定 BBS 布局**：`xxd` golden `.bbs`，用 `BasicBlocksSize ≈ 块数 × 记录长度` 找记录长度与字段宽度；用 `bbdump` 的数字对号入座；对比两个只差一条指令的镜像的 `.bbs`，看 hash 4 word 如何变 → 判断哪层（opcode/reg/imm）进了 MD5。必要时 `objdump -d bbs.dll` 看 `BbsMakeHash` 调用点。
4. 写 `bbs.py`/`bbw.py`，用 `tests/golden` 做字节级 assert；迭代到 10 个命令全绿。
5. 一旦格式定死，把 golden 集固化进 CI（wine 可选，平时跑快路径：golden 文件 + pytest）。

### 2.7 替代 Giano 的 DRep profiling：`bbsprof`

- 现状：Giano 仅用于 §4.6 profiling（读 `prog.exe.bbs`、逐块累加 DRep、跑完回写），不参与构建；本体不在仓库，只有 `eMIPS_Sources/Simulation/` 的 VPI 小件。
- **方案 a（推荐，~300 行）**：Unicorn Engine（`pip install unicorn`，QEMU TCG 内核）搭一台"MIPS32 + eMIPS CP0 r16 桩"的假机器：KSEG0/1 映射到镜像，ML401 外设（UART16550 等）做 MMIO hook（TX 直接 print），`UC_HOOK_BLOCK` 拿 PC → 在 BBS 的 `[Offset, Offset+Size)` 区间表上 `bisect` → `DRep += 1` → 结束时写回 BBS。遇到扩展指令（0x1D/1E/1F）可桩成"立即数=原块结果"的近似或退回方案 b。
- **方案 b（最忠实）**：Verilator 仿真 + testbench 里按 BBS 区间计数（慢，但和 RTL 行为零偏差，还能顺便当 DUT 测试）。

---

## 3. M2V：开源工具链重做方案（`m2v-ng`）

### 3.1 原版做了什么（论文 + `m2v.exe` 字符串硬事实）

- 论文（MSR-TR-2007-127）：三趟编译器 —— ①每条 MIPS 指令 lift 成布尔级**电路图/数据流图**；②在 eMIPS 微架构约束下**静态调度**；③输出可综合 **Verilog module `ext_id`**。TR-2008-110 加了访存、中断/TLB 事务模型；TR-2009-106 与 path-based scheduling 把单块扩到**多基本块路径**（自环路块 22× 加速），节点是"寄存器/指令节点"。
- `m2v.exe` 字符串证实：
  - CLI：`m2v [-v] bbw_PattFilename [VerilogOutfileName]`，默认输出 `a.v`。
  - 模板（运行时读取，**仓库缺失**）：`m2v_ex_bp.v`、`m2v_state_mc.v`、`m2v_mod_bp.v`。
  - 生成物结构：`module ext_id(... RS, RT, DIMM, JMPADD, REGWRITE, RI, SLL128 ...)`、`state_r` / `read_state_r` / `branch_state_r` / `write_state_r`、`PCNEXT`、`MAX_STATE`、`REG_READ_WAIT_STATES`；注释 `use read ports 3 & 4 to prevent write conflicts`。
  - 调度日志："Assigning cycles to Instructions and RegFile access..."、"**** Cycle ..."、"cycles at end of extension to free resources"、"written back to RF in cycle ... is being pipelined to meet cycle time"、"is being pipelined"。
  - 原版限制警告：`single read and single write not supported yet`、`instructions without register reads not supported yet`、`instructions without register writes not supported yet`、`illegal branch type`、`Unsolvable constraints... cost and pipeline time is greater than the cycle time`、`trying to write-back an uninitialized node`。
  - 端口实证（`Extensions/mmldiv64/extension0_mmlite_div64.v`）：扩展口有 **4 个读寄存器口（RDREG1..4DATA）、2 个写口（REGWRITE1/2 + WRDATA1/2 + WRREG1/2）**，故"读 3/4 口、写 1/2 口"与"单读单写不支持"的说法吻合。
- 手册 §4.8 的入口流程：`bbfind -b` → `bbmatch -c` → 人手编辑 bbw（选 opcode/encoding）→ `m2v MyExtension.bbw MyExtension.v`；并明确警告 "first version ... many and rather severe limitations"。

### 3.2 `m2v-ng` 架构

```
blk.bbw ──bbw.py(复用 bbtools-ng)──► BlockIR {insns, encoding 字段布局, registers, values}
        ──semantics.py─────────────► DFG（位向量数据流图，SSA 节点；支持 mux/mem/分支/写回多口）
        ──sched.py─────────────────► Schedule（每节点 cycle + 资源绑定：RF 读口/写口/算子/状态号）
        ──emit.py──────────────────► SystemVerilog  (ext_id: FSM + 数据通路)  ──► Yosys/nextpnr/OpenROAD
        └─golden.py────────────────► 参考行为模型（Verilog 组合块 / Python 解释器）──► sby/eqy/Verilator
```

1. **前端**：直接复用 `bbtools-ng` 的 `bbw.py`；`[encoding]` 的 `rN/vN/c` 字段布局同时是"扩展指令立即数字段怎么解包"的规格 —— 所以 BBW 库必须先定死。
2. **指令语义库**（`semantics.py`）：只覆盖原版支持的 MIPS-I 子集（可从 `m2v.exe` 的 opcode 名表 `strings` 里把清单扒出来，按单逐步对齐）。用 **z3-solver 的 BitVec 表达式**搭 DFG（开源、自带 `simplify`，同一份表达式既能挂到硬件发射又能当 golden 参考）。每条指令给出"输入 reg/mem → 输出节点"的样板（`addu/sub/u/sll/srl/sra/and/or/xor/nor/slt/sltu/mul/div...`、`lw/lb/lbu/lh/lhu/sw/sb/sh`、`beq/bne/blez/bgtz/j/jr/jal`、`addiu/ori/xori...`）。
3. **调度器 = OR-Tools CP-SAT**（Apache-2.0）：
   - 变量：每节点 `start[n] ∈ [0, H]`（H = 状态/拍数上界，如 ≤ 8）；每节点分配读口 `r ∈ {0..3}`、写口 `w ∈ {0..1}`、算子资源。
   - 约束：`start[s] + lat(s) ≤ start[t]`；每拍每资源 ≤ 1 占用；读寄存器在 cycle k、写回在 cycle m；总拍数（mex/makespan）≤ 目标；握手/状态编码 `MAX_STATE`。
   - 目标：最小 makespan → 次目标最小状态数。
   - 不可行时：用 assumption 提取最小冲突集（unsat core）→ 对应原版的 `Unsolvable constraints`，直接告诉用户"是哪条依赖链 + 哪个端口冲突"。
   - 规模：单块 DFG 通常 < 500 节点，CP-SAT 毫秒–秒级。要多块 path-based 调度（TR-2009）时，对 CFG 枚举路径/超块后套同一个调度器。
4. **Verilog 发射**：`emit.py` 模板化（Jinja2 或 f-string）输出 **SystemVerilog**；算术节点映射成 `assign` 表达式（`+ - & | ^ << >> $signed(...)`），多周期算子按调度拆进 FSM 的 `case (state_r)`；模块轮廓对齐原版 `ext_id` 端口（RS, RT, DIMM, JMPADD, REGWRITE, RI, SLL128, PCNEXT…），外层接 `extension0` wrapper（4 读 2 写）。
5. **验证回路（开源）**：
   - `golden.py`：同一 DFG 生成组合参考 `module ext_golden(rs_i, rt_i, mem_rd_i...) -> (rd1_o, rd2_o, mem_... o)`；
   - **形式等价**：Yosys + SymbiYosys（`sby`）+ `eqy` —— miter 假设"FSM 在 N 拍内 done、期间输入稳定"，断言 rd 输出序列 == golden；这是"生成器没算错"的最强保证；
   - **随机差分**：Verilator（`--binary` 或 cocotb）跑数千随机向量，边界用 `INT_MIN/-1`、溢出、`slt` 边界等；
   - **综合洁净**：`yosys -p "read_verilog -sv ext.v; synth -top ext_id; stat"`，再接 open-flow 报告里的 nextpnr/OpenROAD。
6. **缺模板的重建（关键路径）**：
   - `Extensions/mmldiv64/extension0_mmlite_div64.v`（241 行 wrapper + `mmlite_div64.v` 1227 行）等 6 个手写扩展是**现成的接口样例**；从它们归纳握手时序（INSTR → RI/ACK → 多拍 → REGWRITE/DNE → REWB/REMA 注回流水线）→ 写回 `m2v_state_mc.v`（FSM 骨架）、`m2v_ex_bp.v`、`m2v_mod_bp.v`；
   - 同名字段（`state_r`/`read_state_r`/`branch_state_r`/`write_state_r`/`MAX_STATE`/`REG_READ_WAIT_STATES`）逐一对照 `m2v.exe` strings；
   - 验收靶子：论文给的 **64-bit 除法用例** —— `m2v-ng` 生成结果应在拍数上不劣于手写 `mmldiv64`（论文称同速、面积约一半）。

### 3.3 开源组件角色表

| 环节 | 选型 | 许可 | 用途 |
|---|---|---|---|
| 约束调度 | OR-Tools CP-SAT | Apache-2.0 | 调度 + 最小冲突解释 |
| 位向量表达式 | z3-solver（或自写 200 行 BitVec） | MIT | DFG 构造 / simplify / golden 求解 |
| 形式等价 | Yosys + SymbiYosys + eqy | ISC | FSM vs 参考块 |
| 仿真 | Verilator（+ cocotb 可选） | LGPL-3 / BSD | 随机差分 |
| 综合/布图 | Yosys + nextpnr / OpenROAD | ISC / Apache-2.0 | 下游（见 open-flow 报告） |
| 可选 HLS 旁路（非忠实） | Calyx / XLS / Dynamatic | BSD-2 / Apache-2.0 / MIT | 研究对比用：从 C 语义重写 kernel，不适合按 eMIPS 端口/拍约束生成 |

> 不建议：Bambu / XLS / Dynamatic 这类"C→FPGA"HLS 直接当 M2V 替代 —— 它们解决的是 C 到流水线的综合，不理解 eMIPS 的寄存器口/`RI`/`ACK`/多拍注入约束，也接不上"二进制块打补丁"的闭环。它们合适作为旁路线研究的对照。

### 3.4 里程碑

- **M0（3–5 天）**：BBW → DFG → SV，仅支持 `patts.bbw` 的 3 个块；golden + Verilator 随机差分跑通；不接 TISA。
- **M1（1–2 周）**：模板重建，接上 `extension0` 端口；Verilator 里把 TISA + extension 拼起来跑；端到端用 `mmldiv64_test2`（C 程序经 `bbfind -m` 打补丁）验证。
- **M2（2–3 周）**：补齐原版指令子集 + load/store + 多状态拍行为；形式等价全覆盖；CP-SAT 冲突报告。
- **M3（研究级，可选）**：path-based 多块调度（TR-2009）。

---

## 4. MMLite 怎么办

### 4.1 现状盘点

- **MMLite = Microsoft Invisible Computing RTOS**（Helander & Forin, MSR-TR-98-53）：高度组件化系统架构（可选虚拟机管理器、可选调度器、动态组件装配）+ TCP/IP + 文件系统；MSR 项目页说它以 Microsoft Shared Source License 免费提供研究/教育使用。手册 §2.3.4：从 `research.microsoft.com/invisible` 取 build ≥ 112，`nmake –nologo TARGETCPU=mips TARGETTYPE=release TOOLS=gnu` 构建，产物 `build\mips_gnu\release\bin\Ml.bin`；x86 构建可得 `SERPLEXD` 等 server。
- **本仓库不含 MMLite 源码**（`compile4.cmd` 只引用 `%MMLITE_SDK%` 的 `include` 和 `tools\emips\bin`）。原下载站是 2000 年代 MSR 页面，当前未验证可访问（web.archive 本次被 403 挡住，未找到 GitHub 镜像）。
- **仓库里实际有**：
  - `tb/Ml.bin`（67,664 B，基础 RTOS 镜像，strings 含 `mmlite.exe`）；
  - `tb/Mlfs.flp`（1,001,792 B，flash 文件系统镜像，strings 可见 `ll.exe`、`lsmodule.exe`、`sock.exe`、`ping.exe`、`srfs/`、`mmldiv64_ext.exe`、`ext_test.exe`、`tsysace.exe`、`strataflash.exe`…）—— **可直接当黑盒黄金镜像**；
  - host 端 Win32：`serplexd.exe`（srfs 文件服务器，strings 见 `Microsoft MMLITE WinSock DLL` / `sernet.cob`）、`download.exe`、`strataflash.exe`、`win_testit.exe`、`win_thfs.c`（hostfs 串口压测 Windows 侧源码）、`Software/eBug/emips2gdb.cpp`（eBug↔GDB 桥源码）；
  - 33 个 `tb/*.c` 裸机测试：只 `#include <mips\ml40x.h>` + `"print.h"`，**不需要 MMLite**（`print.s` 提供 `PutChar/PutWord/Puts/GetChar/Delay/GetPsr/...`，`print.h` 里还有异常上下文 `CXTINFO`）。

### 4.2 三条路线（决策树）

| 路线 | 前提 | 工作量 | 得到 | 何时选 |
|---|---|---|---|---|
| **A. 找回 MMLite build≥112 源码并重建** | 官网/存档/作者索取能拿到归档 | 1–3 周（nmake→make、老 GCC→现代 mips-elf 修复） | 完整 RTOS+Tcp/ip+srfs+SE loader 可重编 | 要在板上跑 RTOS、改驱动、做 RTOS 下扩展动态加载实验 |
| **B. `Ml.bin`/`Mlfs.flp` 当黑盒黄金镜像** | 无 | ~1 天验证 | 原样启动、原样行为；不能改 | 先验证 RTL/新板兼容性（内存映射、UART、timer、sysace） |
| **C. 自写最小运行时 `nano-ml`** | 无 | 1–2 周（1–2k LOC） | 异常/中断、UART 控制台、简单线程、ELF/SE 加载、CP0 r16 扩展装卸 | 拿不到源码，又必须改板/加功能 |

**推荐**：**限时 1 周试 A**（搜 archive.org、学校/实验室镜像、MSR 项目页联系人）；**同时把 B 作为回归基线**（任何 RTL 改动后都要能启动 `Ml.bin`）；**C 只在确有需要时按模块长出来**。

### 4.3 若走 A：构建现代化的具体清单

- **构建系统**：原为 Windows `nmake` + `mkall`；用 GNU make 包装（保留 `TARGETCPU=mips TARGETTYPE=release TOOLS=gnu` 语义），不必重写 Makefile 体系。
- **编译器**：原 SDK 是 GCC 4.2.0 + binutils 2.17（`--target=mips-elf`）。现代 `mips-unknown-elf-gcc`（GCC 13/14）或 `mips-linux-gnu-gcc` 大概率可用，需处理：
  - `#include <mips\ml40x.h>` 的反斜杠在 POSIX 下不是目录分隔符 ⇒ 构建层做一次 sed（`mips\ml40x.h` → `mips/ml40x.h`），或提供兼容头；
  - `-gstabs` 已被现代 GCC 移除 ⇒ 改 `-gdwarf-2`（bbtools 只看符号表，不看 DWARF 调试格式）；
  - `-G 0`、`-mno-abicalls`、`--trap` 保留并验证现代 binutils 的 `as` 仍接受；
  - `-fno-common`（GCC 10 起默认）会让老代码的重复定义报错 ⇒ 逐处修；保守加 `-fno-strict-aliasing -fwrapv`；
  - `c_compile4.cmd` 里的 `-fPIC` 与 `-mno-abicalls` 并存，可先照抄再逐一去掉看效果。
- **头文件缺口**：`<mips/ml40x.h>` 等 SDK 头从 **RTL 地址映射 + `tb/*.c` 的引用**反推重建（验收 = 33 个 `tb` 测试全部编过且 `.bin` 在 RTL 仿真里跑通）；`print.h`、`emips.x`、`print.s` 已在。
- **SE / ace2se**：手册 §4.5 的 SE 镜像 = ELF 程序 + Extension ACE + SE Header + 签名；`ace2se MyProgram.se MyProgram.exe MyExtension.ace`，`-PhD` 设硬件属性 0xD（`SE_HW_PRIVILEGED 0x1`, `SE_HW_PERIPHERAL 0x2`, `SE_HW_PRIORITY_MASK 0xc`, `SE_HW_HIGH_PRIORITY 0xc`）。若 SDK 缺失，按手册结构写 ~200 行 Python 打包器（header 字段布局要再核对手册图表/已有样本）。
- **host 侧**：`serplexd.exe` / `download.exe` / `strataflash.exe` 直接 Wine 跑；`emips2gdb`（有 C++ 源码）可重编后对接现代 GDB（remote protocol 兼容；eBug JTAG 后端是主要改动点，列为 P2）。

### 4.4 若走 C：`nano-ml` 的边界清单

- **必须**：复位入口 → 清 bss → 设 sp → `main`；异常向量/`ExceptionHandler`（`CXTINFO` 结构在 `print.h` 已给出：gpr[32]+pc+sr+hi+lo）；UART 收/发；`print.s` 需要的 `PutChar/PutWord/Puts/GetChar/Delay/GetPsr/SetPsr/GetCause/GetEpc/Stop`；定时器中断；CP0 r16 写（EN/LD/TR/PR…位）装卸扩展；串口加载 ELF。
- **可以砍**：TCP/IP、srfs、文件系统、组件化装配、多 server。
- **验收**：`tb/` 的 `tthreads`、`tint`、`tsysace`、`mmldiv64_test2`、`ext_test` 能跑通。

---

## 5. 汇总路线图（单人半职，约 6 周）

| 周 | 交付 | 验收 |
|---|---|---|
| W1 | 环境（Wine、mips-unknown-elf-gcc、yosys、verilator、ortools、z3）；golden 集；BBS/BBW 格式定型 | 原版 exe 在 Wine 跑通；golden 的 `.bbs/.nm/.bbw/.out` 入库 |
| W2–3 | `bbtools-ng`：`bbs.py`/`bbw.py`/`image.py`/`mips.py` 库 + 10 命令 | 10 命令输出与 golden 逐字节一致；`patts.bbw` round-trip |
| W3–5 | `m2v-ng` M0→M1：DFG+CP-SAT+SV 发射+golden/sby/Verilator；3 模板重建 | `patts.bbw` 3 块生成 SV；64-bit divide 用例等价；接 `extension0` 端口 |
| W4–6 | `mmchain`：现代 gcc 重编 `tb` 测试（sed 反斜杠、-gdwarf-2、头重建） | 33 个裸机测试编过；`bbfind -m patts.bbw` 打补丁后待 RTL 仿真 |
| 并行 | MMLite 决策：A 限时试探，B 作基线（`Ml.bin` 启动），按需 C | `Ml.bin` 在新 RTL 上跑到 shell |
| 可选 | `bbsprof`（Unicorn）；`emips2gdb` 现代化（P2） | `bbsprof` 产出的 BBS 经 `bbsort -dynamic` 能选出热块 |

---

## 6. 风险与待标定清单

| # | 项 | 影响 | 处置 |
|---|---|---|---|
| 1 | BBS 文件头魔数/字段宽度/对齐；MD5 喂入内容（opcode/reg/value 分层规则） | 格式不兼容 | Wine golden + `xxd` + 必要时 `objdump -d bbs.dll`（§2.6） |
| 2 | `bbfind -m` 的改写机制（覆盖/插入 + PCNEXT 跳过） | `rewrite.py` 与 m2v 调用契约 | 跑原版看 `.out` 字节 |
| 3 | `[valuess]` 拼写原版是否接受 | 解析器兼容性 | Wine 试原版 |
| 4 | `bbmerge`/`bbuniq`/`bbrewrite` 的精确语义；`bbselect -hash?` 是否严格大于 | 行为偏差 | 用原版构造小样本标定 |
| 5 | m2v 3 模板缺失 | M2V 线最大工作量 | 从 `Extensions/*/extension0_*.v`（mmldiv64 等）+ `extension0_black_box.v` + 端口表反推 |
| 6 | 原版 m2v "cycle time" 约束的量化单位 | 调度模型 | 按"依赖链延迟 ≤ 1 拍预算"的抽象建模，预算表用 Yosys 时序标定 |
| 7 | MMLite 源码可及性 | 路线 A 成败 | 限时 1 周试探；不行转 B/C |
| 8 | 许可：`LICENSE` = Microsoft Shared Source License 1.0（仅研究/教育，衍生同许可，保留声明） | 发布合规 | bbtools/m2v 是 clean-room 重实现；发布时注明 origin；MMLite 源码同受约束 |
| 9 | 现代 GCC 与老代码不兼容（stabs、-fcommon、反斜杠 include） | 重编周期 | mmchain 层 sed + 编译旗标，逐项记录 |

---

## 7. 参考

- 手册 `Microsoft eMIPS.pdf`：§2.3.1（编译器）、§2.3.2（BBTools）、§2.3.4（RTOS）、§4.2（RTOS 下构建）、§4.5（SE/ace2se）、§4.6（BBTools profiling）、§4.7（打补丁）、§4.8（M2V）
- 本地证据：`bbtools/*.exe|*.dll` strings（usage/错误串/字段名/CryptoAPI 串）、`tb/bbtools/patts.bbw`、`tb/compile4.cmd`、`tb/c_compile4.cmd`、`tb/Software/emips.x`、`tb/print.h`、`tb/print.s`、`eMIPS_Sources/Extensions/mmldiv64/extension0_mmlite_div64.v`、`tb/Ml.bin`、`tb/Mlfs.flp`
- MSR 论文页：
  - MIPS-to-Verilog, Hardware Compilation for the eMIPS Processor（MSR-TR-2007-127）https://www.microsoft.com/en-us/research/publication/mips-to-verilog-hardware-compilation-for-the-emips-processor/
  - Automatic Generation of Interrupt-Aware Hardware Accelerators with the M2V Compiler（MSR-TR-2008-110）https://www.microsoft.com/en-us/research/publication/automatic-generation-of-interrupt-aware-hardware-accelerators-with-the-m2v-compiler/
  - M2V — Automatic Hardware Generation from Software Binaries（MSR-TR-2009-106）https://www.microsoft.com/en-us/research/publication/m2v-automatic-hardware-generation-from-software-binaries/
  - A Framework for Automated Acceleration of Application Binaries on eMIPS https://www.microsoft.com/en-us/research/publication/a-framework-for-automated-acceleration-of-application-binaries-on-emips/
  - MMLite: A Highly Componentized System Architecture（MSR-TR-98-53）https://www.microsoft.com/en-us/research/publication/mmlite-a-highly-componentized-system-architecture/
  - Microsoft Invisible Computing 项目页 https://www.microsoft.com/en-us/research/project/microsoft-invisible-computing/
  - Component Based Invisible Computing https://www.microsoft.com/en-us/research/publication/component-based-invisible-computing/
- 开源组件：OR-Tools（https://github.com/google/or-tools）、z3（https://github.com/Z3Prover/z3）、SymbiYosys/eqy（https://github.com/YosysHQ/sby 、https://github.com/YosysHQ/eqy）、Verilator（https://verilator.org）、Unicorn（https://github.com/unicorn-engine/unicorn）、Calyx（https://github.com/calyxir/calyx）、XLS（https://github.com/google/xls）、Dynamatic（https://github.com/dynamatic-tech/dynamatic）