---
name: software-replica
description: 复刻/吃透任意软件时使用——桌面 PE/ELF、.NET/JVM、Android APK/iOS IPA、Electron/Web、协议服务、固件、游戏、脚本打包（PyInstaller/Go/Node）。把"从一个软件到一份干净的、行为逐条一致的复刻件"拆成九步流水线：0 准备环境 → 1 认目标 → 2 静态画图 → 3 动态抓数 → 4 抓核心算法 → 5 还原数据结构 → 6 还原协议 → 7 写复刻件 → 8 差分验收。每一步都有交付物、过关标准、卡点对策，上一步没过不许进下一步。用户说"复刻这个软件 / 逆向这个软件 / 吃透这个软件 / 从零到跑通 / 写个一样的 / 九步流水线 / 差分验收"时加载本技能。
---

# 软件复刻九步流水线（Software Replica）

来源：老张AI讲堂《AI复刻详细教学从0到跑通！》(抖音 7720588642053278976)，落地扩展为可执行 SOP。
一句话：**把"复刻一个软件"拆成九步，每步有交付物、有过关标准、有卡点；上一步没过，别急着进下一步。**
流程铁律：**每个交付物都回读一遍，再进下一步。**

- 适用：用户自有 / 授权 / CTF / 实验环境的软件（含自家 APK、带授权客户端、企业内网系统、CTF 二进制、固件样本）。
- 不适用（要先问清）：纯黑盒且用户拿不出任何一份可分析材料（只有"一个网址"也够——见分型路由里的 6 服务端/协议分支）。

---

## 0. 起手（第一条指令）

用户给出目标后，**先建目录再动手**（任何文件都不落地到工作区之外）：

```text
<工作区>/replica-<target>/
  00_setup/      环境封存：清单、哈希、快照记录
  01_profile/    目标画像（一页纸）
  02_static/     调用图、核心函数、关键字符串
  03_dynamic/    断点表、样本集、日志
  04_algo/       算法伪代码
  05_struct/     字段偏移表、常量表、全局变量
  06_protocol/   协议文档、替身服务
  07_clone/      复刻件
  08_diff/       用例、差分报告
  99_report/     最终交付报告
```

然后按九步逐格填。**每完成一步：落盘 → 对照过关标准自检 → 过不了就停在这步**（写清楚卡在哪、需要做什么）。九步全绿才允许交付。

---

## 1. 九步总表（先立全局，再逐步下钻）

| # | 步骤 | 标题 | 交付物 | 过关标准 | 卡点 |
|---|---|---|---|---|---|
| 0 | 准备环境 | 先开隔离环境，备份、快照，再动手 | 隔离环境+工具链；原文件+哈希；可一键还原快照 | 工具全部能启动；快照能还原 | 目标带毒，弄脏主机环境 |
| 1 | 认目标 | 先拍张身份证：格式、架构、壳、联不联网 | 目标画像一页纸；选定的工具清单 | 五项都填上了；工具按类型选定 | 类型认错，后面全白干 |
| 2 | 静态画图 | 不用运行，先把谁调用谁画成地图 | 函数调用图；核心函数清单；关键字符串位置 | 核心函数已标出；每条边有交叉引用 | 函数成千上万，没头绪 |
| 3 | 动态抓数 | 让它跑起来，抓真实的输入输出 | 断点位置表；输入输出样本集 | 样本能稳定复现；和静态图对得上 | 目标检测调试器，直接退出 |
| 4 | 抓核心算法 | 盯住判断的岔路口，两边都看清楚 | 算法伪代码；判断条件的两边取值 | 伪代码能讲通每一步；和动态抓到的一致 | 代码被混淆，看着就晕 |
| 5 | 还原数据结构 | 字段、偏移、常量，一个个认出来 | 结构体字段表；常量表位置；全局变量清单 | 每个字段都有偏移；动态读到的值对得上 | 结构体没有符号名，靠猜 |
| 6 | 还原协议 | 请求、签名、回包，一条条还原 | 协议文档；本地替身服务 | 替身能骗过客户端；断网照样跑得通 | 流量加了密，抓到也看不懂 |
| 7 | 写复刻件 | 用干净代码从头写，不依赖原程序 | 复刻件第一版；模块对照清单 | 能独立启动运行；不引用原程序任何文件 | 只写主路径，漏掉分支 |
| 8 | 差分验收 | 同样输入比输出，全部一致才算成 | 差分报告；边界用例集 | 差异条数为零；边界用例全覆盖 | 时间戳、随机数没固定 |

