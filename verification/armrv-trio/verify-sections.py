#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check multi-section layout, symbol-relative addends and guarded author/replay."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile

here=Path(__file__).resolve().parent
repo=here.parents[1]
ABI=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
def sha(x): return hashlib.sha256(x).hexdigest().encode()
def mutate(data,at,fmt,value): return data[:at]+struct.pack(fmt,value)+data[at+struct.calcsize(fmt):]
def request(parts): return struct.pack('<4sIII',b'CBI3',*map(len,parts))+b''.join(parts)
def lock(machine,role,parts):
    return struct.pack('<4sIIIII',b'CBL3',machine,role,*map(len,parts))+b''.join(map(sha,parts))+b''.join(parts)
def sections(data):
    sh=struct.unpack_from('<Q',data,40)[0]
    n,st=struct.unpack_from('<HH',data,60)
    headers=[struct.unpack_from('<IIQQQQIIQQ',data,sh+i*64) for i in range(n)]
    names=data[headers[st][4]:headers[st][4]+headers[st][5]]
    return {names[h[0]:].split(b'\0',1)[0].decode():(sh+i*64,h,i) for i,h in enumerate(headers)}
for arch,isa,tag,machine,page in [('arm64','aarch64','arm',183,65536),('riscv64','riscv64','rv',243,4096)]:
    q=Path(os.environ.get('QEMU_BIN_DIR','/usr/bin')).resolve()/f'qemu-{isa}'
    tool=repo/f'native-toolchain/experimental/linux-{arch}/cao-prel-link-trio'
    def run(exe,data,*args):
        r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
        return r.returncode,r.stdout
    fixtures=('app-multi','stdlib','provider-sections')
    srcs=(here/'fixtures/app-multi.S',repo/'stdlib/native/armrv/number-uadd.S',here/'fixtures/provider-sections.S')
    parts=[(src.read_bytes(),ABI,(here/'fixtures'/f'{tag}-{obj}.o').read_bytes()) for obj,src in zip(fixtures,srcs)]
    opts=('--author-app','--author-stdlib','--author-provider')
    locks=[lock(machine,i+1,p) for i,p in enumerate(parts)]
    for opt,p,l in zip(opts,parts,locks):
        actual=run(tool,request(p),opt);assert actual==(0,l),(arch,opt,actual[0],len(actual[1]))
    prior=b''.join(locks[:2])
    obj=parts[2][2]; sec=sections(obj)
    _,rel,_=sec['.rela.text']; assert rel[5]==6*24
    _,sy,_=sec['.symtab']; names=[x for x in ('.rodata.ro_a','.rodata.ro_b','.data.rw_a','.data.rw_b','.bss.bss_a','.bss.bss_b')]
    assert all(n in sec for n in names)
    def check(image,ro_value):
        assert struct.unpack_from('<H',image,56)==(4,)
        rx,stack,ro,rw=(struct.unpack_from('<II6Q',image,64+56*i) for i in range(4))
        assert rx[1]==5 and stack[:2]==(0x6474e551,6)
        assert (ro[1],ro[2]%page,ro[5],ro[6])==(4,0,20,20)
        assert (rw[1],rw[2]%page,rw[5],rw[6])==(6,0,36,132)
        assert len(image)==rw[2]+36
        assert image[ro[2]:ro[2]+20]==struct.pack('<II',11,7)+bytes(8)+struct.pack('<I',5)
        assert image[rw[2]:]==struct.pack('<I',ro_value)+bytes(28)+struct.pack('<I',3)
        texts=[sections(p[2])['.text'][1] for p in parts]
        off=(texts[0][5]+texts[1][8]-1)&-texts[1][8]; off=(off+texts[1][5]+texts[2][8]-1)&-texts[2][8]
        targets=(ro[2]+4,ro[2]+16,rw[2],rw[2]+32,rw[2]+64,rw[2]+128)
        for i,target in enumerate(targets):
            site=4096+off+struct.unpack_from('<Q',obj,rel[4]+24*i)[0]
            assert struct.unpack_from('<i',image,site)==(target-site,),(arch,i)
        with tempfile.TemporaryDirectory() as td:
            app=Path(td)/'app';app.write_bytes(image);app.chmod(0o700)
            for x,y in [(0,0),(9,10),(255,1),(65534,1),(65535,1),(9,10)]:
                want=(0,struct.pack('<H',(x+y+2*(7+5+ro_value+3)+4)&65535)) if x+y<65536 else (6,b'')
                assert run(app,struct.pack('<HH',x,y))==want,(arch,x,y,ro_value)
    rc,image=run(tool,prior+locks[2]);assert rc==0
    check(image,23)
    assert run(tool,prior+locks[2])==(0,image)
    update=mutate(obj,sec['.data.rw_a'][1][4],'<I',24)
    updated=(parts[2][0],ABI,update);new=lock(machine,3,updated)
    assert run(tool,request(updated),opts[2])==(0,new)
    assert run(tool,prior+locks[2][:-len(obj)]+update)==(1,b'')
    rc,new_image=run(tool,prior+new);assert rc==0 and new_image!=image
    check(new_image,24)
    r=rel[4]; sy1=sy[4]+24*struct.unpack_from('<I',obj,r+12)[0];sy2=sy[4]+24*struct.unpack_from('<I',obj,r+36)[0]
    bad=[mutate(obj,r+16,'<q',8), mutate(obj,r+16,'<q',-4), mutate(obj,r+16,'<q',2),
         mutate(obj,sy1+16,'<Q',12),mutate(obj,sy1+8,'<Q',8),
         mutate(obj,sy2,'<I',struct.unpack_from('<I',obj,sy1)[0]),
         mutate(obj,sec['.data.rw_b'][0]+48,'<Q',128), mutate(obj,sec['.bss.bss_b'][0]+32,'<Q',0x100000000),
         mutate(obj,r+24,'<Q',struct.unpack_from('<Q',obj,r)[0]),
         mutate(obj,sy2+6,'<H',sec['.rodata.ro_a'][2])]
    for x in bad:
        invalid=(parts[2][0],ABI,x)
        assert run(tool,request(invalid),opts[2])==(1,b''),(arch,'author')
        assert run(tool,prior+lock(machine,3,invalid))==(1,b''),(arch,'replay')
    print(arch,'six input sections -> R--/RW- segments; six PREL32 targets including +4 array addend; 99 -> 101; 12 runtime checks, 21 refusals',flush=True)
