# 工具命令速查（Toolbox）

> 按「第 0/1/2/3/4/5/6/7/8 步」顺序排。Windows 用 PowerShell，Linux 用 bash。

## 0 准备
```powershell
# Windows
Get-FileHash -Algorithm SHA256 .\target.exe
Copy-Item .\target.exe .\target.orig.exe
# 快照：VMware/Hyper-V 打 clean-before；或无 VM 用 git init + 初始提交
```
```bash
# Linux
sha256sum target.exe; cp target.exe target.orig.exe
```

## 1 认目标
```bash
file target.exe
readelf -h target; readelf -S target | head -40
rabin2 -I target
strings -a -n 6 target | head -200
# Windows GUI: Detect It Easy (diec/ExeInfoPE)、PE-bear、dumpbin /headers target.exe
```
壳/打包判断：
```bash
upx -d packed.exe -o unpacked.exe              # UPX
python pyinstxtractor.py target.exe            # PyInstaller MEI
python -c "import zipfile;print(zipfile.ZipFile('app.asar').namelist()[:10])"  # 实际用 npx asar extract
npx asar extract app.asar app_extracted
# Go: GoReSym -p target ; Rust: strings 看 panic 路径 ; .NET: ILSpy/dnSpy 直接开
```
.NET/JVM/APK：
```
ILSpy / dnSpy / de4dot（去 ConfuserEx）
CFR / FernFlower / procyon（jar）
jadx -d out app.apk ; apktool d app.apk ; adb + frida（见第3步）
```

## 2 静态画图
```bash
r2 -A -q -c "afl" target              # 函数表
r2 -q -c "aaa; iz~http; axt @ <addr>" target   # 字符串 xref
r2 -q -c "iE" target                   # 导入表
ghidra: analyzeHeadless <proj> -import target -postScript callgraph.py
# IDA: Alt+T 切换文本、X 看 xref、Ctrl+F 找字符串、Shift+F12 字符串窗口
```

## 3 动态抓数
```text
x64dbg：
  Ctrl+G 跳到地址 → F2 下断 → F9 运行 → 看 RCX/RDX/RAX（x64: rcx= arg1, rdx= arg2）
  插件 ScyllaHide 反反调试
WinDbg：bp <addr>; g; r; dd <addr>
gdb：  b *<addr>; commands; silent; printf "rcx=%p rdx=%ld\n",$rcx,$rdx; continue; end; c
lldb： b <addr>; r; register read rcx rdx rax
Frida：frida -U -f <pkg> -l hook.js --no-pause
  Interceptor.attach(ptr(0x...), {onEnter(a){this.in=a[0].readUtf8String()}, onLeave(r){console.log(this.in,r)}})
抓包：mitmproxy（mitmweb）+ 安装 CA；Wireshark/tcpdump -i any -w cap.pcap host <ip>
Procmon（Windows 文件/注册表）、API Monitor（Win32 API 调用）
Cheat Engine：找值 → 找访问 → 反推偏移
```

## 4 核心算法
```text
文本对照：伪代码逐行 → 用 samples 手算验证
去混淆：IDA/Ghidra 插件（如 OLLVM deobfuscator）、unflatten、simple-builtin
反汇编 tips：cmp eax, imm; jz；test；switch 跳转表（jmp [rax*8+off]）
```

## 5 数据结构
```text
IDA：右键 结构体 → Local Types 定义 struct（或用 Ghidra 结构体编辑器）
x64dbg：dump 窗口看内存布局；Cheat Engine structure dissect
常量表：.rdata / .data 区段 dump（r2: px 256 @ <addr>）
导出：使用 r2 "px" 或 python 读文件偏移（file offset = VA - ImageBase - SectionVA + SectionRawOffset 视 PE 而定）
```

## 6 协议
```bash
mitmweb -p 8080   # 手机/客户端设置代理 + 安装证书
curl -v http://127.0.0.1:<port>/api/verify -d '{"key":"..."}'
# 本地替身：python references/mock_server_template.py
# hosts（管理员）：127.0.0.1 api.example.com
```

## 7 复刻件
```bash
python clone.py < input.json    # 或 argparse
# 自测：只跑复刻，不调原程序（grep subprocess/ctypes/Path("target.exe")）
```

## 8 差分
```bash
python references/diff_harness.py --oracle "target.exe {input}" --clone "python clone.py {input}" \
       --cases cases.jsonl --report 08_diff --report-md 08_diff/diff_report.md --gen-boundary --seed 1337
# 归一化规则用 --mask 传正则（时间戳/地址）
```
示例 `cases.jsonl`（每行一个 JSON）：
```json
{"id":"c001","input":{"key":"ABCD-1234-5678"}}
{"id":"c002","input":{"key":""}}
```
oracle/clone 命令中的 `{input}` 会被替换为用例 input 的 JSON 字符串；若程序读 stdin，用 `--stdin`（见脚本帮助）。