段节奏：**认（0–1）→ 挖（2–6）→ 对（7–8）**。口诀：**认得准、挖得深、对得上**。

上方每个"交付物"都要落成文件、每个"过关标准"都要给证据（命令回显/截图/日志），不允许"我觉得懂了"。

---

## 2. 第 1 步：目标分型路由（类型认对 = 用对工具）

先判定，再选工具。**分型错了后面全是白干。** 判定结果写进 `01_profile/profile.md`，并在此表里选出你的分支：

| 类型 | 判定信号（命中即归类） | 第 2 步（静态） | 第 3 步（动态） | 第 4–6 步重点 |
|---|---|---|---|---|
| 原生 PE（Windows） | `MZ`/`PE32+`，无托管导入；`strings` 见 MSVC 字样 | IDA / Ghidra / radare2 + xref | x64dbg / WinDbg（ScyllaHide 反调试） | cmp/jcc 判据、struct 偏移、winhttp/ws2_32 网络调用 |
| 原生 ELF（Linux） | `\x7fELF`，ELF 头 ehsize/机器类型 | Ghidra / r2 / Cutter | gdb/lldb、ltrace/strace、Frida | 同上，看 libc/socket/ioctl |
| .NET / CLR | 导入 `mscoree`、`BSJB`；`dnSpy`/`ILSpy` 直接看 IL | ILSpy/dnSpy/de4dot | dnSpy 调试、Frida hook JIT | C# 逻辑通常近乎明文，重点是混淆器（ConfuserEx）还原 |
| JVM | class/JAR 魔数 `CAFEBABE` | CFR / FernFlower / jadx 的 jar 模式 | jdwp 远程调试、Arthas | 去混淆（StringFog/Allatori） |
| Android APK | zip 里 `AndroidManifest.xml`+`classes*.dex` | jadx / apktool / androguard | adb + Frida + objection | Java 层直接读；native 走 ARM 分支；SSL pinning 绕过 |
| iOS IPA | `Payload/*.app` + Mach-O | class-dump / Ghidra | Frida / Objection | Objective-C 符号很全；Swift 看 demangle |
| Electron / Web / SPA | `app.asar`、`resources/*.js`、DevTools 可用 | asar 解包 / 浏览器 devtools / source map | Chrome devtools / mitmproxy | JS 去混淆（obfuscator.io）；接口即协议 |
| 游戏（Unity / Unreal） | `UnityPlayer.dll`、`il2cpp`、`.pak`/`.pak` 或 `GameAssembly.dll` | il2cppdumper / AssetStudio / FModel / UAssetAPI | Cheat Engine / Frida / x64dbg | il2cpp metadata 还原符号；Unreal 看 UObject 反射 |
| 协议服务 / Web 后端 | 目标是一个 URL/端口/域名 | Swagger / 路由表 / JS bundle | 抓包（mitmproxy / Yakit / tcpdump） | 第 6 步为主战场：端点/签名/回包/鉴权 |
| 固件 / IoT | `binwalk` 认出 squashfs/UBI/uImage | binwalk -e / unsquashfs / Ghidra | QEMU 用户态 / 真机 UART / adb | 布局是「文件系统+Web服务」就按协议分支做 |
| 脚本打包 | PyInstaller `MEI`、`PYZ`；Go 的 `runtime.main`；Node `pkg` | pyinstxtractor / GoReSym / asar | 直接运行 + hook | 还原到源码级；Python 反编译 pyc |

