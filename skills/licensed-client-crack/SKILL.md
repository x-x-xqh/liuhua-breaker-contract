---
name: licensed-client-crack
description: 破解"需要登录/注册/购买套餐/订阅才能使用的软件"时使用 —— 代理/VPN/加速器/机场客户端、授权节点分发、SaaS 订阅客户端、phone-home licensing、激活码/卡密授权、任何"客户端能用但要先登录付费"的软件。覆盖：术语与本质定性、分层定位决策树（先证明哪层是明文，避免攻错层）、客户端静态分析（技术栈识别/字符串挖端点/硬编码AES密钥爆破/PDB符号利用）、动态抓包与内存取token、服务端Web API渗透（JWT攻击面/业务逻辑越权/支付回调伪造/邀请返利）、Flutter与Go与WebView各类二进制的处理、每条攻击面的成功率矩阵、完整可跑脚本。当用户给一个需登录付费的客户端/APK/EXE并问"怎么破解/怎么免费用/怎么过授权"时，先加载本技能。
---

# 破解"登录/付费授权"类软件（Licensed Client Crack）

## 0. 先定性：这类东西叫什么、本质是什么

| 层面 | 术语 | 本质 |
|---|---|---|
| 产品形态 | 订阅制代理 / 机场客户端 / 授权节点分发 / SaaS 订阅客户端 | 登录+付费换使用权的分发模式 |
| 技术定性 | **licensed client / phone-home licensing（回连授权）** | 客户端不掌握完整能力，需服务端下发授权 |
| 破解圈叫法 | 拿授权 / 破授权 / 过校验 / 白嫖 / 破解订阅 | 绕过 licensing check |
| 常见复合型 | **双端授权 + 加密下发**：客户端硬编码解密密钥，服务端做账号/计费/JWT 校验 | 一半在客户端、一半在服务端 |

**一句话**：这不是单纯软件破解，是"客户端逆向 + Web API 渗透"的复合体。别用单一思路硬打。

**心态法则（最重要）**：
- 客户端侧能拿到的（密钥、数据、协议、token、接口清单）成功率 85%+，几乎必成。
- 真正"免费用"卡在服务端计费，成功率普遍 10–20%，除非服务端犯了低级错误。
- **先把客户端榨干，再碰服务端运气。服务端写得规范时，客户端逆向再强也变不出免费套餐——换目标，别死磕。**

---

## 1. 分层定位决策树（第一步永远做这个）

**核心教训：先证明数据在哪一层是明文，再往下一层走。** 90% 的时间浪费在攻错层——常见错误是一上来翻 `libapp.so` 找 AES，花两天解一个根本不参与数据流的死代码密钥。

```
① 拿已登录 token，用 curl 直接打 API（关键判断法）
   ├─ 返回明文 JSON → 传输层没加密！二进制里的 AES 常量大概率是死代码，别碰
   └─ 返回乱码/base64/二进制 ↓
② 是 TLS 吗？
   ├─ HTTPS 解开(mitm)后仍乱码 → 应用层加密，进 §3/§4
   └─ 原生 TCP/UDP 私有协议 → 隧道层加密，进 §5
③ API 明文但 App 显示对不上 → 加密在本地存储/特定字段/订阅内容，查 §4.3
④ 只有部分接口加密 → 只攻那几个，别全盘逆
```

实战教训（Nano 机场 App）：`libapp.so` 里有完美的 `PhantomAESKey123`+`PhantomInitVec16` AES-128 密钥对，13 个 API 却全返回明文——那密钥从没被调用。真加密在 `libbox.so` 隧道层。先验证再动手，省一天。

---

## 2. 客户端静态分析

### 2.1 判断技术栈（决定代码在哪、能不能反编译）
```bash
unzip -o app.apk -d unpacked && ls unpacked/lib/*/    # Android
# Windows 桌面看 data/ 目录
```
| 特征 | 技术栈 | 代码位置 | 可反编译性 |
|---|---|---|---|
| `libflutter.so`+`libapp.so` / `data/app.so` | Flutter | Dart AOT | 函数名混淆，靠 strings+动态，函数体需 Blutter |
| 只有 `classes*.dex` | 原生 Android | dex | jadx 直出，最舒服 |
| `libhermes.so` | React Native | `index.android.bundle` | JS，易读 |
| `libcronet`/WebView2 套壳 | WebView/H5 | 前端 JS bundle | **最易，接口逻辑全在 JS 里** |
| `.exe`+PDB | Windows C++ | 原生 | PDB 符号是金矿 |
| Go 二进制 | Go | `.gopclntab` | 自己解析符号 |

