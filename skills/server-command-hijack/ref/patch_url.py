#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
等长替换二进制里的 URL / host，把客户端指向你本地。

为什么必须等长：libapp.so（Dart AOT）、Go 二进制、以及多数 .so 的字符串
都是对象，长度记在旁边的对象头或独立字段里。短了会读出脏数据，长了被截断，
两种都崩在启动，而且崩溃点和字符串不在一处，极难查。

用法：
    # 只列出命中位置，不改
    python3 patch_url.py lib/arm64-v8a/libapp.so --list 'https://api.target.com'

    # 等长替换（会自动备份成 xxx.bak）
    python3 patch_url.py lib/arm64-v8a/libapp.so \
        'https://api.target.com' 'http://10.0.2.2:18080'

    # 改完装包前重签
    apksigner sign --ks my.keystore --out patched.apk base.apk

退出码：0 成功；1 参数错；2 长度不等；3 没找到。
"""

import argparse
import os
import shutil
import sys


def find_all(hay: bytes, needle: bytes):
    out = []
    i = hay.find(needle)
    while i >= 0:
        out.append(i)
        i = hay.find(needle, i + 1)
    return out


def human_context(data: bytes, off: int, span: int = 48) -> str:
    lo = max(0, off - span)
    hi = min(len(data), off + span)
    chunk = data[lo:hi]
    printable = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
    rel = off - lo
    marker = ' ' * rel + '^' * 4
    return '  ...%s...\n  %s' % (printable, marker)


def main() -> int:
    ap = argparse.ArgumentParser(
        description='等长替换二进制里的 URL，把客户端指向本地服务端',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__)
    ap.add_argument('file', help='目标 .so / .dex / 二进制')
    ap.add_argument('old', nargs='?', help='原字符串（必须存在）')
    ap.add_argument('new', nargs='?', help='新字符串（长度必须与 old 相同）')
    ap.add_argument('--list', action='store_true', help='只列出命中，不修改')
    ap.add_argument('--context', type=int, default=48, help='命中处上下文字节数')
    ap.add_argument('--no-backup', action='store_true', help='不写 .bak（默认写）')
    args = ap.parse_args()

    if not os.path.isfile(args.file):
        print('文件不存在: %s' % args.file, file=sys.stderr)
        return 1

    if not args.old:
        print('需要给出要查找的字符串', file=sys.stderr)
        return 1

    with open(args.file, 'rb') as f:
        data = f.read()

    old_b = args.old.encode('utf-8')
    hits = find_all(data, old_b)

    if not hits:
        print('没找到: %r' % args.old, file=sys.stderr)
        print('提示：字符串可能被拆分、加密、或做了异或，先 strings | grep 确认。',
              file=sys.stderr)
        return 3

    print('文件  : %s (%d 字节)' % (args.file, len(data)))
    print('命中  : %d 处' % len(hits))
    for off in hits:
        print('  偏移 0x%x (%d)' % (off, off))
        if args.context:
            print(human_context(data, off, args.context))

    if args.list:
        return 0

    if not args.new:
        print('需要给出替换后的字符串（或用 --list 只看）', file=sys.stderr)
        return 1

    new_b = args.new.encode('utf-8')
    if len(new_b) != len(old_b):
        print('长度不等：old=%d new=%d' % (len(old_b), len(new_b)), file=sys.stderr)
        print('必须补到同一长度。长度对照：', file=sys.stderr)
        print('  https://api.target.com   = 22 字节', file=sys.stderr)
        print('  http://127.0.0.1:18443   = 22 字节  ← 正好对上', file=sys.stderr)
        print('  http://10.0.2.2:18080    = 21 字节  ← 差 1，补成 http://10.0.2.2:18080/ 才是 22', file=sys.stderr)
        print('  http://x.co              = 11 字节  ← 域名占位，靠 hosts/iptables 转发', file=sys.stderr)
        return 2

    if not args.no_backup:
        bak = args.file + '.bak'
        if not os.path.exists(bak):
            shutil.copy2(args.file, bak)
            print('备份  : %s' % bak)
        else:
            print('备份  : %s 已存在，未覆盖' % bak)

    patched = data.replace(old_b, new_b)
    with open(args.file, 'wb') as f:
        f.write(patched)

    print('改写  : %d 处 → %r' % (len(hits), args.new))
    print()
    print('下一步：')
    print('  1) 放回 APK:  zip -j base.apk patched_lib  (或直接替换 unzip 目录后重打包)')
    print('  2) 重签    :  apksigner sign --ks my.keystore --out patched.apk base.apk')
    print('  3) 验签    :  apksigner verify --print-certs patched.apk')
    print('  4) 起假服务端并监听 18080，再装')
    return 0


if __name__ == '__main__':
    sys.exit(main())
