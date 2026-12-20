# -*- coding: utf-8 -*-
"""
硬编码 AES-CBC 密钥爆破
用法:
  python key_brute.py --exe app.exe --cipher-b64 "<base64密文>"
  python key_brute.py --exe app.so --cipher-b64 "<b64>" --elf --min-printable 0.85
  python key_brute.py --exe app.exe --cipher-b64 "<b64>" --sections .data,.rdata
原理:
  扫二进制所有 16 字节窗口作为 key，尝试 AES-CBC 解密密文前若干块，
  用「解密结果可打印字符比例」判定命中（不是只看首字节，避免误报）。
  结构假设: base64( IV(16) || AES-CBC(ciphertext) )
"""
import argparse, base64, sys, re
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

def printable_ratio(b: bytes, n=64) -> float:
    seg = b[:n]
    if not seg: return 0.0
    p = sum(1 for c in seg if 32 <= c < 127 or c in (9, 10, 13))
    return p / len(seg)

def load_regions(path, elf, sections):
    """返回 [(name, bytes)] 待扫描区域"""
    regions = []
    raw = open(path, 'rb').read()
    if elf or not path.lower().endswith('.exe'):
        regions.append(('whole', raw))
        return regions
    try:
        import pefile
        pe = pefile.PE(path)
        want = set(sections) if sections else {'.data', '.rdata'}
        for s in pe.sections:
            name = s.Name.rstrip(b'\0').decode('utf-8', 'replace')
            if name in want or not want:
                regions.append((name, pe.get_data(s.VirtualAddress, s.Misc_VirtualSize)))
        if not regions:
            regions.append(('whole', raw))
    except ImportError:
        print('[!] pefile 未安装，退化扫描整个文件；pip install pefile 可精确定位节区')
        regions.append(('whole', raw))
    return regions

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exe', required=True, help='包含密钥的二进制文件')
    ap.add_argument('--cipher-b64', required=True, help='已知密文的 base64')
    ap.add_argument('--elf', action='store_true', help='按整个文件扫(适用于 .so/app.so)')
    ap.add_argument('--sections', default='', help='逗号分隔节区名，默认 .data,.rdata')
    ap.add_argument('--min-printable', type=float, default=0.85)
    ap.add_argument('--decrypt-bytes', type=int, default=64)
    a = ap.parse_args()

    from Crypto.Cipher import AES
    ct = base64.b64decode(a.cipher_b64)
    print(f'密文长度={len(ct)} 前16字节(候选IV)={ct[:16].hex()}')
    sections = [s.strip() for s in a.sections.split(',') if s.strip()]
    results = []

    for name, data in load_regions(a.exe, a.elf, sections):
        print(f'扫描 {name} ({len(data)} bytes)...')
        for off in range(len(data) - 16):
            key = data[off:off+16]
            if len(set(key)) < 4: continue   # 跳过低熵(全0/重复)
            ivs = [ct[:16], key]             # 密文头部IV 或 key兼作IV
            for iv in ivs:
                try:
                    pt = AES.new(key, AES.MODE_CBC, iv).decrypt(ct[:a.decrypt_bytes + 16])
                    r = printable_ratio(pt, a.decrypt_bytes)
                    if r >= a.min_printable:
                        results.append((r, name, off, key.hex(), iv.hex(), pt[:a.decrypt_bytes]))
                except Exception:
                    pass

    print(f'\n=== 命中 {len(results)} 个候选 ===')
    seen = set()
    for r, name, off, keyhex, ivhex, pt in sorted(results, reverse=True):
        if keyhex in seen: continue
        seen.add(keyhex)
        print(f'score={r:.2f} {name}+0x{off:x}\n  key={keyhex}\n  iv ={ivhex}\n  pt ={pt[:60]!r}')

if __name__ == '__main__':
    main()
