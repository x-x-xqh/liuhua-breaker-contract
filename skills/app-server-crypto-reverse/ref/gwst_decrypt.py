#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gwst 隧道解密器
目标: Nano (com.nanocloud) 的 libbox.so 里 github.com/Nanocloub/gwst fork 的 tunnel 层
算法: AEGIS-128L (默认) / aes-128-gcm / chacha20-poly1305
帧格式(由 libbox.so 反汇编确认):
    [ nonce 16B ][ ciphertext NB ][ tag 16B ]
    nonce = BE64(每连接原子计数器) || 00*8  (随包传输, 解密无需计数)
    AAD   = 空
密钥: 配置里的 tunnel.encryption_key 按 ASCII 原样取字节, 必须正好 16 字节
"""
import sys, json, base64, binascii
sys.path.insert(0, __file__.rsplit('/',1)[0])
from aegis128l import AEGIS128L, decrypt as aegis_decrypt

def key_from_config(cfg_or_key):
    """从 sing-box 配置 dict 或 直接密钥字符串 取 16 字节密钥"""
    if isinstance(cfg_or_key, dict):
        t = cfg_or_key.get('tunnel') or cfg_or_key
        k = t.get('encryption_key','')
        algo = t.get('encryption_algo') or 'aegis-128l'
    else:
        k = cfg_or_key; algo = 'aegis-128l'
    kb = k.encode() if isinstance(k,str) else k
    if len(kb) != 16:
        # 常见回退：32 位 hex -> 16 字节；16 位 hex -> 8 字节(不合法)
        try:
            h = binascii.unhexlify(k)
            if len(h)==16: kb = h
        except Exception: pass
    if len(kb)!=16:
        raise ValueError(f"密钥长度 {len(kb)} 字节，AEGIS-128L 需要 16 字节: {k!r}")
    return kb, algo

def decrypt_frame(blob: bytes, key: bytes, algo='aegis-128l', verify=True) -> bytes:
    """解一个完整 gwst 加密帧: nonce(16) || ct || tag(16)"""
    if len(blob) < 32: raise ValueError("帧太短")
    nonce, body = blob[:16], blob[16:]
    a = algo.lower()
    if a.startswith('aegis-128l'):
        return aegis_decrypt(key, nonce, body, b'', 16, verify)
    elif a in ('aes-128-gcm','aes256-gcm'):
        from hashlib import sha256
        # 纯 Python GCM 未实现，需 cryptography/pycryptodome
        try:
            from Crypto.Cipher import AES
            c = AES.new(key, AES.MODE_GCM, nonce=nonce)
            return c.decrypt_and_verify(body[:-16], body[-16:])
        except ImportError:
            raise RuntimeError("aes-128-gcm 需要 pycryptodome: pip install pycryptodome")
    elif a.startswith('chacha20'):
        try:
            from Crypto.Cipher import ChaCha20_Poly1305
            c = ChaCha20_Poly1305.new(key=key, nonce=nonce)
            return c.decrypt_and_verify(body[:-16], body[-16:])
        except ImportError:
            raise RuntimeError("chacha20-poly1305 需要 pycryptodome")
    raise ValueError(f"未知算法: {algo}")

def stream_decrypt(blob, key, algo='aegis-128l'):
    """尽力解一段连续流量：逐帧按 16+len+16 解析（需要外部给定分帧长度）"""
    raise NotImplementedError("需要具体分帧长度，请用 decrypt_frame 逐帧解")

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        print("用法:")
        print("  python3 gwst_decrypt.py <encryption_key> <帧二进制文件>")
        print("  python3 gwst_decrypt.py <sing-box配置.json> <帧二进制文件>")
        print("  支持帧文件为 base64/hex 文本或原始二进制")
        return
    src = open(sys.argv[1],'rb').read() if sys.argv[1].endswith(('.json','.conf')) else sys.argv[1]
    try:
        cfg = json.loads(open(sys.argv[1]).read()) if sys.argv[1].endswith('.json') else src
    except Exception:
        cfg = src
    key, algo = key_from_config(cfg)
    raw = open(sys.argv[2],'rb').read().strip()
    for dec in (lambda x:x, base64.b64decode, binascii.unhexlify):
        try:
            blob = dec(raw)
            out = decrypt_frame(blob, key, algo)
            print(f"[{algo}] 解密成功, {len(out)} 字节")
            sys.stdout.buffer.write(out); print()
            return
        except Exception as e:
            last = e
    print("解密失败:", last, file=sys.stderr)

if __name__ == '__main__':
    main()