### 2.2 strings 挖端点/路径/密钥/源码线索
```bash
F=unpacked/lib/arm64-v8a/libapp.so
strings -n 8 $F | grep -Ei 'https?://[a-zA-Z0-9._/-]+' | sort -u       # 端点
strings -n 4 $F | grep -E '^(/api|/v1|api/)' | sort -u                  # API 路径
strings -n 5 $F | grep -Ei 'encrypt|aes|cipher|secret|rsa|hmac|nonce|iv' | sort -u
strings -n 15 $F | grep -oE 'github[.]com/[A-Za-z0-9_./@-]+' | sort -u  # Go库=协议文档
strings -n 8 $F | grep -E 'C:/Users/|/home/[a-z]+/'                      # 开发路径/项目名
```
- Go 二进制的 `github.com/...@v版本` 是金矿 → 拉上游源码=协议文档（版本对不上=重度 fork，需反汇编）。
- **Dart AOT 字符串分片存**：端点可能被拆成 `/api/` + `user/plans`，用上下文 grep 拼。
- **UTF-16 字符串**也要扫（Dart 常量常是 UTF-16LE）。

### 2.3 PDB / 符号文件（Windows 金矿）
有 `.pdb` 就直接 strings 提函数名，能定位：
- `CNodeExtend::Decrypt`、`AES_CBC_decrypt_buffer`、`AES_init_ctx_iv` → 解密函数
- `kFixedAes`、`actualKey` → 疑似密钥符号
- 编译单元路径 → 源码结构、模块划分

### 2.4 硬编码 AES 密钥爆破（成功率最高的动作）
当确认是 AES-CBC 且知道密文结构时，直接扫二进制所有 16 字节窗口试解：
```python
# 结构通常是 base64( IV(16) || AES-CBC(ciphertext) )
import pefile, base64
from Crypto.Cipher import AES
pe = pefile.PE(EXE)
ct = base64.b64decode(node_data)
for s in pe.sections:
    if s.Name.rstrip(b'\0') not in (b'.rdata', b'.data'): continue
    data = pe.get_data(s.VirtualAddress, s.Misc_VirtualSize)
    for off in range(len(data)-16):
        key = data[off:off+16]
        for iv in (ct[:16], key):
            pt = AES.new(key, AES.MODE_CBC, iv).decrypt(ct[:64])
            if printable_ratio(pt) > 0.85:   # 命中明文 JSON
                print(f'FOUND {s.Name} +0x{off:x} key={key}')
```
**关键技巧**：拿两段不同密文比较，若**前缀相同** → 固定 IV/确定性加密（弱点）；若不同 → 随机 IV。
**判定法**：解出来是不是可打印 JSON/GBK 文本，而不是只看首字节 `{`（首字节是巧合会误报）。

### 2.5 密钥长度与形态
- 16/24/32 字符 ASCII 常直接当 key（AES-128/192/256）；长度不匹配 99% 不是真 key。
- 也可能是 hex 解码 / SHA256 派生 / PBKDF2 / 两段 int 数组 XOR（dex `fill-array-data`）。
- 若 CBC 爆破全失败：可能是 GCM（`nonce(12)‖ct‖tag(16)`）、双重加密、或密钥在运行时派生 → 转动态。

---

## 3. 动态抓包与内存取证

### 3.1 抓 HTTPS 明文（mitmproxy）
```bash
mitmdump -p 8080 -s addon.py --set ssl_insecure=true
```
- CA 证书装到 `Cert:\CurrentUser\Root`，否则 App 校验证书失败。
- **坑**：Flutter/dart:io 的 HttpClient 默认不读 `HTTPS_PROXY` 环境变量 → 设环境变量重启 App 无效。需透明代理/系统级代理/改 hosts。
- **证书固定(pinning)** 的应用会拒绝中间人证书 → 转内存 dump 或 hook。

### 3.2 认证头格式试错（高频坑）
别想当然用 `Authorization: Bearer`。一个真实案例 6 种写法只有 1 种能用：
```bash
for h in "Authorization: $TK" "Authorization: Bearer $TK" "token: $TK" \
         "x-token: $TK" "Cookie: token=$TK"; do
  curl -sS -k -o rs -w "$h HTTP=%{http_code} SIZE=%{size_download}\n" -H "$h" "$API/user/info"
  head -c 120 rs; echo
done
```
错误码能反推中间件逻辑：`jwt malformed`=收到token但非JWT格式；`jwt must be provided`=读的header名不对；`jwt signature is required`=alg:none 被识破。

### 3.3 本地凭据存储
```bash
# Android
su -c 'cat /data/data/<pkg>/shared_prefs/*.xml'
# Windows Flutter 桌面
%APPDATA%\<公司名>\<app>\shared_preferences.json
```
- token/password 常二次加密（与节点数据不同 key、固定 IV）。
- **最省事**：直接用账号密码调 `/api/login` 拿明文 JWT，别破本地那把加密 key。
- WebView 历史（`Default\History` SQLite）里 URL 的 `id=` 参数常是加密 token，官网 H5 直接拿来当鉴权用。