**五项身份证（第 1 步就是填这五项）**
1. **格式**：PE32+ x64 / ELF64 / Mach-O / DEX / APK / 其它
2. **架构**：x86 / x64 / ARM / ARM64 / 字节码
3. **语言/运行时**：MSVC、GCC、Go、Rust、.NET、Java、Swift、Node、Python、Lua…
4. **壳**：区段名（`.vmp`/`.upx`/`.themida`）、熵值异常（>7.0 多为压缩/加密）、DIE/ExeInfoPE 判定
5. **联不联网**：导入表（`winhttp`/`wininet`/`ws2_32`/`socket`/`curl`）+ 字符串里的 URL/域名/端口/IP

判定工具：
- Windows：Detect It Easy（diec）、ExeInfoPE、PE-bear、`dumpbin /headers`、strings（Sysinternals）、FLOSS。
- Linux：`file`、`readelf -h`、`readelf -S`、`strings -a`、`rabin2 -I`。
- 壳处理：UPX 直接 `upx -d`；VMProtect/Themida 走 dump+修复 IAT（Scylla/x64dbg+Scylla），**脱壳后用第 1 步重新确认一次**，壳没脱净不进入第 2 步。

过关自检：五项都有值（穷尽证据）、工具按类型选定了（写明工具名）。卡点：类型认错（当无壳其实有壳、当原生其实是 .NET、当 APK 其实核心在 native）。

---

## 3. 九步 SOP（每步：动作 → 命令 → 交付物 → 过关 → 卡点对策）

### 第 0 步 · 准备环境
动作：
```powershell
# Windows（PowerShell）
New-Item -ItemType Directory -Force -Path replica-<target>\00_setup
Get-FileHash -Algorithm SHA256 .\target.exe | Tee-Object replica-<target>\00_setup\target.sha256
Copy-Item .\target.exe replica-<target>\00_setup\target.orig.exe
```
```bash
# Linux
mkdir -p replica-<target>/00_setup && sha256sum target > replica-<target>/00_setup/target.sha256
cp target replica-<target>/00_setup/target.orig
```
- 装齐四类工具：反汇编（IDA/Ghidra/radare2/Cutter）、调试（x64dbg/WinDbg/gdb/lldb）、抓包（mitmproxy/Fiddler/Wireshark/Yakit）、反编译（dnSpy/ILSpy/CFR/jadx）。
- 隔离：专用目录/虚拟机/容器；Windows 上先在快照 `clean-before` 后再跑可疑目标。
- 备份：原件另存一份只读；哈希贴在 `00_setup/`。
交付物：`env.md`（工具清单+版本）、`target.sha256`、快照记录、原件副本。
过关：工具能启动；快照能一键还原。卡点：目标带毒→隔离不到位，先隔离再继续。

### 第 1 步 · 认目标
```
$ die target.exe            # 或 diec / ExeInfoPE
>> 格式: PE32+ x64
>> 编译: MSVC (C/C++)
>> .NET / Java: 无
>> 壳: 无 (各区段熵值正常)
>> 导入表: winhttp wininet
[+] 工具定: 反汇编 + 调试 + 抓包
```
交付物：`01_profile/profile.md`（一页纸，五项+工具清单+分型结论）。
过关：五项都填上了；工具按类型选定。卡点：类型认错→回到本节开头重新分型，不带着错误结论往下走。

### 第 2 步 · 静态画图
- 锚点三件套：**字符串**（错误提示/URL/常量）→ **xref**（谁引用它）→ **导入表**（联网/文件/加密 API）。
```
strings -a target.exe | grep -i "license\|expired\|http"     # 关键字符串
r2 -A -q -c "afl" target.exe                                  # 全函数表
r2 -q -c "aaa; s <addr>; axt" target.exe                      # 交叉引用
ghidraRun / analyzeHeadless ... -postScript gen_callgraph.py  # 调用图
```
- 从 `main` 往上/往下追调用链，标出 `[核心]` 和 `[联网]` 节点；导出调用图与核心函数清单。
- 针对性技能：`.NET` 用 ILSpy/dnSpy；`JDK` 用 CFR；APK 用 jadx；游戏用 il2cppdumper；Python/Go 打包先还原源码。
交付物：`callgraph.md`（每条边写 xref 地址）、`core_functions.md`、`key_strings.md`。
过关：核心函数已标出；每条边都有交叉引用（有地址）。卡点：函数成千上万→只保留从 main 出发 2 跳内、命中字符串/导入的路径。

