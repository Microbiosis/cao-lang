#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Initialized RO/RW relative data entries, including cross-role BSS."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile

here=Path(__file__).resolve().parent
root=here.parents[1]
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
def sha(x):return hashlib.sha256(x).hexdigest().encode()
def request(parts):return struct.pack('<4sIII',b'CBI3',*map(len,parts))+b''.join(parts)
def lock(machine,role,parts):return struct.pack('<4sIIIII',b'CBL3',machine,role,*map(len,parts))+b''.join(map(sha,parts))+b''.join(parts)
def mutate(data,at,fmt,val):
    b=bytearray(data);struct.pack_into('<'+fmt,b,at,val);return bytes(b)
def sections(data):
    off=struct.unpack_from('<Q',data,40)[0]
    n,st=struct.unpack_from('<HH',data,60)
    headers=[struct.unpack_from('<IIQQQQIIQQ',data,off+i*64) for i in range(n)]
    names=data[headers[st][4]:headers[st][4]+headers[st][5]]
    return {names[h[0]:].split(b'\0',1)[0].decode():(off+64*i,h,i) for i,h in enumerate(headers)}
def symbol_offset(data,sec,name):
    tab=sec['.symtab'][1]
    sh=struct.unpack_from('<Q',data,40)[0]
    st=struct.unpack_from('<IIQQQQIIQQ',data,sh+64*tab[6])
    strs=data[st[4]:st[4]+st[5]]
    for i in range(tab[5]//24):
        at=tab[4]+24*i
        key=struct.unpack_from('<I',data,at)[0]
        if strs[key:].split(b'\0',1)[0].decode()==name:return at
    raise AssertionError(name)


for arch,isa,tag,m in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]:
    q=Path(os.environ['QEMU_BIN_DIR'])/('qemu-'+isa)
    tool=Path(os.environ.get('DATA_ORIGIN_TOOLS',str(root/'native-toolchain/experimental')))/('linux-'+arch)/'cao-prel-link-trio'
    if os.environ.get('DATA_ORIGIN_REFERENCE'):
        tool=Path(os.environ['DATA_ORIGIN_REFERENCE'])/(arch+'.reference')
    def run(exe,data,*args):
        r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
        return r.returncode,r.stdout
    roles=['app','stdlib','provider']
    parts=[((here/'fixtures'/f'{k}-data-origin.S').read_bytes(),abi,(here/'fixtures'/f'{tag}-{k}-data-origin.o').read_bytes()) for k in roles]
    def author(i,p):
        wanted=lock(m,i+1,p)
        assert run(tool,request(p),'--author-'+roles[i])==(0,wanted),(arch,i)
        return wanted
    locks=[author(i,p) for i,p in enumerate(parts)]
    a,s,p=[v[2] for v in parts]
    sa,ss,sp=[sections(v[2]) for v in parts]
    updated=mutate(p,sp['.rodata'][1][4]+4,'I',4)
    updated_lock=author(2,parts[2][:2]+(updated,))
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'app'
        for rec,bias in [(b''.join(locks),59),(b''.join(locks[:2])+updated_lock,60)]:
            rc,img=run(tool,rec);assert rc==0,(arch,'link')
            assert run(tool,rec)==(0,img)
            ro,rw=[struct.unpack_from('<II6Q',img,64+56*i) for i in (2,3)]
            assert ro[1]==4 and rw[1]==6
            # RO pool app_const, app_ptr, provider array[2]. RW std_counter,
            # std_ptr; BSS starts at RW+64. Verify actual serialized deltas.
            assert struct.unpack_from('<IiII',img,ro[2])==(2,8,23,bias-56)
            assert struct.unpack_from('<Ii',img,rw[2])==(7,60)
            assert rw[5]==8 and rw[6]==68
            exe.write_bytes(img);exe.chmod(0o700)
            for x,y in ((0,0),(9,10),(255,1),(1000,1000),(65500,5),(9,10)):
                assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535)),(arch,x,y,bias)
            assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
            assert run(exe,b'')==(1,b'')
    # An independent variant resolves a RW pointer back to another local
    # named RW symbol; negative displacement (-8) must survive serialization.
    local=(here/'fixtures'/f'{tag}-stdlib-local-data-origin.o').read_bytes()
    rl=author(1,parts[1][:2]+(local,))
    rc,img=run(tool,locks[0]+rl+locks[2]);assert rc==0
    rw=struct.unpack_from('<II6Q',img,64+56*3)
    assert rw[5]==12 and struct.unpack_from('<Iii',img,rw[2])==(7,60,-8)
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'local';exe.write_bytes(img);exe.chmod(0o700)
        assert run(exe,struct.pack('<HH',9,10))==(0,struct.pack('<H',78))
    local_sec=sections(local)
    lr=local_sec['.rela.data.localptr'][1][4]
    bad=mutate(local,lr+16,'q',4)
    bp=parts[1][:2]+(bad,)
    assert run(tool,request(bp),'--author-stdlib')==(1,b'')
    assert run(tool,locks[0]+lock(m,2,bp)+locks[2])==(1,b'')
    ar=sa['.rela.rodata.ptr'][1][4]
    sr=ss['.rela.data.ptr'][1][4]
    invalid=[
      (0,mutate(a,ar,'Q',4)),
      (0,mutate(a,ar+8,'I',0)),
      (0,mutate(a,ar+12,'I',0)),
      (0,mutate(a,ar+16,'q',-4)),
      (0,mutate(a,ar+16,'q',2)),
      (0,mutate(a,sa['.rodata.ptr'][1][4],'I',1)),
      (1,mutate(s,sr,'Q',4)),
      (1,mutate(s,sr+8,'I',0)),
      (1,mutate(s,sr+16,'q',0x100000000)),
      (1,mutate(s,ss['.data.ptr'][1][4],'I',1)),
      (1,mutate(s,ss['.rela.data.ptr'][0]+44,'I',ss['.data.std'][2])),
    ]
    for i,bad in invalid:
        bp=parts[i][:2]+(bad,)
        assert run(tool,request(bp),'--author-'+roles[i])==(1,b''),(arch,i,'author reject')
        rec=locks.copy();rec[i]=lock(m,i+1,bp)
        assert run(tool,b''.join(rec))==(1,b''),(arch,i,'replay reject')
    for i,bad in [(0,mutate(a,ar+16,'q',8)),(1,mutate(s,sr+16,'q',4)),(1,mutate(s,sr+16,'q',4096))]:
        rec=locks.copy();rec[i]=author(i,parts[i][:2]+(bad,))
        assert run(tool,b''.join(rec))==(1,b''),(arch,i,'extent reject')
    assert run(tool,b''.join(locks[:2])+locks[2][:-len(p)]+updated)==(1,b'')
    print(arch,'RO/RW origin PREL32, cross-object RO/BSS, 17 runtime cases / 28 refusals, 78 -> 79',flush=True)
