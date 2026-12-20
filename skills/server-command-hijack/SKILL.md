---
name: server-command-hijack
description: 接管 App 与服务端之间的指令通道时使用 —— 让客户端接收自己写的指令、伪造服务端下发、mock 服务器、hook 指定接口返回值、改包把请求指向本地、绕过证书固定(unpin/SSL pinning/mTLS)、还原指令协议与 opcode 表、找命令分发函数、处理 token/签名/序号重放校验。也适用于解包后判断"这条指令从哪来、怎么喂给客户端"、抓包看到加密指令帧、WebSocket/MQTT/自定义 TCP 下发、推送下发、配置下发。含通道识别决策树、三条接管路径的完整代码、opcode 与帧格式还原法、三项门禁绕过、分天执行顺序。当用户说"破解服务器下发的指令 / 让客户端听我的 / 自己造指令 / 伪造下发"时，先加载本技能。
---

# 接管服务端下发指令通道

## 0. 一句话结论

**先问"指令从哪个通道进来"，再问"我要在哪一层换掉它"。这两件事定错，后面全是白工。**

绝大多数人拿到 APK 就去翻 `libapp.so` 找 `cmd` 字符串，翻两天，结果那条指令是 WebSocket 推的、或者在 `classes.dex` 里一个 30 行的 `switch`。正确顺序：**先抓一次真实会话，确认通道 → 确认明文形态 → 再选路径。**

三条路，按对客户端和服务端的侵入程度排：

| 路径 | 做什么 | 侵入点 | 什么时候用 |
|---|---|---|---|
| **A 假服务端** | 自己当服务器，按原协议返回你的指令 | 网络层（DNS/hosts/代理/改 URL） | 协议能伪造、认证能复用或自算 |
| **B 运行时注入** | hook 解密后/分发前，把数据换成你的 | 客户端进程内 | 签名或加密收得紧；只想验证指令效果 |
| **C 补丁重定向** | 改客户端让它指向你的地址 | 二进制或 URL 构造处 | A 的劫持前提都不成立 |

**先做 B 的 B2（直调分发函数）验证理解，再做 A（假服务端）规模化。** 顺序反了会在认证上耗掉一天。

---

## 1. 第 0 步：通道识别（必做，别跳）

抓一次完整会话，逐个特征对表。

| 通道 | 抓包特征 | 指令藏哪 | 首选路径 |
|---|---|---|---|
| HTTP 轮询 | 固定周期（5s/30s）GET 同一路径 | 响应 JSON 的 `cmd`/`action`/`type` | A |
| WebSocket | `Upgrade: websocket` 后转二进制帧 | 帧 payload | A（自建 WS 服务端） |
| SSE | `text/event-stream` 长连接不断 | `data:` 行 | A |
| MQTT | 1883/8883，有 MQTT CONNECT 包 | topic payload | A（自建 broker） |
| 私有 TCP/UDP | 无 HTTP 头，纯二进制流 | 自定义帧头 | 先还原帧格式（配合 `app-server-crypto-reverse`） |
| 推送 | FCM/厂商通道，`FirebaseMessagingService` | 推送 data 里的字段 | B（改客户端走本地） |
| 配置下发 | 拉一个配置包，指令字段在结构体里 | 配置 JSON/msgpack | A |

### 抓包命令

```bash
# 有 root，全量抓（注意过滤 ssh）
su -c 'tcpdump -i any -s0 -w /sdcard/逆向交付/cap.pcap not port 22'

# 无 root，代理
mitmproxy -p 8888 --set block_global=false

# Flutter/Dart AOT 抓不到 Java hook 时（r0capture 走 libflutter 的 socket）
# python3 r0capture.py -U -f <包名> -p out.pcap
```

### 找那个轮询口

抓下来以后看**重复出现的同一个请求**：

```bash
# 从 pcap 里统计出现次数最多的 HTTP 路径 = 指令轮询口
tshark -r cap.pcap -Y http.request -T fields -e http.host -e http.request.uri \
  | sort | uniq -c | sort -rn | head -20
```

出现 30 次、间隔均匀的那条，就是它。

### 判定明文形态

```bash
TK='<从 shared_prefs 拿的真 token>'
curl -sS -H "Authorization: $TK" -H "User-Agent: <客户端 UA>" \
  "https://api.target.com/v1/command/poll" | head -c 300 | xxd | head -10
```

