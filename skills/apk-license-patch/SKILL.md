---
name: apk-license-patch
description: |
  APK 卡密（License）验证去除 + 品牌水印去除 + 重签后签名自校验修复的完整打法。
  覆盖：apktool/jadx 反编译、用「孤儿 lambda」识别被挖空的校验入口、smali 三种改法
  （挖空入口 / 恒真恒假 / 常量替换）、布局与字符串联动隐藏卡密 UI、品牌水印面清单
  （app_name/页脚/xposed_description/dex 常量/推广按钮/native 覆盖层）、
  androguard 对比证书 SHA-256 判断签名自校验是否被改常量、apktool 回编 +
  uber-apk-signer v1/v2/v3 重签、验证清单。当需要破解/汉化/去品牌/去授权某个
  Android APK，或分析别人是怎么去掉卡密时触发。
metadata:
  tags: "apk,smali,apktool,jadx,卡密,license,去水印,重签,uber-apk-signer,androguard,android"
  category: mobile
---

# APK 卡密去除 + 去水印（可复用打法）

## 0. 环境（Windows，无 Android SDK）

```powershell
# JDK17 走 tuna 镜像（GitHub 常超时）；其余走 ghfast 代理
curl.exe -sSL -o jdk17.zip "https://mirrors.tuna.tsinghua.edu.cn/Adoptium/17/jdk/x64/windows/OpenJDK17U-jdk_x64_windows_hotspot_17.0.21_9.zip"
curl.exe -sSL -o apktool.jar "https://ghfast.top/https://github.com/iBotPeaches/Apktool/releases/download/v2.11.1/apktool_2.11.1.jar"
curl.exe -sSL -o jadx.zip   "https://ghfast.top/https://github.com/skylot/jadx/releases/download/v1.5.1/jadx-1.5.1.zip"
curl.exe -sSL -o uber-apk-signer.jar "https://ghfast.top/https://github.com/patrickfav/uber-apk-signer/releases/download/v1.3.0/uber-apk-signer-1.3.0.jar"
```

**铁坑**：apktool 调 `aapt2` 遇非 ASCII 路径必乱码失败（`failed to open directory`）。
工作目录、APK 文件名一律用纯英文（`C:\apkw\...`），最后再改回中文名。

```powershell
java -jar apktool.jar d -f -p C:\apkw\framework orig.apk -o C:\apkw\apktool
java -jar jadx\bin\jadx.bat --no-res -j 8 -d C:\apkw\jadx orig.apk
java -jar apktool.jar b C:\apkw\apktool -o C:\apkw\out\clean.apk -p C:\apkw\framework
java -jar uber-apk-signer.jar -a C:\apkw\out\clean.apk -o C:\apkw\signed   # 内置 zipalign，v1+v2+v3
```

## 1. 定位授权面（一次搜完）

```python
import zipfile
z=zipfile.ZipFile(r'orig.apk')
kw=['卡密','授权','未授权','激活','到期','试用','机器码','解绑','license','License','expire','verify','vip']
for n in z.namelist():
    b=z.read(n) if not n.endswith('/') else b''
    hit=[k for k in kw if k.encode() in b]
    if hit: print(n,hit)
```

再看 `jadx` 里**谁调它**：

- 入口方法体被清空、却仍留一堆 `xxx$lambda$N` 孤儿 → **断线式破解**（入口被挖空，逻辑还在但不可达）。
- `LicenseFileStore` 之类只负责落盘（如 `/data/Aether/user`，0600），真正校验在入口方法或 native。
- 远端版本门：找 `update.json` / `versionCode` / `minSupportedVersionCode` 这类字段。

## 2. 三种改法（性价比排序）

| 手法 | smali | 适用 |
|------|-------|------|
| 挖空入口 | `.locals 0` + `return-void` | `setupLicenseKey()`、`initLicense()` 这种挂 UI 的入口 |
| 恒真/恒假 | `.locals 1` + `const/4 v0,0x1` + `return v0` | `verifyApkSignature()`、`isVip()`、`checkLicense()` |
| 常量替换 | 改 dex 里硬编码指纹/日期/签名串 | 想保留逻辑、还要过一致性检查 |