### 第 3 步 · 动态抓数
```
# x64dbg / WinDbg
bp <core_addr>                     ; 核心函数下断
; 寄存器里就是输入输出：x64 下 rcx=第一参数, rdx=第二参数, eax/rax=返回值
```
```
# gdb
break *<addr>
commands
  silent
  printf "in=%s len=%d\n", $rcx, $rdx
  continue
end
run
```
```
# Frida（Android/桌面/Electron 通用骨架）
frida -U -f <pkg> -l hook.js --no-pause
# hook.js: Interceptor.attach(Module.findBaseAddress("libx.so").add(0x1234), {
#   onEnter(a){ this.in = a[0].readUtf8String() },
#   onLeave(r){ console.log(this.in, r) } })
```
- 批量记录**每一次 输入 → 输出**，攒成样本集（至少 20 条覆盖正常+异常，越多越好，后面差分要用）。
- 需要联网就同时挂代理抓包（mitmproxy/Fiddler/tcpdump），HAR/流量存 `03_dynamic/`。
- 反调试对策（按命中顺序）：ScyllaHide/TitanHide 隐藏调试器 → patch `PEB.BeingDebugged`/`NtGlobalFlag`/堆标志 → 绕 `NtQueryInformationProcess` → 处理时间差/`rdtsc` → hook 调试相关 API → Frida 侧跑（`frida-trace`/stalker）。
交付物：`breakpoints.md`（地址+参数含义+抓到的值）、`samples.jsonl`（每行 `{input, output, note}`）、`traffic/`。
过关：样本能稳定复现（同输入同输出）；断点位置与静态图对得上。卡点：目标检测调试器→先解决反调试，别在断不下时硬猜。

### 第 4 步 · 抓核心算法
- 盯**判断的岔路口**（`cmp`/`test`/`jcc`/`switch` 跳转表），把两边取值都写下来。
- 把汇编翻成**能讲通每一步**的伪代码，再逐行和动态值核对。判断"是校验还是加密"：`strlen`+常量比较 = 校验；出现密钥/替代表/移位 = 加密；出现日期/序号运算 = 序列号。
- 混淆兜底：去控制流平坦化（OLLVM 分派器）、去花指令（找 `jmp` 跨过垃圾字节）、符号推导（把寄存器值跑一遍代数化简）；实在不行就用动态值反推公式。
交付物：`04_algo/pseudo.md`（伪代码 + `[核心判断]` 两边的取值 + `[关键常量]`）。
过关：伪代码每一步都能讲通、且和动态抓到的值一致；把该伪代码手算一遍能复现样本。卡点：混淆→只解"算术/判断"这类核心，别陷入逐行翻译。

### 第 5 步 · 还原数据结构
- 逐字段列表：**偏移 / 大小 / 类型 / 名字(推测)**；把常量表整表导出（`.rdata` 或资源）。
```
struct LicenseCtx {
  +0x00  char   key[20]
  +0x14  int    hwid_hash
  +0x18  dword  expire_ts
  +0x1C  byte   flags
};
const TABLE[256]  @ .rdata:0x14000C000
```
- 动态验证：读内存（x64dbg/CE/Frida `Memory.readUtf8String`）确认偏移上确实是对应的值；字段无符号名时靠值语义反推（它长得像时间戳就是 `expire_ts`）。
- 对齐/填充：注意 `#pragma pack`、结构体内 padding、大小端、对齐到 4/8。
交付物：`05_struct/structs.md`（偏移表+每条动态读数）、`const_table.bin/.md`、`globals.md`。
过关：每个字段都有偏移；动态读到的值对得上。卡点：无符号名靠猜→用值域/语义反推，并标 `[待验证]`。

