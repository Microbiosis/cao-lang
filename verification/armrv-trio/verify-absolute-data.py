#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fixed-address ELF ABS64 in named initialized data, local and cross-object."""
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

for arch,isa,tag,m in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]:
    q=Path(os.environ['QEMU_BIN_DIR'])/('qemu-'+isa)
    tools=Path(os.environ.get('ABSOLUTE_DATA_TOOLS',str(root/'native-toolchain/experimental')))
    tool=tools/('linux-'+arch)/'cao-prel-link-trio'
    def run(exe,data,*args):
        r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
        return r.returncode,r.stdout
    roles=['app','stdlib','provider']
    parts=[((here/'fixtures'/f'{k}-data-origin.S').read_bytes(),abi,
            (here/'fixtures'/f'{tag}-{k}-{"absolute-data" if i<2 else "data-origin"}.o').read_bytes()) for i,k in enumerate(roles)]
    def author(i,p):
        wanted=lock(m,i+1,p)
        assert run(tool,request(p),'--author-'+roles[i])==(0,wanted),(arch,i)
        return wanted
    locks=[author(i,p) for i,p in enumerate(parts)]
    a,s,p=[v[2] for v in parts]
    sa,ss,sp=map(sections,(a,s,p))
    changed=mutate(p,sp['.rodata'][1][4]+4,'I',4)
    updated=author(2,parts[2][:2]+(changed,))
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'app'
        for rec,bias in [(b''.join(locks),59),(b''.join(locks[:2])+updated,60),(b''.join(locks),59)]:
            rc,img=run(tool,rec);assert rc==0,(arch,'link')
            assert run(tool,rec)==(0,img)
            ro,rw=[struct.unpack_from('<II6Q',img,64+56*i) for i in (2,3)]
            assert ro[1]==4 and rw[1]==6
            assert struct.unpack_from('<I',img,ro[2])[0]==2
            assert struct.unpack_from('<Q',img,ro[2]+8)[0]==ro[3]+20
            assert struct.unpack_from('<II',img,ro[2]+16)==(23,bias-56)
            assert struct.unpack_from('<I',img,rw[2])[0]==7
            assert struct.unpack_from('<QQ',img,rw[2]+8)==(rw[3]+64,rw[3])
            assert rw[5]==24 and rw[6]==68
            exe.write_bytes(img);exe.chmod(0o700)
            for x,y in ((0,0),(9,10),(255,1),(1000,1000),(65500,5)):
                assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535)),(arch,x,y,bias)
            assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
            assert run(exe,b'')==(1,b'')
    ar=sa['.rela.rodata.ptr'][1][4]
    sr=ss['.rela.data.ptr'][1][4]
    lr=ss['.rela.data.localptr'][1][4]
    # Append a second relocation to the original section. The second 32-bit
    # entry overlaps the high half of the 64-bit slot, even though its offset
    # is aligned for PREL32; it must be rejected as a mixed-width overlap.
    duplicate=bytearray(a)
    duplicate_at=len(duplicate)
    original=a[ar:ar+24]
    duplicate.extend(original)
    duplicate.extend(struct.pack('<QIIq',4,261 if tag=='arm' else 57,struct.unpack_from('<I',a,ar+12)[0],0))
    struct.pack_into('<QQ',duplicate,sa['.rela.rodata.ptr'][0]+24,duplicate_at,48)
    invalid=[
      (0,bytes(duplicate)),
      (0,mutate(a,ar,'Q',4)), # unaligned and out of bounds
      (0,mutate(a,ar+8,'I',0)),
      (0,mutate(a,ar+12,'I',0)),
      (0,mutate(a,ar+16,'q',0x100000000)),
      (0,mutate(a,ar+16,'q',-4)),
      (0,mutate(a,sa['.rodata.ptr'][0]+48,'Q',4)),
      (0,mutate(a,sa['.rodata.ptr'][1][4]+4,'I',1)), # nonzero high word
      (1,mutate(s,sr,'Q',4)),
      (1,mutate(s,ss['.data.ptr'][1][4]+4,'I',1)),
      (1,mutate(s,lr+16,'q',4)),
    ]
    for i,bad in invalid:
        bp=parts[i][:2]+(bad,)
        assert run(tool,request(bp),'--author-'+roles[i])==(1,b''),(arch,i,'author reject')
        records=locks.copy();records[i]=lock(m,i+1,bp)
        assert run(tool,b''.join(records))==(1,b''),(arch,i,'replay reject')
    for i,bad in [(0,mutate(a,ar+16,'q',8)),(1,mutate(s,sr+16,'q',4)),(0,mutate(a,ar+16,'q',4096))]:
        rec=locks.copy();rec[i]=author(i,parts[i][:2]+(bad,))
        assert run(tool,b''.join(rec))==(1,b''),(arch,'extent reject')
    assert run(tool,b''.join(locks[:2])+locks[2][:-len(p)]+changed)==(1,b'')
    print(arch,'ABS64 RO/RW pointers to cross-object RO/BSS and local RW, 21 runtime cases / 26 refusals; 78 -> 79 -> 78',flush=True)