- 明文 JSON → 传输层没加密，直接造指令，跳 §3。
- 乱码 / 有 `nonce` 前缀 / base64 → 应用层加密，先解（§3.4）。
- HTTP 200 但 body 空 → 十有八九 UA 或签名头没过，不是"没数据"。

---

## 2. 三条路的选型决策

```
能改客户端运行环境（有 root / 能 frida / 能装 Xposed）？
├─ 是 → 先走 B2 直调分发（1 小时验证理解）
│        再走 A 假服务端（规模化验证协议）
└─ 否 → 只能纯静态改包 → 走 C（等长 patch URL）+ A（假服务端）

指令有单独签名（sign/mac 字段）且密钥拿不到？
├─ 是 → A 走不通，走 B（hook 掉 verify 返回 true）
└─ 否 → A 直接做

指令走 WebSocket 且客户端校验证书 pinning？
├─ 是 → 先 A1 unpin，再 A2 自建 WS
└─ 否 → 直接 A2
```

---

## 3. 路径 A：自己当服务器

### 3.1 A1 —— 先过 TLS 这关

```javascript
// 见 ref/hijack.js，可整体加载
// 核心四段：TrustManager 全放行 / CertificatePinner 空实现 / 原生 SSL_get_verify_result / mTLS 客户端证书
```

要点：

- **Java 层**：`javax.net.ssl.X509TrustManager` 注册一个空实现，再 hook `SSLContext.getInstance` 返回它。这一招覆盖 OkHttp、HttpsURLConnection、Retrofit、大部分自封装库。
- **OkHttp 专用**：`okhttp3.CertificatePinner.check` 直接空实现，比改 SSLContext 更精准。
- **原生层**：`SSL_get_verify_result` 返回 0。BoringSSL 静态链接进 `.so` 时，`Module.findExportByName` 拿到的是导出符号，多数能中；拿不到就按 §3.2 的字符串定位法找内部调用点。
- **mTLS（双向认证）**：客户端证书在 `assets/` 或 `res/raw/` 里，`unzip` 出来，`openssl pkcs12 -export` 转 p12，配进 mitmproxy 的 `client_certs`。私钥可能是混淆过的，按 PKCS#12 魔数 `30 82` 搜。

### 3.2 A2 —— 起假服务器

`ref/mock_cmd_server.py` 是完整可跑的，覆盖 HTTP 轮询 + WebSocket 两种，带：

- `seq` 单调计数器（从抓到的真实响应接着往下数）
- 指令队列（`POST /_inject` 塞一条，客户端 ack 后自动清）
- ack 匹配按 `id > seq > cmd > action > type` 任一命中，客户端只回 `{"cmd":"x"}` 也能清
- `ts` 时间戳自动刷新
- `--once` 下发即清。**客户端从不 ack 时必须开**，否则同一条指令每轮都重发，客户端重复执行
- 管理口 `/_inject` / `/_queue` / `/_status` / `/_clear` / `/_envelope` 只允许本机访问
- `Server` 头可伪装（`--server`），不会带 `Python/3.x` 尾巴

跑起来：

```bash
python3 ref/mock_cmd_server.py --port 18080 --seq-start 1001
# 另一头塞指令
curl -sS -X POST http://127.0.0.1:18080/_inject \
  -d '{"cmd":"upgrade","url":"http://127.0.0.1:18080/x.apk","force":1}'
```

**字段名必须从真实响应里照抄，一个字母都别猜。** 猜错的表现是客户端静默丢弃、不报错，很容易误判成"客户端不认我这个服务端"。

第一次上线的最短路径：

```bash
# 1) 从抓包抄一条真实响应，存成 envelope.json，把 list 的位置换成 "{list}"
#    其他字段（code/msg/时间字段…）全部照抄
cat > envelope.json <<'EOF'
{"code":0,"msg":"ok","data":{"seq":"{seq}","ts":"{ts}","list":"{list}"}}
EOF

# 2) 起服务端，--once 先开上（多数客户端不 ack）
python3 ref/mock_cmd_server.py --port 18443 --seq-start 1001 --envelope envelope.json --once -v

# 3) 验服务端本身通不通（不用等客户端）
curl -sS -X POST http://127.0.0.1:18443/_inject -d '{"cmd":"ping"}'
curl -sS -H 'Authorization: real-token' http://127.0.0.1:18443/api/v1/command/poll
```

### 3.3 A3 —— 把客户端指过来

