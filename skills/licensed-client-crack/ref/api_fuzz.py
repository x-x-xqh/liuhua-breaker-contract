# -*- coding: utf-8 -*-
"""
服务端接口枚举 + 业务逻辑探测
用法:
  python api_fuzz.py --base https://target.com/api --token <token>
  python api_fuzz.py --base https://target.com/api --token <token> --paths paths.txt --methods GET,POST
作用:
  遍历路径x方法，记录状态码/响应，识别真实路由（401/201/错误码=存在，404=不存在），
  错误码里泄露的字段名/校验逻辑（如"余额不足"）直接打印供判断。
"""
import argparse, urllib.request, urllib.error, ssl, json, sys, time
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

DEFAULT_PATHS = [
    '/user/info','/user/plans','/v2/user/plans','/user/points','/orders/list',
    '/systemplans/lists','/user/points/gifts','/user/points/redeem/package',
    '/login','/register','/version','/config','/servers','/user/order',
    '/user/exchange','/coins/balance','/payment/methods',
]

def call(base, path, method, token, auth_style, data, ua, timeout, retries=2):
    h = {'User-Agent': ua, 'Accept': 'application/json'}
    if token:
        if auth_style == 'bearer': h['Authorization'] = 'Bearer ' + token
        elif auth_style == 'token': h['token'] = token
        else: h['Authorization'] = token
    body = None
    if data is not None and method in ('POST','PUT','PATCH'):
        h['Content-Type'] = 'application/json'
        body = json.dumps(data).encode()
    url = base.rstrip('/') + path
    for i in range(retries+1):
        req = urllib.request.Request(url, data=body, headers=h, method=method)
        try:
            resp = urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context())
            return resp.status, resp.read()[:400].decode('utf-8','replace')
        except urllib.error.HTTPError as e:
            return e.code, e.read()[:400].decode('utf-8','replace')
        except Exception as e:
            if i < retries: time.sleep(0.6); continue
            return -1, str(e)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True, help='API base 如 https://x.com/api')
    ap.add_argument('--token', default='')
    ap.add_argument('--auth-style', default='raw', choices=['raw','bearer','token'])
    ap.add_argument('--paths', default='', help='路径列表文件(每行一个)，不填用内置常用表')
    ap.add_argument('--methods', default='GET', help='逗号分隔，如 GET,POST')
    ap.add_argument('--ua', default='Dart/3.1 (dart:io)')
    ap.add_argument('--timeout', type=int, default=12)
    a = ap.parse_args()
    paths = [l.strip() for l in open(a.paths, encoding='utf-8') if l.strip()] if a.paths else DEFAULT_PATHS
    methods = [m.strip() for m in a.methods.split(',')]
    print(f'=== {a.base} | {len(paths)} 路径 x {len(methods)} 方法 ===')
    for p in paths:
        for m in methods:
            st, body = call(a.base, p, m, a.token, a.auth_style, {} if m=='POST' else None, a.ua, a.timeout)
            if st == 404: continue   # 不存在的路由跳过
            flag = ' <== 真实路由' if st in (200,201,401,403,422,500) else ''
            print(f'{st:4} {m:4} {p:32} :: {body[:120].replace(chr(10)," ")}{flag}')
            time.sleep(0.2)

if __name__ == '__main__':
    main()
