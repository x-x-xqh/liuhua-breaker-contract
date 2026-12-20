import struct, sys
F='unpacked/lib/arm64-v8a/libbox.so'
d=open(F,'rb').read()
# 精确找 pclntab: magic f1, ptrSize=8
i=0; pat=struct.pack('<I',0xFFFFFFF1); cands=[]
while True:
    i=d.find(pat,i)
    if i<0: break
    if i+80<len(d):
        minLC=d[i+6]; ptrSize=d[i+7]
        if ptrSize==8 and minLC==4:
            cands.append(i)
    i+=1
print("候选:",[hex(c) for c in cands])
for off in cands:
    nfunc=struct.unpack_from('<Q',d,off+8)[0]
    nfiles=struct.unpack_from('<Q',d,off+16)[0]
    textStart=struct.unpack_from('<Q',d,off+24)[0]
    fnameOff=struct.unpack_from('<Q',d,off+32)[0]
    cuOff=struct.unpack_from('<Q',d,off+40)[0]
    filetabOff=struct.unpack_from('<Q',d,off+48)[0]
    pctabOff=struct.unpack_from('<Q',d,off+56)[0]
    pclnOff=struct.unpack_from('<Q',d,off+64)[0]
    ok = 1000<nfunc<300000 and fnameOff<len(d) and cuOff<len(d) and pclnOff<len(d)
    print(f"off=0x{off:x} nfunc={nfunc} nfiles={nfiles} textStart=0x{textStart:x} fnameOff=0x{fnameOff:x} cuOff=0x{cuOff:x} filetabOff=0x{filetabOff:x} pctabOff=0x{pctabOff:x} pclnOff=0x{pclnOff:x} ok={ok}")
    if ok:
        print("  >>> 采用此 pclntab")
        sys.argv=['x']
        base=off; functab=base+pclnOff; names=base+fnameOff
        targets=['NewManagerWithAlgo','newAEAD','NewCryptoConn','CryptoConn.Read','CryptoConn.Write','Manager.Encrypt','Manager.Decrypt','TakeNonce','newTunnelDialer']
        found=[]
        for k in range(nfunc):
            try: entryoff,funcoff=struct.unpack_from('<II',d,functab+k*8)
            except Exception: break
            fo=functab+funcoff
            nameoff=struct.unpack_from('<i',d,fo+4)[0]
            s=names+nameoff
            if not (0<=s<len(d)): continue
            e=d.find(b'\x00',s,s+250)
            if e<0: continue
            try: nm=d[s:e].decode('latin1')
            except Exception: continue
            for t in targets:
                if t in nm: found.append((entryoff,nm))
        print("命中",len(found))
        for eo,nm in sorted(found)[:50]:
            print(f"  entryoff=0x{eo:x}  {nm}")
        break