### 第 6 步 · 还原协议
- 挂代理抓包（mitmproxy/Yakit/Fiddler）→ 拿到请求/回包 → 还原：**method + path + 请求字段 + 签名算法 + 回包字段 + 错误码**。
- 写**本地替身服务**（mock），把域名指到 `127.0.0.1`（hosts 或代理规则）；断网也能跑 = 过关。
参考样例（视频示例）：
```
POST /api/verify
{ key, hwid, ts, sign }
sign = md5(key + hwid + ts + SALT)
<- 200  { ok:true, expire:1735689600 }
[>] 写本地替身: 域名指到 127.0.0.1
[1] 断网也能反复分析
```
- 加密流量：先定位加密/解密点（hook TLS write/read、Frida 拦截、证书 pinning 绕过）→ 再还原明文格式；别在密文上硬猜。
交付物：`06_protocol/protocol.md`、`mock_server.py`（可参考 `references/mock_server_template.py`）。
过关：替身能骗过客户端（客户端认为合法响应）、断网状态照样跑通。卡点：加了密→第 4 步先解算法再回第 6 步。

### 第 7 步 · 写复刻件
- **用干净代码从头写，不依赖原程序任何文件**（不允许子进程调原 exe、不允许要求原 DLL 在场）。
- 语言选择：先用 Python 做可验证版本（快、好调、好差分），性能/分发需要再移植到 Rust/Go/C#/C++；移植后差分要**重跑一遍**。
- 模块对照清单：每个核心函数/原函数地址 ↔ 复刻模块/函数名 ↔ 状态。
- 边写边对：写完一块就喂同样输入和原版比，别攒到最后。
- 移植语义注意：`int` 溢出（如 C 的 `hash = hash*31 + key[i]` 在 Python 要 `& 0xFFFFFFFF`）、字符串编码（UTF-8/GBK/UTF-16）、大小端、浮点精度、未定义行为（依赖编译器结果就实测对齐当前原版行为）、并发时序。
视频示例：
```python
def verify(key: str) -> bool:
    if len(key) != 16:   # 长度
        return False
    h = 0
    for c in key:
        h = (h * 31 + ord(c)) & 0xFFFFFFFF
    return h == 0x4F2A
```
交付物：`07_clone/` 源码 + `module_map.md`（原函数↔复刻函数↔状态）。
过关：能独立启动运行；`grep` 证据确认不引用原程序文件（如无 `subprocess` 调原程序、无 `ctypes` 加载原 DLL）。卡点：只写主路径→拿第 3 步样本集逐个回归，缺的分支补上。

### 第 8 步 · 差分验收
- 同一批输入分别喂给**原版**和**复刻件**，逐条比输出；差异必须为 **0**。
- 边界用例集：空值、长度边界（15/16/17…）、超大数、负数、重复输入、非法字符、Unicode、正确值、并发/顺序。
- 双跑前先**固定时间戳与随机数**（注入 mock 时钟/固定种子/替换随机源），否则输出永远对不上。
- 用 `references/diff_harness.py` 跑：`python diff_harness.py --oracle "target.exe {input}" --clone "python clone.py {input}" --cases cases.jsonl --report out`。它做归一化（时间戳/地址/UUID）、退出码比对、边界生成、markdown 报告。
- 差异分类：输出不同 / 错误码不同 / 仅格式不同 / 时序不同。修到 0 差异。
交付物：`08_diff/cases.jsonl`、`boundary_cases.jsonl`、`diff_report.md`（差异为 0 的正式报告）、`harness 使用命令`。
过关：差异条数为零 + 边界用例全覆盖。卡点：时间戳/随机数没固定→先解决确定性再比对。

---

## 4. "吃透"判定（DoD 分级自检）

| 级 | 判据（达到即可宣称） |
|---|---|
| L1 画像 | 五项身份证全有值 + 分型 + 工具链选定 |
| L2 地图 | 核心函数↔字符串↔导入三向能对上；调用图每条边有 xref |
| L3 复现 | ≥20 条真实样本稳定复现；断点表与静态对得上 |
| L4 算法 | 伪代码可手算复现样本；核心判断两边取值都写明 |
| L5 布局 | 每字段偏移+动态值对得上；常量表整表导出 |
| L6 协议 | 替身服务生效；断网跑得通；签名算法可算 |
| L7 复刻 | 独立运行、不依赖原程序任何文件 |
| L8 一致 | 5000 条 + 边界用例差异=0；时间/随机已固定 |

交付话术必须带证据（命令回显/截图/日志路径）；**没到 L8 不许说"复刻完成"**，只能说"到第 N 步"。达不到就如实标出卡在哪一步、卡点是什么、下一步该做什么。

