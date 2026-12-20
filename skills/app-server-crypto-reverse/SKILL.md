---
name: app-server-crypto-reverse
description: 逆向 App 与服务端之间的加密数据时使用 —— 破解服务器端加密数据、抓包看到密文不知如何解、订阅/接口内容加密、客户端隧道加密（自定义私有协议）、Flutter/Dart AOT 或 Go 二进制里的加密逻辑、找到硬编码 AES/ChaCha/AEGIS 密钥、还原 AEAD 帧格式、破解 APK 内自定义加密资源容器（.xfg/.bin/.dat 等私有后缀）与 dex 字符串池加密。含分层定位决策树、Go pclntab 符号解析、AEGIS-128L 三个致命实现坑、API 认证格式试错法、容器+字符串池共用一把 AEAD 密钥的通用打法、完整可跑代码。当用户给了一个 APK/IPA/二进制并问"这东西的加密怎么破"时，先加载本技能。
---

# 破解 App ↔ 服务端加密数据

## 0. 一句话结论

**先说清加密在哪一层，再动手。90% 的时间浪费在攻错了层。**

绝大多数人一上来就翻 `libapp.so` 找 `AES`，然后花两天去解一个根本不参与数据流的死代码密钥。
正确顺序是：**先证明数据在哪一层是明文，再往下一层走。**

---

## 1. 分层定位决策树（先做这个）

抓一次真实流量，逐层判断：

```
① 抓包看 HTTP 响应体
   ├─ 明文 JSON ────────────────→ 传输层没加密，别在这儿浪费时间
   │                              （直接看 App 内部还有没有别的处理）
   └─ 乱码 / base64 / 二进制
       └→ ② 是 TLS 吗？
           ├─ 是（HTTPS 解开后仍乱码）→ 应用层加密，进 §3
           └─ 不是（原生 TCP/UDP 自定义协议）→ 隧道层，进 §4

③ API 返回明文，但 App 显示的数据对不上
   └→ 加密在本地存储 / 特定字段 / 订阅内容里，进 §3.3
```

**关键判断法**：拿 App 已登录的 token，用 curl 直接把 API 打一遍。

- 如果返回明文 → **传输层没加密**。此时 `libapp.so` 里的 AES 常量大概率是死代码。
- 如果只有部分接口加密 → 只攻那几个。

实战案例（Nano 机场 App）：`libapp.so` 里明明有 `PhaNtomAESKey123` + `PhantomInitVec16`
这对完美的 AES-128 key/IV，API 却全部返回明文 JSON。逐接口验证 13 个之后确认——
**那个密钥根本没被调用过**。真正的加密在 `libbox.so` 的自定义隧道层。

---

## 2. 静态分析

### 2.1 先判断技术栈

```bash
unzip -o app.apk -d unpacked
ls unpacked/lib/*/
```

| 特征 | 技术栈 | 代码在哪 |
|---|---|---|
| `libflutter.so` + `libapp.so` | Flutter | `libapp.so`（Dart AOT） |
| 只有 `classes*.dex` | 原生 Java/Kotlin | dex，jadx 直出 |
| `libhermes.so` | React Native | `index.android.bundle` |
| `libmonochrome.so` / `libcronet` | WebView 套壳 | 前端 JS |

### 2.2 提取端点与常量

```bash
F=unpacked/lib/arm64-v8a/libapp.so

# 端点
strings -n 8 $F | grep -Ei 'https?://[a-zA-Z0-9._/-]+' | sort -u

# API 路径
strings -n 4 $F | grep -E '^(/api|/v1|api/)' | sort -u

# 加密关键词
strings -n 5 $F | grep -Ei 'encrypt|decrypt|aes|cipher|secretkey|rsa|hmac|nonce|iv' | sort -u

# 作者代号 / 开发路径（经常泄露项目结构）
strings -n 8 $F | grep -E 'file:///|C:/Users/|/home/[a-z]+/'

# 第三方库路径（Go 二进制特有，信息量极大）
strings -n 15 $F | grep -oE 'github[.]com/[A-Za-z0-9_./@-]+' | sort -u
```

**Go 二进制的 `github.com/...` 路径是金矿**——直接告诉你是哪个开源库、什么版本。
拿到上游源码就等于拿到了协议文档。

### 2.3 验证常量是否真被使用

找到疑似密钥别急着写解密器，先确认调用关系：

