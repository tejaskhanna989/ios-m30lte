#!/usr/bin/env python3
import argparse, json, struct
from pathlib import Path

def u32(b,o): return struct.unpack_from('<I',b,o)[0]
ap=argparse.ArgumentParser(); ap.add_argument('--symbols',required=True); ap.add_argument('--cache-dir',required=True); ap.add_argument('--name',required=True); ap.add_argument('--out',required=True); a=ap.parse_args()
sb=Path(a.symbols).read_bytes()
ls=u32(sb,72); n_off,n_cnt,s_off,s_size=struct.unpack_from('<IIII',sb,ls)
nb=ls+n_off; st=ls+s_off
found=None
for i in range(n_cnt):
    e=sb[nb+i*16:nb+(i+1)*16]
    strx,ntype,sect,desc,val=struct.unpack_from('<IBBHQ',e,0)
    if strx>=s_size: continue
    end=sb.find(b'\0',st+strx,st+s_size)
    name=sb[st+strx:end].decode('utf-8','replace') if end>=0 else ''
    if name==a.name or a.name in name:
        found=val; break
if found is None: raise SystemExit('symbol not found')
for cf in sorted(Path(a.cache_dir).glob('dyld_shared_cache_arm64*')):
    if cf.name.endswith('.symbols'): continue
    cb=cf.read_bytes()
    mo=u32(cb,16); mc=u32(cb,20)
    if not mo or mc>64: continue
    for i in range(mc):
        e=cb[mo+i*32:mo+(i+1)*32]
        if len(e)<32: continue
        vmaddr,vmsize,fileoff,filesize=struct.unpack_from('<QQQQ',e,0)
        if vmaddr<=found<vmaddr+vmsize and fileoff+(found-vmaddr)<len(cb):
            off=fileoff+(found-vmaddr)
            data=cb[off:off+64]
            res={'name':a.name,'value':hex(found),'file':cf.name,'mapping':i,'file_offset':hex(off),'bytes':data.hex()}
            Path(a.out).write_text(json.dumps(res,indent=2))
            print(json.dumps(res,indent=2)); raise SystemExit(0)
raise SystemExit('mapping not found for '+hex(found))