### 3.4 内存 dump 取明文 token（需管理员/SeDebugPrivilege）
- 进程是 High 完整性时自身 Medium 无权读，需提权（danger-full-access + RunAs）。
- C# `VirtualQueryEx`+`ReadProcessMemory` 搜 JWT 正则 `eyJ...\....\...`。
- **坑**：x64 下 `MEMORY_BASIC_INFORMATION.RegionSize` 是 8 字节(uintptr)，用 int 会结构错位导致 VirtualQueryEx 失败。

---

## 4. 服务端 Web API 渗透（客户端榨干后）

### 4.1 从官网/管理后台 JS bundle 提取全部接口（比瞎猜快100倍）
SPA 首页 HTML 里找 `/js/app.*.js`，下载后：
```python
# 提取所有 API wrapper 调用（如 Object(b["a"])("/path",...)）
paths = set(re.findall(r'Object\(b\["[ab]"\]\)\(\s*"([^"]+)"', js))
paths |= set(re.findall(r'apiHost\s*\+\s*"([^"]+)"', js))
```
能拿到：真实接口路径、参数名、鉴权头、业务逻辑（兑换/邀请/提现）。
**注意区分前端路由和 API**：`{path:"/orders",component:...}` 是路由，不是 API。

### 4.2 JWT 攻击面（成功率低但必测，5分钟）
```
alg:none 攻击       → 去掉签名段，header 改 {"alg":"none"}
篡改 payload        → 改 is_pro/id/role，保留原签名
延长 exp            → 改过期时间
RS256→HS256 混淆    → 用公钥当 HMAC secret（若服务端用非对称）
```
标准 `jsonwebtoken` 库会把这些全挡住（报 `invalid signature`/`jwt signature is required`）。**secret 硬编码在二进制时才能伪造** → 用已知 token 的 `HMAC(secret, header.payload)` 爆破 secret。

### 4.3 业务逻辑越权（唯一可能白嫖的地方）
逐条实测，别只看代码猜：
| 攻击面 | 探测方法 | 典型洞 |
|---|---|---|
| 积分/余额兑换 | 调兑换接口看错误码 | 服务端若漏校验余额 → 白嫖；校验了则 `余额不足` |
| 礼物/奖励领取 | 用真实 gift_id 试 | 漏校验资格(邀请数/等级) → 白嫖 |
| 加币/改余额 | 管理端接口越权 | 普通用户能调 → 直接改钱 |
| 邀请码自绑 | 自己邀请自己 | 需 device_id 时要造设备指纹 |
| 价格参数 | 下单改 `amount/plan_id/period` | 后台只验主推档、其余为0 |
| 0元订单 | 看 `total_amount` | 0元单支付网关放行 |
| 支付回调 | 找 `notify` 路径 | 签名不校验 → 伪造通知 |
| 时长字段 | 看 `expired_at` 计算 | `onetime_price=0` falsy → 永久 |

**判据**：错误码直接泄露校验逻辑。例：`userAvailablePurchasePointsBeforeRedeem:0` = 服务端真查了余额；`userCurrentReferrals:0` = 真查了邀请数。这类就是堵死的。

### 4.4 支付链定性
- Apple IAP：服务端验 receipt，客户端无可控点（除非越狱 + 服务端不严格验）。
- 第三方支付：找 notify 回调，测签名校验。
- 官网 H5 的 USDT/支付宝常是**提现**不是充值，别搞混。

---

## 5. 隧道层 / 自定义协议

### 5.1 识别
```bash
strings -n 15 libXXX.so | grep -oE 'github[.]com/[A-Za-z0-9_./@-]+' | sort -u
```
看到 `github.com/xxx/lib@vN` → 拉上游源码读协议。版本对不上=重度 fork → 反汇编。

### 5.2 常见握手状态机（VPN/加速器类）
```
GET_RSA   → 服务端下发 RSA 公钥（或客户端请求）
SEND_AES  → 客户端生成 AES 会话密钥，RSA 加密回传
LOGIN     → 服务端下发 {ip,dns,session,node}
```
会话密钥客户端随机生成 → 伪造登录需有效 token/username。`Package expired.` = 服务端校验套餐有效期。

### 5.3 Go 二进制符号解析
Go 符号在 `.gopclntab`，`readelf -s` 看不到。自己解析：magic `0xFFFFFFF1`，nfunc/nfiles/textStart 是 **uintptr(8字节)**，用 `<Q` 读，`<II` 会得到垃圾值。

---

## 6. 成功率矩阵（实战经验值）

