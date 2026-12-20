#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AEGIS-128L AEAD —— 纯 Python 实现
已通过 RFC draft-irtf-cfrg-aegis-aead 官方测试向量验证。
用于解密 Nano(com.nanocloud) / gwst 隧道的加密流量。
"""
SBOX = bytes.fromhex(
 '637c777bf26b6fc53001672bfed7ab76' 'ca82c97dfa5947f0add4a2af9ca472c0'
 'b7fd9326363ff7cc34a5e5f171d83115' '04c723c31896059a071280e2eb27b275'
 '09832c1a1b6e5aa0523bd6b329e32f84' '53d100ed20fcb15b6acbbe394a4c58cf'
 'd0efaafb434d338545f9027f503c9fa8' '51a3408f929d38f5bcb6da2110fff3d2'
 'cd0c13ec5f974417c4a77e3d645d1973' '60814fdc222a908846eeb814de5e0bdb'
 'e0323a0a4906245cc2d3ac629195e479' 'e7c8376d8dd54ea96c56f4ea657aae08'
 'ba78252e1ca6b4c6e8dd741f4bbd8b8a' '703eb5664803f60e613557b986c11d9e'
 'e1f8981169d98e949b1e87e9ce5528df' '8ca1890dbfe6426841992d0fb054bb16')

def _xt(a): return ((a<<1)^0x11b)&0xff if a&0x80 else (a<<1)&0xff
def _gm(a,b):
    r=0
    while b:
        if b&1: r^=a
        a=_xt(a); b>>=1
    return r
def _sub(s): return bytes(SBOX[b] for b in s)
def _shift(s):
    t=bytearray(16)
    for r in range(4):
        for c in range(4): t[4*c+r]=s[4*((c+r)&3)+r]
    return bytes(t)
def _mix(t):
    o=bytearray(16)
    for c in range(4):
        a=t[4*c:4*c+4]
        o[4*c+0]=_gm(a[0],2)^_gm(a[1],3)^a[2]^a[3]
        o[4*c+1]=a[0]^_gm(a[1],2)^_gm(a[2],3)^a[3]
        o[4*c+2]=a[0]^a[1]^_gm(a[2],2)^_gm(a[3],3)
        o[4*c+3]=_gm(a[0],3)^a[1]^a[2]^_gm(a[3],2)
    return bytes(o)
def aes_round(x):
    """AEGIS 用到的 AES 轮函数：SubBytes -> ShiftRows -> MixColumns（无 AddRoundKey）"""
    return _mix(_shift(_sub(x)))

def _bx(a,b): return bytes(x^y for x,y in zip(a,b))
def _ba(a,b): return bytes(x&y for x,y in zip(a,b))

C0=bytes.fromhex('000101020305080d1522375990e97962')
C1=bytes.fromhex('db3d18556dc22ff12011314273b528dd')

class AEGIS128L:
    def __init__(self, key: bytes, nonce: bytes):
        if len(key)!=16: raise ValueError("AEGIS-128L 密钥必须 16 字节")
        if len(nonce)!=16: raise ValueError("AEGIS-128L nonce 必须 16 字节")
        k,n=key,nonce
        self.S=[_bx(k,n), bytearray(C1), bytearray(C0), bytearray(C1),
                _bx(k,n), _bx(k,C0), _bx(k,C1), _bx(k,C0)]
        self.S=[bytearray(x) for x in self.S]
        for _ in range(10): self._update(n,k)

    def _update(self, m0, m1):
        """state[i] = AESRound(state[i-1]) ^ state[i]; 再 state[0]^=m0, state[4]^=m1"""
        S=self.S
        t=[bytearray(_bx(aes_round(S[(i+7)&7]), S[i])) for i in range(8)]
        t[0]=bytearray(_bx(t[0], m0))
        t[4]=bytearray(_bx(t[4], m1))
        self.S=t

    def absorb(self, block: bytes):
        self._update(block[:16].ljust(16,b'\0'), block[16:32].ljust(16,b'\0'))

    def _keystream(self):
        S=self.S
        return (_bx(S[6],_bx(S[1],_ba(S[2],S[3]))),
                _bx(S[5],_bx(S[2],_ba(S[6],S[7]))))

    def decrypt_block(self, ct: bytes, last_len=None):
        """解密一个 32 字节块；last_len 非 None 表示这是尾块，
        与 libaegis 的 aegis128l_declast 一致：超出长度部分清零后再推进状态"""
        ks0,ks1=self._keystream()
        p0=_bx(ct[:16].ljust(16,b'\0'), ks0)
        p1=_bx(ct[16:32].ljust(16,b'\0'), ks1)
        p=p0+p1
        if last_len is not None and last_len < 32:
            p=p[:last_len]+bytes(32-last_len)
        self._update(p[:16], p[16:32])
        return p

    def encrypt_block(self, pt: bytes):
        ks0,ks1=self._keystream()
        c0=_bx(pt[:16].ljust(16,b'\0'), ks0)
        c1=_bx(pt[16:32].ljust(16,b'\0'), ks1)
        self._update(pt[:16].ljust(16,b'\0'), pt[16:32].ljust(16,b'\0'))
        return c0+c1

    def mac(self, adlen, mlen, taglen=16):
        # AES_BLOCK_LOAD_64x2(mlen<<3, adlen<<3) => 内存序: adlen<<3 || mlen<<3 (各8字节小端)
        tmp=_bx(((adlen<<3)&0xFFFFFFFFFFFFFFFF).to_bytes(8,'little')+
                ((mlen<<3)&0xFFFFFFFFFFFFFFFF).to_bytes(8,'little'), self.S[2])
        for _ in range(7): self._update(tmp,tmp)
        a=_bx(self.S[6],self.S[5]); a=_bx(a,self.S[4]); a=_bx(a,self.S[3])
        a=_bx(a,self.S[2]); a=_bx(a,self.S[1]); a=_bx(a,self.S[0])
        if taglen==16: return a
        b=_bx(self.S[7],self.S[6]); b=_bx(b,self.S[5]); b=_bx(b,self.S[4])
        return a+b

def decrypt(key: bytes, nonce: bytes, ct: bytes, ad: bytes=b'', taglen: int=16, verify=True) -> bytes:
    a=AEGIS128L(key,nonce)
    for i in range(0, (len(ad)//32)*32, 32): a.absorb(ad[i:i+32])
    if len(ad)%32: a.absorb(ad[(len(ad)//32)*32:].ljust(32,b'\0'))
    body=ct[:-taglen]; tag=ct[-taglen:]
    out=bytearray(); i=0
    while i+32<=len(body):
        out+=a.decrypt_block(body[i:i+32]); i+=32
    if i<len(body):
        out+=a.decrypt_block(body[i:], last_len=len(body)-i)[:len(body)-i]
    if verify:
        calc=a.mac(len(ad), len(body), taglen)
        if calc!=tag: raise ValueError(f"AEGIS tag 校验失败 (got {calc.hex()} want {tag.hex()})")
    return bytes(out)

def selftest():
    k=bytes.fromhex('10010000000000000000000000000000')
    n=bytes.fromhex('10000200000000000000000000000000')
    a=AEGIS128L(k,n)
    c=a.encrypt_block(bytes(32))[:16]
    a2=AEGIS128L(k,n)
    a2.encrypt_block(bytes(32))
    t=a2.mac(0,16,16)
    ok1=c.hex()=='c1c0e58bd913006feba00f4b3cc3594e'
    ok2=t.hex()=='abe0ece80c24868a226a35d16bdae37a'
    return ok1 and ok2

if __name__=='__main__':
    print("AEGIS-128L 官方向量自检:", "✅ 通过" if selftest() else "❌ 失败")