按侵入程度从低到高，哪条能通就用哪条：

```bash
# 1) hosts（要 root）—— 域名写死时最省事
su -c 'echo "10.0.2.2 api.target.com" >> /system/etc/hosts'

# 2) iptables 端口转发 —— 保留真域名，把流量劫到本地
su -c 'iptables -t nat -A OUTPUT -p tcp --dport 443 -d <真服务器IP> \
       -j DNAT --to-destination 127.0.0.1:18443'

# 3) 代理 —— 客户端自己能改代理设置时
#    配合 A1 的 unpin

# 4) 等长 patch URL —— 上面前提都不成立时
#    'https://api.target.com'(22B) → 'http://127.0.0.1:18443'(22B)，一个字节都别差
python3 ref/patch_url.py lib/arm64-v8a/libapp.so \
  'https://api.target.com' 'http://127.0.0.1:18443'
#    假服务端跟着听 18443：python3 ref/mock_cmd_server.py --port 18443
```

⚠️ `iptables` 那条改写目标端口时，本地得监听 443 或做二次转发；`DNAT --to-destination` 不保留原端口，写成 `127.0.0.1:443` 更省事（要 root 才能绑 443）。

### 3.4 A4 —— 指令是密文时

先解，再谈造指令。分层定位走 `app-server-crypto-reverse` 技能，这里只给衔接点：

```bash
# 1. 先确认密文在哪一层（别急着翻 so）
# 2. strings 找密钥候选，长度必须正好 16/24/32
strings -n 8 lib/arm64-v8a/libapp.so | grep -E '^.{16}$|^.{24}$|^.{32}$' | head -40

# 3. 帧格式通常 = nonce(16) + ciphertext + tag(16)，先按这个切
# 4. 用官方向量验证实现，再碰真实数据
```

还原出明文结构后，**假服务端照同样的算法反向加密你的指令**。密钥和 nonce 生成规则必须完全一致，nonce 计数器要和客户端当前值对齐。

---

## 4. 路径 B：运行时注入

**核心思路：在解密之后、业务分发之前，把数据换成你的。** 这条路不走网络，所以 token/签名/重放保护全部绕开。

### 4.1 B1 —— 三个可注入点

按定位难度排，先试点 2。

```javascript
// 点 1：网络库拿到响应体处（OkHttp）
Java.perform(function () {
    var ResponseBody = Java.use('okhttp3.ResponseBody');
    var Builder = Java.use('okhttp3.Response$Builder');
    Builder.body.implementation = function (body) {
        var s = body.string();            // 消费掉原流
        console.log('[resp] ' + s);
        return this.body(body);
    };
});

// 点 2：解密函数返回处（命名枚举）
Java.perform(function () {
    Java.enumerateLoadedClasses({
        onMatch: function (n) {
            if (/decrypt|decode|unpack|parse|handler|dispatch/i.test(n)) console.log('[cls] ' + n);
        },
        onComplete: function () {}
    });
});

// 点 3：原生层加解密落点
var dec = Module.findExportByName(null, 'AES_cbc_encrypt');
if (dec) Interceptor.attach(dec, {
    onLeave: function (ret) { console.log('[aes] ' + hexdump(this.out, { length: 64 })); }
});
```

### 4.2 B2 —— 直调分发函数（最干净，先做这个）

找到 `switch (cmd)` 所在的函数，绕过网络直接喂它：

```javascript
Java.perform(function () {
    var H = Java.use('com.target.net.CommandHandler');
    var Cmd = Java.use('com.target.net.Command');

    var c = Cmd.$new();
    c.cmd.value = 0x10;              // 目标 opcode
    c.seq.value = 9999;
    c.payload.value = '{"x":1}';

    // 注意签名：如果是 static 就用 H.handle(c)
    H.handle.overload('com.target.net.Command').call(H.$new(), c);
});
```

这条路的价值：**一小时内回答"客户端收到这条指令会做什么"**。验证完再去攻 §3 的认证问题，心里有底。

### 4.3 B3 —— 还原 opcode 表

```bash
# 字符串枚举
strings -n 3 lib/arm64-v8a/libapp.so \
  | grep -Ei '^(cmd|action|op|type|msg)[-_]?[a-z0-9_]+$' | sort -u

# 常见结果：heartbeat / report / upgrade / remote_cmd / exec / reboot / lock / wipe
```

