#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Cross-role named data, local pools, and bounded PREL32 addends."""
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


for arch,isa,tag,m,page in [('arm64','aarch64','arm',183,65536),('riscv64','riscv64','rv',243,4096)]:
    q=Path(os.environ['QEMU_BIN_DIR'])/('qemu-'+isa)
    tool=root/f'native-toolchain/experimental/linux-{arch}/cao-prel-link-trio'
    def run(exe,data,*args):
        r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
        return r.returncode,r.stdout
    roles=['app','stdlib','provider']
    parts=[((here/'fixtures'/f'{k}-cross-data.S').read_bytes(),abi,(here/'fixtures'/f'{tag}-{k}-cross-data.o').read_bytes()) for k in roles]
    def author(i,p):
        wanted=lock(m,i+1,p)
        assert run(tool,request(p),'--author-'+roles[i])==(0,wanted),(arch,i)
        return wanted
    locks=[author(i,p) for i,p in enumerate(parts)]
    app,st,provider=[p[2] for p in parts]
    asec,ssec,ps=[sections(p[2]) for p in parts]
    new=mutate(provider,ps['.rodata'][1][4],'I',24)
    newc=author(2,parts[2][:2]+(new,))
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'app'
        for rec,bias in [(b''.join(locks),59),(b''.join(locks[:2])+newc,60)]:
            rc,img=run(tool,rec);assert rc==0,(arch,'link')
            assert struct.unpack_from('<H',img,56)==(4,)
            rx,stack,ro,rw=[struct.unpack_from('<II6Q',img,64+56*i) for i in range(4)]
            assert ro[1]==4 and rw[1]==6 and ro[2]%page==rw[2]%page==0
            # App read-only symbol precedes provider's 8-byte array.
            assert img[ro[2]:ro[2]+12]==struct.pack('<III',2,bias-36,3),(arch,ro,img[ro[2]:ro[2]+12])
            assert rw[5]==4 and rw[6]==68 and img[rw[2]:]==struct.pack('<I',7)
            exe.write_bytes(img);exe.chmod(0o700)
            for x,y in ((0,0),(9,10),(255,1),(1000,1000),(65500,5),(9,10)):
                got=run(exe,struct.pack('<HH',x,y))
                assert got==(0,struct.pack('<H',(x+y+bias)&65535)),(arch,x,y,bias,got)
            assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
            assert run(exe,b'')==(1,b'')
            assert run(tool,rec)==(0,img)
    # Independent alignment change: later role's data must be moved to
    # a 32-byte boundary, not simply concatenated behind the first role.
    aligned=mutate(provider,ps['.rodata'][0]+48,'Q',32)
    aligned_rec=author(2,parts[2][:2]+(aligned,))
    rc,img=run(tool,b''.join(locks[:2])+aligned_rec);assert rc==0
    ro=struct.unpack_from('<II6Q',img,64+56*2)
    assert ro[5]==40 and img[ro[2]:ro[2]+40]==struct.pack('<I',2)+bytes(28)+struct.pack('<II',23,3)
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'aligned';exe.write_bytes(img);exe.chmod(0o700)
        assert run(exe,struct.pack('<HH',9,10))==(0,struct.pack('<H',78))
    def rename(obj,sec,old,new):
        sym=symbol_offset(obj,sec,old)
        tab=sec['.symtab'][1];sh=struct.unpack_from('<Q',obj,40)[0]
        strings=struct.unpack_from('<IIQQQQIIQQ',obj,sh+64*tab[6])
        at=strings[4]+struct.unpack_from('<I',obj,sym)[0]
        assert len(new)<=len(old)
        b=bytearray(obj);b[at:at+len(old)]=new.encode()+bytes(len(old)-len(new))
        return bytes(b)
    def reloc_for(obj,sec,name):
        sid=(symbol_offset(obj,sec,name)-sec['.symtab'][1][4])//24
        for _,h,_ in sec.values():
            if h[1]!=4:continue
            for at in range(h[4],h[4]+h[5],24):
                if struct.unpack_from('<I',obj,at+12)[0]==sid:return at
        raise AssertionError(name)
    ar=reloc_for(app,asec,'cao_provider_bias')
    sr=reloc_for(st,ssec,'provider_zero')
    pr=reloc_for(provider,ps,'app_const')
    # Independently valid locks but unresolved, kind mismatch, duplicate,
    # or out-of-bounds final symbol-relative data references.
    link_bad=[
      (0,rename(app,asec,'cao_provider_bias','unknown_data_name')),
      (0,rename(app,asec,'cao_provider_bias','provider_helper')),
      (0,mutate(app,ar+16,'q',8)),
      (0,mutate(app,ar+16,'q',4096)),
      (1,mutate(st,sr+16,'q',4)),
      (2,mutate(provider,pr+16,'q',4)),
      (1,rename(st,ssec,'std_counter','app_const')),
    ]
    # Last example changes both its definition and local references; it
    # is locally valid, but the global name is already defined in APP.
    for i,bad in link_bad:
        pp=parts[i][:2]+(bad,)
        rec=locks.copy();rec[i]=author(i,pp)
        assert run(tool,b''.join(rec))==(1,b''),(arch,i,'link reject')
    ai=symbol_offset(app,asec,'cao_provider_bias')
    si=symbol_offset(st,ssec,'provider_zero')
    pi=symbol_offset(provider,ps,'app_const')
    invalid=[
      (0,mutate(app,ai+4,'B',0x12)),
      (0,mutate(app,ai+5,'B',2)),
      (0,mutate(app,ai+16,'Q',4)),
      (0,mutate(app,ar+16,'q',-4)),
      (0,mutate(app,ar+16,'q',2)),
      (0,mutate(app,ar+16,'q',0x100000000)),
      (0,mutate(app,ar+12,'I',0)),
      (0,mutate(app,ar,'Q',struct.unpack_from('<Q',app,ar-24)[0])),
      (1,mutate(st,si+4,'B',0x21)),
      (1,mutate(st,sr+16,'q',2)),
      (1,mutate(st,sr+8,'I',0)),
      (2,mutate(provider,pi+8,'Q',4)),
      (2,mutate(provider,pr+16,'q',-4)),
    ]
    for i,bad in invalid:
        pp=parts[i][:2]+(bad,)
        assert run(tool,request(pp),'--author-'+roles[i])==(1,b''),(arch,i,'author reject')
        rec=locks.copy();rec[i]=lock(m,i+1,pp)
        assert run(tool,b''.join(rec))==(1,b''),(arch,i,'replay reject')
    assert run(tool,b''.join(locks[:2])+locks[2][:-len(provider)]+new)==(1,b'')
    print(arch,'cross-role RO/RW/BSS data references and aligned pools, 17 runtime checks; 34 invalid records refused; 78 -> 79',flush=True)
