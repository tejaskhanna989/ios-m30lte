#!/usr/bin/env python3
import argparse, json, struct
from pathlib import Path

def u32(b,o): return struct.unpack_from('<I',b,o)[0]
def u64(b,o): return struct.unpack_from('<Q',b,o)[0]
ap=argparse.ArgumentParser(); ap.add_argument('--symbols',required=True); ap.add_argument('--cache',required=True); ap.add_argument('--name',required=True); ap.add_argument('--out',required=True); a=ap.parse_args()
sb=Path(a.symbols).read_bytes(); cb=Path(a.cache).read_bytes()
ls=u32(sb,72); n_off,n_cnt,s_off,s_size=struct.unpack_from('<IIII',sb,ls)
nb=ls+n_off; st=ls+s_off
found=None
for i in range(n_cnt):
    e=sb[nb+i*16:nb+(i+1)*16]
    strx,ntype,sect,desc,val=struct.unpack_from('<IBBHQ',e,0)
    if strx>=s_size: continue
    end=sb.find(b'\0',st+strx,st+s_size)
    name=sb[st+strx:end].decode('utf-8','replace') if end>=0 else ''
    if name==a.name or a.name in name: found=val; break
if found is None: raise SystemExit('symbol not found')
mo=u32(cb,16); mc=u32(cb,20)
for i in range(mc):
    e=cb[mo+i*32:mo+(i+1)*32]
    vmaddr,vmsize,fileoff,filesize=struct.unpack_from('<QQQQ',e,0)
    if vmaddr<=found<vmaddr+vmsize:
        off=fileoff+(found-vmaddr)
        if off>=len(cb): continue
        data=cb[off:off+64]
        print(json.dumps({'name':a.name,'value':hex(found),'mapping':i,'file_offset':hex(off),'bytes':data.hex()},indent=2))
        Path(a.out).write_text(json.dumps({'name':a.name,'value':hex(found),'file_offset':hex(off),'bytes':data.hex()},indent=2))
        raise SystemExit(0)
raise SystemExit('mapping not found for '+hex(found))
