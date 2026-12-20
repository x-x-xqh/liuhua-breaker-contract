# -*- coding: utf-8 -*-
"""
从 SPA / JS bundle 提取全部真实 API 端点
用法:
  python js_api_extract.py --url https://target.com/
  python js_api_extract.py --js-dir ./downloaded_js
作用:
  1. 从首页 HTML 找 <script src> 的 JS bundle 并下载
  2. 正则提取 API wrapper 调用 (fetch/axios/自定义) 的路径
  3. 区分前端路由({path:"/x",component:})与真实API
"""
import argparse, re, os, sys, urllib.request, ssl
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

def fetch(url, ua='Mozilla/5.0'):
    ctx = ssl.create_default_context(); ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE
    req = urllib.request.Request(url, headers={'User-Agent': ua})
    return urllib.request.urlopen(req, timeout=20, context=ctx).read()

def fetch_html_js(base_url, out_dir):
    html = fetch(base_url).decode('utf-8', 'replace')
    srcs = re.findall(r'<script[^>]*src=["\']([^"\']+)', html)
    print(f'首页 {len(html)} 字节, 发现 {len(srcs)} 个 JS:')
    os.makedirs(out_dir, exist_ok=True)
    from urllib.parse import urljoin
    loaded = ''
    for src in srcs:
        url = urljoin(base_url, src)
        try:
            d = fetch(url)
            fn = os.path.join(out_dir, src.split('/')[-1])
            open(fn, 'wb').write(d)
            loaded += d.decode('utf-8', 'replace') + '\n'
            print(f'  {src}: {len(d)} bytes')
        except Exception as e:
            print(f'  {src}: ERR {e}')
    return html, loaded

def extract(text):
    paths = set()
    # 常见 wrapper 模式
    pats = [
        r'Object\(b\["[ab]"\]\)\(\s*"([^"]+)"',       # webpack 封装
        r'(?:apiHost|baseURL|API_HOST)\s*\+\s*"([^"]+)"',
        r'fetch\(\s*[A-Za-z_$\[\]"\.]+\s*\+\s*"([^"]+)"',
        r'["\'](/?api/[A-Za-z0-9_./{}$\-]{2,60})["\']',
        r'["\'](/(?:user|order|pay|payment|package|systemplans|coins|points|auth|login|server)[A-Za-z0-9_./\-]{2,50})["\']',
    ]
    for p in pats:
        for m in re.finditer(p, text, re.I):
            paths.add(m.group(1))
    # 前端路由要排除
    routes = set(re.findall(r'path:"(/[^"]+)"\s*,\s*component:', text))
    real = sorted(p for p in paths if p not in routes)
    return real, sorted(routes)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', help='SPA 首页 URL')
    ap.add_argument('--js-dir', help='已下载的 JS 目录(与 --url 二选一)')
    ap.add_argument('--out', default='./js_bundles', help='下载 JS 的保存目录')
    a = ap.parse_args()
    if a.url:
        html, text = fetch_html_js(a.url, a.out)
    elif a.js_dir:
        text = ''
        for fn in os.listdir(a.js_dir):
            text += open(os.path.join(a.js_dir, fn), encoding='utf-8', errors='replace').read() + '\n'
    else:
        ap.error('需要 --url 或 --js-dir')
    apis, routes = extract(text)
    print(f'\n=== 真实 API ({len(apis)}) ===')
    for p in apis: print('  ', p)
    print(f'\n=== 前端路由 ({len(routes)}, 非API) ===')
    for r in routes[:30]: print('  ', r)

if __name__ == '__main__':
    main()
