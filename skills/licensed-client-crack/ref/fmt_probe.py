# -*- coding: utf-8 -*-
"""
密文格式识别 + 解密
用法:
  python fmt_probe.py --cipher-b64 "<b64>"
  python fmt_probe.py --cipher-b64 "<b64>" --key C31EF00DE8294738 --encoding gbk
作用:
  1. 分析密文长度/熵/前缀，判定 CBC / GCM / 固定IV
  2. 两段密文比较前缀 -> 固定IV(弱点) or 随机IV
  3. 给 key 时尝试解密并输出明文（自动去PKCS7、修 DART 常见头部缺失）
"""
import argparse, base64, math, sys
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

def entropy(b):
    cnt = [0]*256
    for x in b: cnt[x]+=1
    return -sum((c/len(b))*math.log2(c/len(b)) for c in cnt if c)

def analyze(raw):
    print(f'解码长度={len(raw)}  熵={entropy(raw):.3f} bits/byte')
    print(f'前32字节hex={raw[:32].hex()}')
    print('  CBC  (IV16+ct):', '整除16 ✅' if (len(raw)-16)%16==0 else '不整除')
    print('  CBC  (IV16+ct+tag?):', '可含16tag' if len(raw)>32 else '')
    print('  GCM  (nonce12+ct+tag16):', '可成立' if len(raw)>28 else '')
    for ivlen in (12, 16, 8):
        print(f'  IV={ivlen}: payload={len(raw)-ivlen}, 去tag16后={len(raw)-ivlen-16}')

def decrypt(raw, key_hex, encoding):
    from Crypto.Cipher import AES
    key = key_hex.encode() if len(key_hex) in (16,24,32) and not all(c in '0123456789abcdefABCDEF' for c in key_hex) else bytes.fromhex(key_hex)
    # 尝试两种结构
    for label, iv, ct in [('IV16+CBC', raw[:16], raw[16:]), ('nonce12+GCM', raw[:12], raw[12:])]:
        try:
            if label.startswith('IV16'):
                pt = AES.new(key, AES.MODE_CBC, iv).decrypt(ct)
                pad = pt[-1]
                if 1 <= pad <= 16 and pt[-pad:] == bytes([pad])*pad:
                    pt = pt[:-pad]
            else:
                pt = AES.new(key, AES.MODE_GCM, nonce=iv).decrypt(ct[:-16])
        except Exception as e:
            print(f'  {label}: 失败 {e}'); continue
        txt = pt.decode(encoding, 'replace')
        print(f'  [{label}] 明文前300字符:\n{txt[:300]}')
        # Dart/常见头部缺失修复
        for prefix in ['{"ov', '{"', '[']:
            if txt.startswith(prefix.lstrip('{[')) and not txt.startswith(prefix):
                pass
        if txt.startswith('vers_count'):
            print('  [!] 头部疑似缺失 {"ov ，修复后: {"ov' + txt[:200])
        elif txt.startswith('overs_count'):
            print('  [!] 头部疑似缺失 {" ，修复后: {"' + txt[:200])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cipher-b64', required=True)
    ap.add_argument('--cipher-b64-2', default='', help='第二份密文(比较前缀判固定IV)')
    ap.add_argument('--key', default='', help='密钥(ASCII或hex)')
    ap.add_argument('--encoding', default='utf-8', help='明文编码 utf-8/gbk')
    a = ap.parse_args()
    raw = base64.b64decode(a.cipher_b64)
    print('=== 格式分析 ===')
    analyze(raw)
    if a.cipher_b64_2:
        raw2 = base64.b64decode(a.cipher_b64_2)
        n = 0
        for x, y in zip(raw, raw2):
            if x == y: n+=1
            else: break
        print(f'\n两份密文共同前缀={n}字节 -> {"固定IV/确定性加密(弱点!)" if n>16 else "随机IV(较强)"}')
    if a.key:
        print('\n=== 解密尝试 ===')
        decrypt(raw, a.key, a.encoding)

if __name__ == '__main__':
    main()