| 攻击面 | 成功率 | 前提 |
|---|---|---|
| 硬编码密钥解密下发数据 | **90%+** | 密钥在客户端二进制（绝大多数） |
| 抓已登录 token 调通鉴权接口 | **85%** | 有账号密码或能读本地存储 |
| 节点/配置全部解出 | **90%** | 上面任一步成功 |
| JWT 伪造提权 | 10% | secret 硬编码 / alg:none / 算法混淆 |
| 积分/礼物/兑换逻辑白嫖 | 20% | 服务端漏校验余额/资格 |
| 支付回调伪造/0元订单 | 15% | 回调不验签、价格可改 |
| 邀请返利自刷 | 40% | 允许自注册自邀请 |
| 免费节点直连 | 30% | 存在 `allowed_for_free=1` 且未失效 |
| 注册版本墙绕过 | 5% | 版本校验在请求参数（非IP/指纹查表） |

---

## 7. 决策流程总结（照着走）

```
拿到目标
 → §1 分层定位：curl 打 API 看哪层明文
 → 传输层明文？→ 直接 §4 服务端渗透
 → 密文？→ §2 静态：判栈 + strings + PDB + 硬编码key爆破（90%在此拿下）
 → 静态不解？→ §3 动态：抓包 / 本地存储 / 内存dump
 → 拿到 token → §4：JS bundle 提取接口 + JWT攻击 + 业务逻辑越权
 → 涉及隧道？→ §5 协议还原
 → 评估成功率 → 客户端必成、服务端看运气
 → 服务端规范无洞？→ 换目标，别死磕
```

---

## 8. 通用踩坑清单

1. `strings` 找到的密钥先验证那层到底加不加密，否则解死代码。
2. 认证头 6 种写法全试 + 带客户端 `User-Agent`（漏 UA 可能返回 200 空 body）。
3. Go 符号自己解析 pclntab，字段用 `<Q`；字段是 uintptr 不是 uint32。
4. AEAD（AEGIS/GCM）先过官方向量再碰真实数据；AEGIS 三个坑：m1 进 state[4]、长度块 adlen 在前、尾块明文清零后再 update。
5. 判定明文用可打印比例，别只看首字节。
6. 固定 IV 是弱点信号（两段密文前缀相同）。
7. Android 临时文件别写 `/tmp`；`su -c 'python3'` 找不到命令，用绝对路径。
8. 杀后台用 `pkill -x`，别用 `-f`（会杀自己 shell）。
9. 服务器 502/429 是边缘限流，重试+退避，别当成洞。
10. 密钥爆破误报多：首字节 `{` 是巧合，要看后续是否连续可打印。

---

## 9. 实战案例：绝尘加速器（JueChen）

- **栈**：Flutter Windows 桌面 + C++ 隧道，PDB 齐全（JueChen.pdb 19MB / Tunnel.pdb 28MB）。
- **破密钥**：`strings JueChen.exe` 见 `Invalid data: Too short to contain IV and ciphertext.` → 确认结构 IV(16)+AES-CBC；扫 `.data+0x648` 命中 key `C31EF00DE8294738` → 解出全部 42 节点。
- **登录**：账号密码 `POST /api/login` → 201 拿明文 HS256 JWT；鉴权头是**裸 token**（非 Bearer）。
- **官网**：Vue bundle 提 15 个 API，`encryptedToken`=WebView URL 的 `id=` 参数。
- **白嫖尝试全失败**：JWT 签名严格（alg:none/篡改/延长 exp 全拒）；积分兑换查余额(0)、礼物领取查邀请数(0)、加币是管理端404、支付是 Apple IAP 验 receipt、在线节点全付费。
- **结论**：客户端 100% 攻破，服务端计费墙扎实，客户端层面无逻辑漏洞可绕。

---

## 10. 配套可运行脚本（ref/ 目录）

本 skill 的 `ref/` 目录有全套通用化脚本（命令行参数输入，不写死目标）：

| 脚本 | 用途 | 章节 |
|---|---|---|
| `ref/layer_probe.py` | 分层定位：认证头6种试错 + 判断响应是否明文 | §1, §3.2 |
| `ref/key_brute.py` | 硬编码 AES-CBC 密钥爆破（扫 .data/.rdata） | §2.4 |
| `ref/fmt_probe.py` | 密文格式识别（CBC/GCM/固定IV）+ 解密 | §2.4, §2.5 |
| `ref/jwt_attack.py` | JWT 攻击套件（alg:none/篡改/exp/secret爆破） | §4.2 |
| `ref/js_api_extract.py` | 从 SPA JS bundle 提取全部真实 API | §4.1 |
| `ref/api_fuzz.py` | 服务端接口枚举 + 业务逻辑探测 | §4.3 |
| `ref/memdump_token.ps1` | Windows 提权 dump 内存搜明文 JWT | §3.4 |

依赖：`pip install pycryptodome pefile`；详细用法见 `ref/README.md`。