```bash
# 1. 看这个字符串在文件里的偏移
grep -abo 'YOUR_KEY_CANDIDATE' $F

# 2. 检查周围是否有 Dart 对象头
python3 -c "
d=open('$F','rb').read()
o=0xOFFSET
print('前16字节:', d[o-16:o].hex())
print('字符串  :', d[o:o+40])
"

# 3. 确认密钥长度是否匹配算法要求
printf 'YOUR_KEY' | wc -c   # AES-128=16, AES-256=32, AEGIS-128L=16
```

**长度不匹配的密钥 99% 不是真密钥**，或者需要先做 hex 解码 / 哈希派生。

### 2.4 Flutter/Dart AOT 的局限

Dart AOT 编译后是混淆的（类名如 `_HI@63411118`），没有符号表可读。
能做的是：

- ✅ 提取全部字符串常量（`strings`）
- ✅ 定位密钥、端点、UI 文案
- ❌ 直接反编译函数体（需要 Blutter 等专门工具，且要 x86 环境）
- ❌ 静态确认调用关系

**所以 Flutter 应用必须动态验证**（§3）。

---

## 3. 动态验证

### 3.1 API 认证格式试错（高频坑）

不要假设是 `Authorization: Bearer <token>`。一个真实案例里 6 种写法只有 1 种能用：

| Header | 结果 |
|---|---|
| `Authorization: Bearer <token>` | ❌ 403 |
| **`Authorization: <token>`（裸）** | ✅ 200 |
| `Authorization: bearer <token>` | ❌ |
| `token: <token>` | ❌ |
| `Cookie: token=<token>` | ❌ |

**还要试 User-Agent**。同一案例里不带 `User-Agent: Dart/3.x (dart:io)` 时，
服务器返回 `200` + 空 body（`Content-Type: application/octet-stream`），
看起来像"接口正常但没数据"，实际是 UA 校验没过。

```bash
for h in "Authorization: $TK" "Authorization: Bearer $TK" "Authorization: bearer $TK" \
         "token: $TK" "x-token: $TK" "Cookie: token=$TK"; do
  printf "%-40s " "$h"
  curl -sS -m 12 -k -o rs.tmp -w "HTTP=%{http_code} SIZE=%{size_download} " \
       -H "Accept: application/json" -H "User-Agent: Dart/3.x (dart:io)" -H "$h" "$API/user/info"
  head -c 120 rs.tmp; echo
done
```

⚠️ 别把临时文件写 `/tmp`——Android 上普通应用写不了。

### 3.2 token 从哪来

```bash
# Android
su -c 'cat /data/data/<pkg>/shared_prefs/*.xml'
su -c 'find /data/data/<pkg> -name "*.xml" -o -name "*.json" -o -name "*.db"'
```

Flutter 应用通常在 `FlutterSharedPreferences.xml`，key 前缀 `flutter.`。

### 3.3 确认加密是否在本地存储

```bash
su -c 'cat /data/data/<pkg>/shared_prefs/FlutterSharedPreferences.xml' | python3 -c "
import sys,re
s=sys.stdin.read()
for m in re.finditer(r'<string name=\"([^\"]+)\">(.*?)</string>', s, re.S):
    v=m.group(2)
    kind = 'JSON' if v.lstrip()[:1] in '{[' else ('base64?' if re.fullmatch(r'[A-Za-z0-9+/=]+', v[:200] or '') else 'text')
    print(f'{m.group(1):40s} len={len(v):6d} {kind}')
"
```

如果配置/节点数据是明文躺在 prefs 里 → **本地没加密，别在这儿查了**。

### 3.4 内存取证（App 运行时）

```bash
PID=$(su -c 'pidof <pkg>')
PY=/data/data/com.termux/files/usr/bin/python3

su -c "$PY memdump.py $PID 'YOUR_KEY' 'subscribe_url' 'http_response_marker'"
```

能确认：密钥是否加载、明文响应是否在内存、配置结构。

⚠️ root 下 `python3` 要用绝对路径，`su -c 'python3'` 会找不到。

### 3.5 抓订阅/配置文件

有些接口按 `User-Agent` 返回不同格式：

```bash
# 同一个订阅 URL，不同 UA 结果完全不同
curl -H "User-Agent: Dart/3.x (dart:io)"   "<url>"   # → 500 或加密
curl -H "User-Agent: sing-box/1.10"        "<url>"   # → 标准配置
curl -H "User-Agent: clash/1.18"           "<url>"   # → clash 格式
```

