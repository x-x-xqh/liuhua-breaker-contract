# licensed-client-crack · 参考实现

本目录是配套 skill 的可复用脚本。全部通用化（命令行参数输入），不写死任何目标。

## 依赖
```bash
pip install pycryptodome pefile
# 可选：capstone（反汇编）、requests（更友好的HTTP）
```

## 脚本清单与使用顺序

| 脚本 | 用途 | 对应 skill 章节 |
|---|---|---|
| `layer_probe.py` | 分层定位：认证头6种试错 + 判断响应是否明文 | §1, §3.2 |
| `key_brute.py` | 硬编码 AES-CBC 密钥爆破（扫 .data/.rdata 所有16字节窗口） | §2.4 |
| `fmt_probe.py` | 密文格式识别：AES-CBC/GCM/固定IV 判定 + 解密器 | §2.4, §2.5 |
| `jwt_attack.py` | JWT 攻击套件：alg:none/篡改/exp/secret 爆破 | §4.2 |
| `js_api_extract.py` | 从 SPA JS bundle 提取全部真实 API 端点 | §4.1 |
| `api_fuzz.py` | 服务端接口枚举 + 业务逻辑探测（GET/POST/OPTIONS） | §4.3 |
| `memdump_token.ps1` | Windows 提权 dump 进程内存搜明文 JWT（需管理员） | §3.4 |

## 典型流程
```bash
# 1. 分层定位：先确认哪层明文、认证头怎么写
python layer_probe.py --api https://target.com/api/user/info --token "<已登录token或JWT>"

# 2a. 密文？爆破密钥
python key_brute.py --exe app.exe --cipher-b64 "<base64密文>" --min-printable 0.85

# 2b. 先判格式再解
python fmt_probe.py --cipher-b64 "<base64密文>"

# 3. 拿到 token 后测 JWT
python jwt_attack.py --token "<jwt>" --api https://target.com/api/user/info
python jwt_attack.py --token "<jwt>" --crack-secret --wordlist words.txt

# 4. 官网 JS 提接口
python js_api_extract.py --url https://target.com/

# 5. 接口枚举与业务逻辑探测
python api_fuzz.py --base https://target.com/api --token "<token>" --paths paths.txt

# 6. Windows 内存取 token（管理员 PowerShell）
powershell -ExecutionPolicy Bypass -File memdump_token.ps1 -ProcessName app
```

## 注意
- 所有脚本默认输出到 stdout，可 `> result.txt` 存盘。
- 网络请求如遇 502/429，脚本内置重试+退避。
- 认证头格式因目标而异，`layer_probe.py` 会遍历 6 种写法自动判定。
- `memdump_token.ps1` 需 SeDebugPrivilege；目标进程 High 完整性时自身必须提权运行。
