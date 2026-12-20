#!/usr/bin/env python3
import sys, os, re
pid=sys.argv[1]; pats=[p.encode() for p in sys.argv[2:]]
maps=open(f'/proc/{pid}/maps').read().splitlines()
mem=open(f'/proc/{pid}/mem','rb',0)
found={}
for line in maps:
    parts=line.split()
    if 'r' not in parts[1]: continue
    if not parts[-1].startswith('/') and '[heap]' not in line and '[anon]' not in line and '[stack]' not in line: continue
    if parts[-1].startswith('/system') or parts[-1].startswith('/apex'): continue
    a,b=[int(x,16) for x in parts[0].split('-')]
    if b-a > 200*1024*1024: continue
    try:
        mem.seek(a); data=mem.read(b-a)
    except Exception: continue
    for p in pats:
        for m in re.finditer(re.escape(p), data):
            s=max(0,m.start()-120); e=min(len(data),m.end()+400)
            seg=data[s:e]
            txt=''.join(chr(c) if 32<=c<127 or c in (10,13) else '.' for c in seg)
            key=(p,txt[:80])
            if key in found: continue
            found[key]=txt
for (p,_),txt in list(found.items())[:40]:
    print(f"--- [{p.decode()}] @{hex(0)} ---")
    print(txt)
    print()