---

## 4. 隧道层 / 自定义协议

### 4.1 识别自定义库

```bash
strings -n 15 unpacked/lib/*/libXXX.so \
  | grep -oE 'github[.]com/[A-Za-z0-9_./@-]+' | sort -u
```

看到 `github.com/<someone>/<lib>@v<version>` → 去 GitHub 找上游。

**分支情况处理**：
- 上游 = 实际使用的库 → 直接读源码，协议就是文档
- 上游已大幅 fork 修改（版本号对不上 tag）→ 必须反汇编本地函数

判断方法：`curl https://api.github.com/repos/<owner>/<repo>/tags` 看有没有对应版本。

### 4.2 Go 二进制符号解析（关键技能）

Go 的函数符号在 `.gopclntab` 里，`readelf -s` 看不到。自己解析：

```python
import struct
d = open('lib.so','rb').read()

# 1. 找 pclntab：magic 0xFFFFFFF1，ptrSize==8，minLC==4
#    注意有大量误报，必须校验 nfunc 在合理区间
i = 0; pat = struct.pack('<I', 0xFFFFFFF1)
while True:
    i = d.find(pat, i)
    if i < 0: break
    if d[i+7] == 8 and d[i+6] == 4:
        nfunc = struct.unpack_from('<Q', d, i+8)[0]
        if 1000 < nfunc < 300000:
            off = i; break
    i += 1

# 2. 头字段（Go 1.20+，64 位，全部是 uintptr = 8 字节）
nfunc      = struct.unpack_from('<Q', d, off+8)[0]
fnameOff   = struct.unpack_from('<Q', d, off+32)[0]
pclnOff    = struct.unpack_from('<Q', d, off+64)[0]

# 3. 遍历 functab：每项 8 字节 (entryoff u32, funcoff u32)
functab = off + pclnOff
names   = off + fnameOff
for k in range(nfunc):
    entryoff, funcoff = struct.unpack_from('<II', d, functab + k*8)
    nameoff = struct.unpack_from('<i', d, functab + funcoff + 4)[0]
    s = names + nameoff
    e = d.find(b'\x00', s, s+300)
    print(hex(entryoff), d[s:e].decode('latin1'))
```

⚠️ **坑**：`nfunc` / `nfiles` / `textStart` 等是 **uintptr（8 字节）**，不是 uint32。
用 `<II` 读会得到垃圾值。

### 4.3 地址换算与反汇编

```bash
readelf -SW lib.so | grep -E '\.text|\.rodata'
# 例：[13] .text  PROGBITS  VAddr=0x99cc40  Off=0x998c40  Size=0x180e2a0

S=$((0x99cc40 + 0xENTRY_OFF))
E=$((0x99cc40 + 0xENTRY_OFF_END))
objdump -d --start-address=$S --stop-address=$E lib.so
```

### 4.4 从汇编里读协议参数

| 指令 | 含义 |
|---|---|
| `cmp x1, #0x10` | 长度校验（16=128bit 密钥/nonce） |
| `movk`/`mov` 拼立即数 | 字符串比较（可还原算法名） |
| `ldaddal` / `ldaxr`+`stlxr` | 原子计数器（nonce 生成） |
| `rev` | 字节序反转（通常是转大端做 nonce） |
| `add x2, x3, #0x20` | 输出长度 = 输入 + 32（16 nonce + 16 tag） |
| `str`/`ldp`+`stp` 复制 16 字节 | nonce 前置到帧头 |

**示例解读**（从真实样本还原）：

```asm
add  x2, x1, #0x38     ; 结构体偏移 0x38 是计数器
ldaddal x6, x7, [x2]   ; 原子自增
add  x7, x7, x6
rev  x6, x7            ; 转大端
str  x6, [x0]          ; 写入 nonce 前 8 字节
add  x2, x3, #0x20     ; 输出 = 明文 + 32
```
→ **nonce = BE64(计数器) || 0x00×8，帧 = nonce(16) + ciphertext + tag(16)**

### 4.5 还原算法名

汇编里比较字符串常量的模式：`mov` + 多个 `movk` 拼 8 字节立即数。

