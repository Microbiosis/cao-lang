#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Cross-object named exports/imports beyond the fixed ABI pair."""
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
    tool=root/f'native-toolchain/experimental/linux-{arch}/cao-prel-link-trio'
    def run(exe,data,*args):
        r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
        return r.returncode,r.stdout
    kinds=['app-cross-symbol','stdlib-cross-symbol','provider-cross-symbol']
    parts=[((here/'fixtures'/f'{k}.S').read_bytes(),abi,(here/'fixtures'/f'{tag}-{k}.o').read_bytes()) for k in kinds]
    roles=['app','stdlib','provider']
    def author(i,p):
        wanted=lock(m,i+1,p)
        assert run(tool,request(p),'--author-'+roles[i])==(0,wanted),(arch,i)
        return wanted
    locks=[author(i,p) for i,p in enumerate(parts)]
    provider=parts[2][2];ps=sections(provider)
    new=mutate(provider,ps['.rodata'][1][4],'I',24)
    newc=author(2,parts[2][:2]+(new,))
    app=parts[0][2];asec=sections(app)
    entry=asec['.text.entry'][1];calc=asec['.text.calc'][1]
    entry_off=(calc[5]+entry[8]-1)&-entry[8]
    assert entry_off>0
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'app'
        for rec,bias in [(b''.join(locks),35),(b''.join(locks[:2])+newc,36)]:
            rc,img=run(tool,rec);assert rc==0,(arch,'link')
            assert struct.unpack_from('<Q',img,24)==(0x401000+entry_off,)
            exe.write_bytes(img);exe.chmod(0o700)
            for x,y in ((0,0),(9,10),(255,1),(1000,1000),(65500,5)):
                assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535)),(arch,x,y)
            assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
            assert run(exe,b'')==(1,b'')
            assert run(tool,rec)==(0,img)
    st=parts[1][2];ssec=sections(st)
    def rename(obj,sec,old,new):
        sym=symbol_offset(obj,sec,old)
        tab=sec['.symtab'][1];sh=struct.unpack_from('<Q',obj,40)[0]
        strings=struct.unpack_from('<IIQQQQIIQQ',obj,sh+64*tab[6])
        at=strings[4]+struct.unpack_from('<I',obj,sym)[0]
        assert len(new)<=len(old)
        b=bytearray(obj);b[at:at+len(old)]=new.encode()+bytes(len(old)-len(new))
        return bytes(b)
    # These objects are locally well-formed and may be independently locked;
    # only link-time resolution can discover absent, duplicated or data targets.
    p_missing=rename(provider,ps,'provider_extra','missing_target')
    s_missing=rename(st,ssec,'std_extra','std_other')
    duplicate=rename(app,asec,'app_helper','std_helper')
    data_target=rename(p_missing,sections(p_missing),'cao_provider_bias','provider_extra')
    for i,bad in ((2,p_missing),(1,s_missing),(0,duplicate),(2,data_target)):
        pp=parts[i][:2]+(bad,)
        newlocks=locks.copy();newlocks[i]=author(i,pp)
        assert run(tool,b''.join(newlocks))==(1,b''),(arch,i,'cross resolution reject')
    app_import=symbol_offset(app,asec,'provider_extra')
    pr_import=symbol_offset(provider,ps,'std_extra')
    ar=asec['.rela.text.entry'][1][4]+48
    pr=ps['.rela.text.provider'][1][4]+24
    invalid=[
      (0,mutate(app,app_import+5,'B',2)),
      (0,mutate(app,app_import+8,'Q',1)),
      (0,mutate(app,app_import+16,'Q',1)),
      (0,mutate(app,app_import+4,'B',0x11)),
      (0,mutate(app,ar+16,'q',4)),
      (0,mutate(app,ar+8,'I',0)),
      (0,mutate(app,ar+12,'I',0)),
      (0,mutate(app,ar,'Q',struct.unpack_from('<Q',app,ar-24)[0])),
      (0,mutate(app,asec['.rela.text.entry'][0]+32,'Q',48)), # declared import unused
      (2,mutate(provider,pr_import+4,'B',0x21)), # weak imports unsupported
      (2,mutate(provider,pr+16,'q',4)),
      (2,mutate(provider,pr+12,'I',0)),
      (2,mutate(provider,ps['.rela.text.provider'][0]+32,'Q',24)),
    ]
    for i,bad in invalid:
        pp=parts[i][:2]+(bad,)
        assert run(tool,request(pp),'--author-'+roles[i])==(1,b''),(arch,i,'author reject')
        newlocks=locks.copy();newlocks[i]=lock(m,i+1,pp)
        assert run(tool,b''.join(newlocks))==(1,b''),(arch,i,'replay reject')
    assert run(tool,b''.join(locks[:2])+locks[2][:-len(provider)]+new)==(1,b'')
    print(arch,'two arbitrary cross-object function names resolved; 14 runtime checks; 31 invalid records refused (including 4 link-only); 54 -> 55',flush=True)
