# -*- coding: utf-8 -*-
"""
分层定位 + 认证头试错
用法:
  python layer_probe.py --api https://target.com/api/user/info
  python layer_probe.py --api <url> --token <token>
  python layer_probe.py --api <url> --token <token> --ua "Dart/3.1 (dart:io)"
作用:
  1. 遍历6种认证头写法，找出服务端认可的那种（从状态码/响应推断）
  2. 判断响应是明文JSON还是密文 -> 决定往哪一层攻
"""
import argparse, urllib.request, urllib.error, ssl, json, re, sys
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

def is_plaintext(body: bytes) -> tuple:
    """判断响应是否明文，返回(是否明文, 说明)"""
    try:
        s = body.decode('utf-8')
        json.loads(s)
        return True, '明文 JSON'
    except Exception:
        pass
    # 尝试 GBK JSON
    try:
        s = body.decode('gbk')
        if s.lstrip()[:1] in '{[':
            return True, '明文 JSON (GBK)'
    except Exception:
        pass
    # base64?
    txt = body.decode('latin1', 'replace').strip()
    if re.fullmatch(r'[A-Za-z0-9+/=\r\n]{40,}', txt):
        return False, '疑似 base64 密文'
    printable = sum(1 for c in body[:100] if 32 <= c < 127) / max(1, min(100, len(body)))
    if printable > 0.8:
        return True, '明文文本'
    return False, '二进制/高熵密文'

def probe(url, token, ua, timeout):
    ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
    variants = []
    if token:
        variants = [
            ('Authorization: <裸>', 'Authorization', token),
            ('Authorization: Bearer', 'Authorization', 'Bearer ' + token),
            ('Authorization: bearer', 'Authorization', 'bearer ' + token),
            ('token:', 'token', token),
            ('x-token:', 'x-token', token),
            ('Cookie: token=', 'Cookie', 'token=' + token),
        ]
    else:
        variants = [('无认证', None, None)]

    for name, hdr, val in variants:
        h = {'User-Agent': ua, 'Accept': 'application/json'}
        if hdr: h[hdr] = val
        req = urllib.request.Request(url, headers=h)
        try:
            resp = urllib.request.urlopen(req, timeout=timeout, context=ctx)
            code, body, hdrs = resp.status, resp.read(), resp.headers
        except urllib.error.HTTPError as e:
            code, body, hdrs = e.code, e.read(), e.headers
        except Exception as e:
            print(f'  {name:24} -> ERR {e}'); continue
        plain, desc = is_plaintext(body)
        preview = body[:100].decode('utf-8', 'replace').replace('\n', ' ')
        # 提取 Set-Cookie / token 类响应头
        interesting = {k: v for k, v in hdrs.items() if 'token' in k.lower() or 'auth' in k.lower() or 'set-cookie' in k.lower()}
        print(f'  {name:24} -> HTTP {code} | {desc:16} | {preview}')
        if interesting:
            print(f'      响应头: {interesting}')
        if code in (200, 201) and plain:
            print(f'      >>> 命中! 认证写法 = {name}, 该接口传输层无加密')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--api', required=True, help='要测试的 API URL')
    ap.add_argument('--token', default='', help='已登录 token/JWT')
    ap.add_argument('--ua', default='Dart/3.1 (dart:io)', help='User-Agent')
    ap.add_argument('--timeout', type=int, default=12)
    a = ap.parse_args()
    print(f'=== 分层定位: {a.api} ===')
    probe(a.api, a.token, a.ua, a.timeout)

if __name__ == '__main__':
    main()