```asm
mov  x6, #0x6561            ; 'ae'
movk x6, #0x6967, lsl #16   ; 'gi'
movk x6, #0x2d73, lsl #32   ; 's-'
movk x6, #0x3231, lsl #48   ; '12'
cmp  x5, x6
ldrh w5, [x0, #8]
mov  x6, #0x6c38            ; '8l'  → 合起来 "aegis-128l"
```

---

## 5. AEAD 算法实现（高频踩坑）

### 5.1 AEGIS-128L 三个致命坑

如果要实现 AEGIS（`aegis-128l` / `128x2` / `128x4`），这三条错一个就全废：

**坑 1：消息块进哪个寄存器**

```c
// ❌ 容易写成
state[0] ^= m0;  state[1] ^= m1;

// ✅ 实际（libaegis 的 softaes 实现）
softaes_aegis_rotate8_x1(state);   // state[i] = AESRound(state[i-1]) ^ state[i]
state[0] ^= m0;
state[4] ^= m1;                     // ★ m1 进 state[4]，不是 state[1]
```

**坑 2：mac 的长度块字节序**

```c
tmp = AES_BLOCK_LOAD_64x2(mlen << 3, adlen << 3);
// softaes_block_load64x2(a,b) → { b_lo, b_hi, a_lo, a_hi }
// 内存布局：adlen<<3 (8B LE) || mlen<<3 (8B LE)   ★ adlen 在前
```

**坑 3：尾块状态推进（最隐蔽）**

```c
// aegis128l_declast()
memcpy(pad, src, len);
decrypt → pad 里是明文
memset(pad + len, 0, ...);        // ★ 明文超长部分清零
aegis128l_update(state, LOAD(pad), LOAD(pad+16));   // ★ 用清零后的数据推进
```

不做第 3 步，尾块之后所有块的 tag 全部错位。

### 5.2 用官方向量验证

**永远先过测试向量，再碰真实数据。**

AEGIS-128L（RFC draft-irtf-cfrg-aegis-aead）：

```
key   = 10010000000000000000000000000000
nonce = 10000200000000000000000000000000
pt    = 00000000000000000000000000000000
ct    = c1c0e58bd913006feba00f4b3cc3594e
tag   = abe0ece80c24868a226a35d16bdae37a
```

AES-128-CBC（NIST SP800-38A F.2.1）：

```
key = 2b7e151628aed2a6abf7158809cf4f3c
iv  = 000102030405060708090a0b0c0d0e0f
ct  = 7649abac8119b246cee98e9b12e9197d
pt  = 6bc1bee22e409f96e93d7e117393172a
```

AES-128 单块（NIST FIPS-197）：

```
key = 000102030405060708090a0b0c0d0e0f
pt  = 00112233445566778899aabbccddeeff
ct  = 69c4e0d86a7b0430d8cdb78070b4c55a
```

### 5.3 AESRound 的正确顺序

AEGIS 里的 AESRound **不含 AddRoundKey**，顺序是：

```
AESRound(x) = MixColumns(ShiftRows(SubBytes(x)))
```

如果试了几种排列都不对，去读上游 `aegisXXX_common.h`，不要靠猜。

### 5.4 密钥来源的几种可能

```python
# 1. 直接 ASCII 当字节（最常见，长度必须正好）
key = b"PhantomAESKey123"          # 16 字节

# 2. hex 解码
key = bytes.fromhex("BEC607908F1C14FA")   # → 8 字节，不够 AEGIS 的 16

# 3. 哈希派生
key = hashlib.sha256(secret).digest()[:16]

# 4. 拼接 / 补零
key = (secret + "0"*16)[:16]
```

**判断法**：配置字符串正好 16/24/32 字符 → 大概率是 1（直接当字节）。

---

## 6. 服务端漏洞（若目标是免费使用）

加密破了之后，往往发现真正的门在计费逻辑。常见面：

| 面 | 探测方法 | 典型洞 |
|---|---|---|
| 价格参数 | 下单时改 `period` / `plan_id` / `amount` | 后台只给主推周期定价，其余为 0 |
| 0 元订单 | 下单后看 `total_amount` | 0 元订单支付网关直接放行 `type:-1` |
| 时长字段 | 看 `expired_at` 如何计算 | `onetime_price` 置 0 = 永久（falsy 判断） |
| 支付回调 | 找 notify 路径 | 签名不校验 |
| 优惠券 | 试 giftcard 格式 | 可叠加 |
| 限流位置 | 源码或行为分析 | 节点只认 uuid，限流在面板每分钟检查 |