把名字对应到数值：找 `switch` 跳转表——`.rodata` 里一段连续的 4/8 字节地址数组，前面紧挨着 `cmp` + 边界检查：

```asm
cmp  w8, #0x0c        ; 上界 → 说明有 12 个 case
b.hi default
adrp x9, jumptab
ldr  w8, [x9, w8, lsl #2]
add  x9, x9, w8
br   x9
```

`jumptab` 的每个 4 字节是相对偏移，加上表基址就是 case 的地址。按顺序数下去就是 `0..11` 对应的处理函数，再从那些函数里反查它引用了哪个字符串常量（那就是 opcode 名）。

Android 上更快的办法：用 frida 在分发函数入口打点，把真实下发的 `cmd` 值全打出来：

```javascript
Java.perform(function () {
    var H = Java.use('com.target.net.CommandHandler');
    H.handle.overload('com.target.net.Command').implementation = function (c) {
        console.log('[cmd] op=' + c.cmd.value + ' payload=' + c.payload.value);
        return this.handle(c);
    };
});
```

**跑一天真实流量，就把 opcode 表摸清了**，比静态反汇编快十倍。

---

## 5. 路径 C：补丁式重定向

改二进制，或 hook URL 构造处。前者不用 root，后者不用重签。

```javascript
// hook java.net.URL 构造 —— 一条覆盖所有接口
Java.perform(function () {
    var U = Java.use('java.net.URL');
    U.$init.overload('java.lang.String').implementation = function (u) {
        if (/api\.target\.com/.test(u)) {
            var nu = u.replace('https://api.target.com', 'http://127.0.0.1:18443');
            console.log('[redirect] ' + nu);
            return this.$init(nu);
        }
        return this.$init(u);
    };
});
```

```bash
# 静态等长 patch（长度必须完全一致，脚本会拒绝并报长度差）
python3 ref/patch_url.py lib/arm64-v8a/libapp.so \
  'https://api.target.com' 'http://127.0.0.1:18443'
# → 22B 对 22B，正好。换成 http://10.0.2.2:18080 只有 21B，会被拒。
# 假服务端：python3 ref/mock_cmd_server.py --port 18443

# 重签
apksigner sign --ks my.keystore --out patched.apk base.apk
```

**等长这一条别妥协**：`libapp.so` 里的字符串是 Dart/Go 对象，长度写在旁边的对象头里，短了会读出脏数据、长了截断，两种都崩。

---

## 6. 三项门禁

指令越敏感，这三道越紧。按顺序处理，别跳。

### 6.1 认证

```bash
# token 位置（Flutter 前缀 flutter.，原生各有各的）
su -c 'cat /data/data/<pkg>/shared_prefs/FlutterSharedPreferences.xml'
su -c 'find /data/data/<pkg> -name "*.xml" -o -name "*.json" -o -name "*.db"'
```

**六种头全试一遍**，别假设 `Bearer`：

| Header 写法 | 命中率 |
|---|---|
| `Authorization: <token>`（裸） | 高 |
| `Authorization: Bearer <token>` | 中 |
| `token: <token>` | 中 |
| `x-token` / `x-auth-token` | 中 |
| `Cookie: token=<token>` | 低 |
| 自定义 `X-Sign` + 时间戳 | 需要自算 |

漏了 `User-Agent` 的典型症状：`200` + 空 body + `Content-Type: application/octet-stream`，看着像接口正常没数据。

### 6.2 序号与重放

响应里的 `seq` / `nonce` / `ts` 必须单调、且和客户端上次发出去的对得上。

```python
# 假服务器必须从真实响应的下一条开始数
SEQ_START = 1001          # ← 抓包里最后一条真实响应的 seq + 1
```

`ts` 要在允许窗口内（通常 ±300s），静态时间戳会被判过期。

### 6.3 指令完整性

有些 App 对指令体单独签名（`sign` / `mac` / `checksum` 字段）。

- 密钥在客户端里 → 自己算，算法通常 `HmacSHA256(body + secret)` 或 `MD5(body + salt)`。
- 密钥拿不到 → hook 掉校验：

```javascript
Java.perform(function () {
    var V = Java.use('com.target.net.SigVerify');
    V.verify.overload('java.lang.String', 'java.lang.String').implementation = function () {
        console.log('[sig] bypassed');
        return true;
    };
});
```

原生层校验的，找 `memcmp`/`strcmp` 的调用点，`Interceptor.replace` 成返回 0。

