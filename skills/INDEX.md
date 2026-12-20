# 技能库索引

本目录收录 46 个 Skill：`game-cheat` + 14 个逆向 + 31 个渗透 / 基础设施。
排序依据：在 AI Agent 逆向与渗透任务中的触发频率、工具链通用性、与执行契约的互补性。

## 逆向工程（14 个）

| Skill | 高频原因 |
|---|---|
| `android-app-pentesting` | APK 静态/动态分析首选，覆盖 jadx、apktool、Frida、SSL Pinning |
| `ctf-reverse` | 通用二进制逆向中枢，Ghidra/IDA/GDB/Frida、多语言字节码 |
| `apk-license-patch` | APK 卡密去除、smali 改法、回编重签 |
| `app-server-crypto-reverse` | App↔服务端密文、硬编码密钥、AEAD 帧还原 |
| `binary-exploitation-methodology` | 栈/堆/格式化字符串漏洞与保护机制绕过 |
| `binary-exploitation-tools` | pwntools/ROPgadget/one_gadget/GDB 工具速查 |
| `licensed-client-crack` | 登录/订阅/授权客户端破解，分层定位决策树 |
| `malware-analysis-methodology` | 恶意样本静态/动态分析与 IOC 提取 |
| `firmware-analysis` | 固件解包、binwalk、QEMU 模拟、IoT 评估 |
| `software-replica` | 九步流水线复刻任意软件，差分验收 |
| `ctf-malware` | 混淆脚本、C2 流量、YARA、Shellcode 分析 |
| `wechat-miniprogram-pentesting` | 小程序解包、云开发、接口越权 |
| `ios-pentesting` | IPA 静态分析、Frida/Objection、Keychain、越狱检测 |
| `server-command-hijack` | 服务端下发指令接管、协议还原、opcode 表 |

## 渗透测试 / 基础设施（31 个）

| Skill | 高频原因 |
|---|---|
| `nuclei-scan` | 模板化漏洞扫描，Nday/1day 主力检测 |
| `ffuf-fuzz` | 目录、参数、虚拟主机、POST 数据 Fuzz |
| `sql-injection-methodology` | SQLi 全链路，登录/搜索/查询必备 |
| `xss-methodology` | 反射/存储/DOM XSS，低成本高危 |
| `ssrf-methodology` | URL 拉取、云元数据、内网探测 |
| `jwt-attack-methodology` | alg:none、弱密钥、Claims 篡改、kid 注入 |
| `api-fuzz` | REST/GraphQL API 语义化 Fuzz |
| `idor-methodology` | 越权与未授权访问，高频业务逻辑漏洞 |
| `file-upload-methodology` | 上传绕过、图片马、解析漏洞 |
| `deserialization-methodology` | Java/PHP/Python 反序列化 RCE |
| `hydra-brute` | 在线协议爆破经典工具 |
| `hashcat-crack` | 离线哈希 GPU 破解 |
| `nmap-scan` | 端口扫描与服务版本识别 |
| `naabu-portscan` | 高速端口发现，nmap 前置 |
| `fscan-scan` | 内网综合扫描、弱口令、POC、后利用 |
| `lateral-movement` | Impacket、PtH、PsExec、WMI、Kerberos |
| `red-team-assessment` | 红队评估全流程编排，从侦察到报告 |
| `report-generate` | 正式报告结构、CVSS、漏洞描述与修复建议 |
| `post-exploit-linux` | Linux 提权、凭据收集、横向准备 |
| `post-exploit-windows` | Windows 后渗透、UAC、凭据提取 |
| `recon-full` | 子域→端口→指纹→POC 全流程 |
| `subfinder-recon` | 被动子域名枚举 |
| `httpx-probe` | HTTP 存活探测、技术栈识别 |
| `katana-crawl` | 爬虫与 JS 端点发现 |
| `sqlmap-advanced` | SQL 注入自动化利用 |
| `dalfox-xss` | XSS 自动化扫描与 WAF 绕过 |
| `graphql-methodology` | Introspection、注入、权限绕过、嵌套 DoS |
| `waf-bypass-methodology` | 编码、分块、HTTP 方法切换、代理池 |
| `business-logic-attack` | 支付、订单、优惠券、验证码流程缺陷 |
| `browser-xterm-interaction` | 浏览器内嵌终端交互，CTF 靶场、Cloud Shell |
| `ai-infrastructure-attack` | Jupyter/MLflow/Ray/Gradio/Ollama 未授权与 RCE |

## 触发器技能（1 个）

| Skill | Trigger |
|---|---|
| `game-cheat` | `外挂 / 辅助 / 透视 / 自瞄 / 内存修改 / 注入 / aimbot / esp / wallhack` |

## 安装

`scripts/install.ps1` 会把本目录下所有含 `SKILL.md` 的子目录复制到 `~/.codex/skills/`，Codex 桌面端下次新建聊天即可加载。

手动安装单个技能：

```powershell
Copy-Item -Recurse "skills\nuclei-scan" "$env:USERPROFILE\.codex\skills\nuclei-scan" -Force
```

## Trigger 使用

每个 Skill 的 `description` 里含 `Trigger:` 字段。Agent 运行时按用户消息匹配：

- ASCII 词：词边界 + 忽略大小写
- 中文词：忽略大小写子串
- `@skill-id`：显式加载

命中后加载 `SKILL.md` 全文及其 `references/`、`scripts/`。