界面层同步（否则入口还在、易空指针）：
`res/layout/*.xml` 校验卡片 `visibility="gone"`、`EditText` `enabled="false"`；
`res/values/strings.xml` 状态文案改掉（`未验证` → `离线已就绪`）。

## 3. 签名自校验：先判断是"绕"还是"改常量"

```python
from androguard.core.apk import APK; import hashlib
for der in APK(path).get_certificates_der_v2():      # v3 同理
    h=hashlib.sha256(der).hexdigest().upper()
    print(':'.join(h[i:i+2] for i in range(0,len(h),2)))
```

把算出的指纹与 dex 里 `verifyApkSignature()` 的硬编码常量（形如 `B1:62:E7:...`）比对：

- **相等** → 改包者重签时把常量一起改了（或复用原密钥，`META-INF/LOCAL-KE.RSA` 这种别名多为本地自建 keystore）。
- **不等** → 常量没动，说明它靠"再签回原证书"或直接恒真绕过。

该 bool 一般在启动流程里是硬门（失败 `log("✗ APK签名校验失败，非官方版本")` + `return`），
所以：**重签任何改过的包，必须同步处理 `verifyApkSignature`（恒真最简单）**，否则一启动就拦。

## 4. 去品牌水印：四类面都要扫

1. `res/values/strings.xml`：`app_name`（桌面名/首页大标题/启动页标题）、`app_launch_footer`（启动页页脚）、`xposed_description`
2. smali 里的 `const-string` 品牌常量（常见于 `TerminalActivity` 的 `title` extra、分享文案、日志页标题）
3. `res/layout/*.xml` 写死的推广按钮（QQ 群 / TG 群 / 赞助）
4. native 覆盖层（悬浮窗）：先判断品牌文字是否真在 `.so`

```python
import re
b=open('libxxx.so','rb').read()
print(len(re.findall(rb'(?:[\xe4-\xe9][\x80-\xbf][\x80-\xbf]){2,}', b)))  # UTF-8 中文串数量
```

命中品牌 → .so 里等长替换（UTF-8 字节数只能变短，ImGui 按字节绘制，变长最安全是保持 ≤ 原长）；
未命中 → 水印只在 Java 资源层，改 1~3 即可。

## 5. 验证清单

```powershell
# 1) 品牌残留必须 0 命中（三种编码都查：UTF-8 / UTF-16LE）
# 2) native 库与 assets 必须与原包逐字节一致（sha256），证明没动引擎
# 3) 包名/versionName/versionCode 与原包一致
# 4) 签名 v2/v3 通过，证书指纹为新证书
# 5) 目标方法字节码符合预期：return-void=0e00；return true=1210 0f00
```

装机验五处可见文本：桌面图标名 / 启动页页脚 / 首页标题 / 终端页标题 / 悬浮窗。

## 6. 实战样例（凌希破解_6.6，Aether 引擎 LoL 手游辅助）

- 卡密被去的方式：`setupLicenseKey()` 挖空（`.locals 0` + `return-void`），`cardLicense` 卡片 `gone`、`etLicenseKey` `enabled=false` + `hint="离线模式，无需卡密"`、`btnPasteKey/btnVerifyKey` `gone`、`tvKeyStatus="离线已就绪"`；
  `beginUpdateGate()`/`checkForUpdate()` 直接 `allowUpdateGate()`（远端 `https://updates.aether.host/update.json` 版本门短路，`blockUpdateGate` 成孤儿）；包名改 `com.lol.imguiapp.offline`。
- 签名：dex 常量 `B1:62:E7:...:9C:BC` 与本包 v2/v3 证书 SHA-256 完全一致 → 常量被改（或复用密钥）。
- 水印：`app_name`/`app_launch_footer`/`xposed_description` + `const-string "\u51cc\u5e0c\u7834\u89e3"`（Terminal 标题）；`libae.so` 28MB 只有 33 条中文（装备名/提示语），**无品牌文字** → 悬浮窗不画水印。
- 交付：改上述 4 处 + `verifyApkSignature` 恒真 → apktool 回编（127MB）+ uber 签名（v2/v3）→ 1945 条目全保留、`libae.so` 等 sha256 一致、品牌 0 命中。