---

## 7. 分天执行顺序

| 阶段 | 目标 | 判据 |
|---|---|---|
| 第 1 步（2h） | 抓包 + 通道类型 + 明文形态 | 能说清"指令从哪进来、是不是明文" |
| 第 2 步（当天） | B2 直调分发，发一条心跳/查询类指令 | 客户端有反应（日志/UI/行为变化） |
| 第 3 步（第 2 天） | A2 起假服务端，回放一条真实响应 | 客户端认这个服务端，不报认证错 |
| 第 4 步（第 3 天） | 加第一条自己的指令，从最无害的 opcode 起 | 客户端执行了 |
| 第 5 步（收尾） | 帧格式 + opcode 表 + 交付文档 | 换个人能照文档复现 |

**第 2 步过不了就别往下走**——说明指令协议还没理解透，A 路径的认证问题只会更乱。

---

## 8. 踩坑清单

| # | 坑 | 后果 | 规避 |
|---|---|---|---|
| 1 | 一上来翻 so 找 `cmd` 字符串 | 找到的是死代码 | 先抓包确认通道 |
| 2 | 假设 `Authorization: Bearer` | 403 / 空 body | 六种头全试 |
| 3 | 忘了客户端 `User-Agent` | 200 空 body，误判"没数据" | 从抓包里抄 UA |
| 4 | 假服务器 `seq` 从 0 开始 | 客户端判重放，静默丢弃 | 从真实响应的下一条接着数 |
| 5 | 等长 patch 没 assert 长度 | 改完崩在启动 | 脚本里先 assert |
| 6 | 改完 APK 没重签 | 装不上 / 签名校验失败 | `apksigner sign` |
| 7 | hosts 写了但 App 走 DoH | 劫持不生效 | 看抓包有没有 DNS-over-HTTPS，有就改走 iptables |
| 8 | `iptables DNAT` 忘了本地监听 | 连接被拒 | 本地起 443 或做二次转发 |
| 9 | Flutter 应用用 Java hook | 一个点都打不上 | 走 r0capture 或退回代理 + unpin |
| 10 | 用 `pkill -f xxx` 杀进程 | 顺带杀了自己的 shell | 用 `pkill -x` 或 `kill <pid>` |
| 11 | 临时文件写 `/tmp` | Android 上 Permission denied | 写当前目录 |
| 12 | opcode 靠猜 | 客户端静默无反应 | frida 打点跑一天真实流量 |
| 13 | 只改响应不改 `Content-Length` | 客户端截断/挂住 | 让框架自己算，手写 socket 时同步改 |
| 14 | 假服务器响应 `Content-Type` 不对 | 客户端解析器直接丢 | 照抄真实响应的头 |
| 15 | 指令字段名少一个下划线 | 静默丢弃，无报错 | 逐字节比对真实响应 |

---

## 9. 交付物清单

放到会话目录（用户约定：`/sdcard/逆向交付/会话-YYYY-MM-DD-*/`），命名 `主题-YYYYMMDD-HHMM.ext`：

- [ ] `指令协议-YYYYMMDD-HHMM.md`：通道类型、帧格式、字段表、opcode 枚举、认证头、签名算法
- [ ] `mock-server-YYYYMMDD-HHMM.py`：可跑假服务器（改常量即可换目标）
- [ ] `hook-YYYYMMDD-HHMM.js`：frida 脚本（unpin + 重定向 + 分发直调）
- [ ] `抓包样本-YYYYMMDD-HHMM.pcap`：一次完整会话
- [ ] `踩坑-YYYYMMDD-HHMM.md`：自己踩的，别人不用再踩
- [ ] 验证证据：真实响应回放成功的日志、自己的指令被执行的行为记录

---

## 10. ref/ 索引

| 文件 | 说明 |
|---|---|
| `ref/mock_cmd_server.py` | 假服务端：HTTP 轮询 + WebSocket 双通道，seq 计数器，指令注入接口，ack 自动清空。`--help` 看参数 |
| `ref/hijack.js` | frida 一体脚本：四段 unpin（Java/OkHttp/原生/mTLS）+ URL 重定向 + 响应体打印 + 分发函数打点直调。按需注释掉不用的段 |
| `ref/patch_url.py` | 等长替换 URL，带长度 assert、偏移列举、重签提示。改前自动备份 `.bak` |

三个都是自包含的，复制到项目里直接用，改顶部常量即可。