## 5. 四个最常见的坑（视频尾段 + 对策）

| 坑 | 症状 | 对策 |
|---|---|---|
| 壳没脱净就分析 | 看到的是壳不是它；熵值高/区段名怪 | 第 1 步查壳，脱壳后**重新做第 1 步** |
| 防调试没处理 | 断不下、拿到假数据 | 第 3 步先过反调试（ScyllaHide/PEB patch/hook） |
| 只测正常路径 | 边界一碰就崩 | 第 8 步强制边界用例集 |
| 漏了时间/随机数 | 对不上还查不出原因 | 差分前固定时钟与随机种子 |

## 6. 反模式（任何一条出现 = 判失败，回头重做）
- 跳步（第 0/1 步没做就 analyzer 开跑；第 4 步没定就写复刻件）
- 交付物只在脑子里（没落盘、没回显证据）
- 用猜测填表且不标 `[待验证]`
- 把原程序当子进程/DLL 调用冒充复刻件
- 用例只写正常路径就宣布差异=0
- 只拿 1-2 条用例就收工
- 差分前不固定时间/随机

## 7. 与 AI 编程协作（把交付物喂给 AI，不让 AI 猜）

每一步的产物都可以直接作为"已核验的输入"交给 AI 生成下一步产物：
- 第 2/4 步的函数地图 + 伪代码 → 让 AI 生成复刻件（Python/Rust/Go）
- 第 5 步字段表 → 让 AI 生成 dataclass/struct + pack/unpack
- 第 6 步协议文档 → 让 AI 生成 mock 服务 / 请求签名函数
- 第 8 步差异报告 → 让 AI 补边界用例和缺失分支

每步的可用提示词见 `references/prompts.md`（含"禁止猜测；缺字段标[待验证]"约定）。交付报告模板见 `references/report_template.md`；九步作业卡（可打印/勾选）见 `references/checklist.md`；工具命令速查见 `references/toolbox.md`。

---

## 8. 快速流程（小工具 / 简单目标，30–60 分钟版）

打分表裁掉无用步骤，但**不许跳过 0/1/8**：
1. 备份 + 哈希（第 0 步 30 秒版）。
2. `file`/DIE 五项 + 分型（第 1 步）。
3. 一把 `strings`+xref 找到核心（第 2 步）。
4. 动态跑 10 条样本（第 3 步）。
5. 写伪代码 + 字段（第 4–5 步合并）。
6. 需要联网才做第 6 步。
7. Python 复刻（第 7 步）。
8. 差分至少 100 条 + 边界（第 8 步）→ 0 差异才交付。

大软件（游戏、大型客户端、多服务后端）走完整九步；每一步的"过关"是硬门禁，不达标不推进。

---

## 9. 例子：一个"卡密校验"软件的九步落地顺序
0 快照+哈希 → 1 五项（PE32+ x64、MSVC、无壳、导入 winhttp/wininet=会联网）→ 2 strings 找 `license expired`→xref 到 `sub_14001A2B0[核心]`，`WinHttpSendRequest`→`sub_14001B840[联网]`，画调用图 → 3 x64dbg 在核心函数下断，输入 `"ABCD-1234-5678"`，单步看到 `cmp eax,0x4F2A`，hook 记录输入→输出攒样本 → 4 伪代码 `len==16; hash=hash*31+key[i]; hash==0x4F2A`，两边取值（16 和 0x4F2A）→ 5 结构体 `key[20]@0x00, hwid_hash@0x14, expire_ts@0x18, flags@0x1C`，常量表 `TABLE[256]@.rdata:0x14000C000`，动态读数核对 → 6 抓包 `POST /api/verify {key,hwid,ts,sign}`，`sign=md5(key+hwid+ts+SALT)`，回 `{ok,expire}`，写本地替身 127.0.0.1，断网可跑 → 7 Python `verify()`（`&0xFFFFFFFF` 补溢出），独立运行 → 8 差分：同一批用例喂原版与复刻版，加边界（空、超长、负数、重复、正确卡密），差异=0 → L8 交付。