**关键：先看源码再动手。** 目标若是开源面板（v2board / xboard / 各类 fork），
直接拉 GitHub 看 `getAvailableUsers`、`CheckTrafficExceeded`、`OrderService`，
比自己瞎试快 100 倍。

```bash
# 先拿价格矩阵，找所有 0 值周期
curl -H "Authorization: $TK" "$API/user/plan/fetch" | python3 -c "
import json,sys
periods=['month_price','quarter_price','half_year_price','year_price',
         'two_year_price','three_year_price','onetime_price','reset_price']
for p in json.load(sys.stdin)['data']:
    print(p['name'], p['transfer_enable'], {k:p.get(k) for k in periods if p.get(k)==0})
"
```

---

## 7. 踩坑清单（每次都要过一遍）

| # | 坑 | 后果 | 规避 |
|---|---|---|---|
| 1 | 直接信 `strings` 找到的密钥 | 解一个死代码 | 先用 curl 打 API 验证那层是否加密 |
| 2 | `Authorization: Bearer` 想当然 | 403 | 6 种 header 全试一遍 |
| 3 | 忘了带 `User-Agent` | 200 空 body，误判"没数据" | 模拟客户端 UA |
| 4 | Go 符号用 `readelf -s` | 找不到 | 自己解析 `.gopclntab` |
| 5 | pclntab 字段用 `<II` 读 | nfunc 变垃圾值 | uintptr 是 8 字节，用 `<Q` |
| 6 | AEGIS 的 m1 进 state[1] | 密文全错 | m1 进 state[4] |
| 7 | AEGIS 尾块不清零 | tag 全错位 | `memset(pad+len, 0, ...)` 后再 update |
| 8 | 靠猜 AESRound 顺序 | 白忙 | 读上游 C 源码 |
| 9 | `u`/`d` 从错的接口读 | 一直显示 0，以为没计量 | 试 `/user/info` 和 `/user/getSubscribe` |
| 10 | `pkill -f mihomo_bin` | **杀掉自己的 bash**（命令行含同串） | 用 `pkill -x mihomo` |
| 11 | 进程后台跑一结束就没了 | 监控不生效 | `setsid` 或持久终端 |
| 12 | 节点导出用 JSON 内联 YAML | 部分客户端不认 | `yaml.dump(default_flow_style=False)` |
| 13 | 临时文件写 `/tmp` | Android 上 Permission denied | 写当前目录 |
| 14 | `su -c 'python3'` | 找不到命令 | 用 termux python 绝对路径 |
| 15 | 抓订阅用错 UA | 500 或拿到别的格式 | 试 Dart / sing-box / clash 三种 UA |

---

## 8. 交付检查清单

破完之后，交付物应该包含：

- [ ] **加密层清单**：哪层加密、哪层明文（表格）
- [ ] **密钥与算法**：算法名、密钥、nonce/IV 生成方式、帧格式
- [ ] **可运行解密器**：过官方向量，带自检命令
- [ ] **协议文档**：帧结构图、字段含义
- [ ] **复现步骤**：从抓包到解密的完整命令
- [ ] **踩坑记录**：自己踩过的，别人就不用再踩
- [ ] **验证证据**：官方向量输出、真实数据解密结果

---

## 9. 参考实现

`ref/` 目录下是可运行代码：

| 文件 | 说明 |
|---|---|
| `ref/aegis128l.py` | AEGIS-128L 纯 Python，过 RFC 官方向量，全长度往返通过 |
| `ref/gwst_decrypt.py` | gwst 隧道帧解密器（自定义 AEAD 协议范例） |
| `ref/pcln.py` | Go pclntab 符号解析器 |
| `ref/memdump.py` | Android 进程内存取证脚本 |

直接复制到项目里用，不用重写。

---

## 10. 实战案例速记

**Nano 机场 App（com.nanocloud）**

- 表面：`libapp.so` 里有 `PhantomAESKey123` + `PhantomInitVec16` → 疑似 AES-128-CBC
- 实测：13 个 API 全明文，本地存储全明文 → **该密钥是死代码**
- 真相：`libbox.so` 里 fork 了 `github.com/Nanocloub/gwst`，用 AEGIS-128L
  - 密钥 `BEC607908F1C14FA`（16 ASCII 字符直接当字节）
  - 帧 `nonce(16) + ct + tag(16)`，nonce = `BE64(原子计数器) || 0x00×8`
  - AAD 为空，tag 16 字节
- 计费：节点只认 uuid（同步字段只有 `id/uuid/speed_limit/device_limit`），
  限流在面板 `check:traffic-exceeded` 每分钟检查 `u+d >= transfer_enable` 后推 remove

**教训**：如果不先验证"哪一层是明文"，会在那个假的 AES 密钥上耗掉一整天。

---

## 11. 容器化资源 + 字符串池共用一把密钥（第二种典型形态）

当 APK 里出现大量**体积不小、后缀统一**的私有资源（`.xfg` / `.bin` / `.dat`），且 `classes.dex` 里有成片 base64 样式的"垃圾串"时，八成是这套结构：**资源容器与字符串池共用同一把 AEAD 密钥**。破一把，开两把锁。

### 11.1 识别信号

| 信号 | 含义 |
|---|---|
| 资源文件头是自定义 3~4 字节幻数 + 高熵（>7.9） | AEAD 容器，`strings` 里 `.xfg` 后缀出现在某个 `openAsset` 方法里 |
| dex 中大量长 base64 串、且能 4 整除 | 字符串池密文（`Base64(nonce‖ct‖tag)`） |
| `ThreadLocal<Cipher>` + `AES/GCM/NoPadding` + `GCMParameterSpec(128, buf, off, 12)` | 统一解密入口，通常 `static`，被容器与字符串池共用 |
| 两段 `int[N]` 常量 `fill-array-data` 做 XOR | 密钥拆分存放，`strings` 永远看不到真密钥 |

### 11.2 定位三步（不用 jadx 也能做完）

1. **全量扫 `const-string`**：把字符串池索引与指令输出对齐，直接文本匹配资源后缀（如 `".xfg"`）→ 命中 `openAsset` 包装方法。
2. **顺着包装方法读字节码**：容器分支（幻数校验 + 版本字节）和解密核心通常就在同一个类的 `a/c/d` 三个方法里；版本字节往往决定外层压缩（GZIP / XZ / LZ4）。
3. **取常量数组**：`fill-array-data-payload` 的 `get_output()` 是 "repr + `|` + 转义 hex" 混合体，用 `|` 右侧 `re.findall(r'\\x([0-9a-fA-F]{2})')` 提字节，别用 `literal_eval`（会被续行符炸）。

### 11.3 容器典型布局

```
magic(3) ‖ ver(1) ‖ nonce(12) ‖ ciphertext ‖ tag(16)      # ver 决定 GZIP/XZ/LZ4
```

解密后不要急着手工 `gunzip`：先看 ver 分支里 new 的是哪个流类——有的项目把 XZ 塞进 ver=2，按 GZIP 全解会误判"解密失败"（其实已经解开了，只是外壳不同）。

### 11.4 验证判据

- **GCM 的 tag 就是验证器**：认证失败直接抛 `InvalidTag`，不存在"解出乱码"的模糊态；成功条数/总数本身就是证据。
- 两轮独立实现（脚本 vs 手工）产物 SHA-256 一致，才算脱敏、可交付。
- 字符串池成功率的正常区间：>95%（失败的那几条通常是恰好符合 base64 形态的普通常量）。

### 11.5 实战案例：XF 启动器 5.0.6（`com.xf.launcher`）

- 容器 `XFA` + ver(1=GZIP,2=XZ) + `AES-256-GCM`，`nonce` 每文件随机、AAD 空。
- 密钥由 `Loc2;->a` 里两段 `int[32]` XOR 得：`71aea803…1a31a79564`（AES-256）。
- 同一把密钥经 `Lyv1;->apply` 解 base64 字符串池：**10974/11051 条解开**，明文含全部 UI 文案、Compose 源码映射、shell 片段与 API 端点。
- 12/12 个 `.xfg` 解开：8.57 MB 自解压安装器（shell 存根 + `tail -n +43 "$0"` 载荷）、2.00 MB 游戏清理器、2 个 AArch64 ELF 取证工具、卡密/模块 JSON。
- **收益对比**：`strings` 只找到 `XFA`/`.xfg` 两个名字和一个假 AES 常量；读字节码 30 分钟拿到密钥 + 全部明文资源。
