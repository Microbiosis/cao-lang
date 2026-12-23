#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Provider internal cross-section function and standard-library call tests."""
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
    tool=root/f'native-toolchain/experimental/linux-{arch}/cao-prel-link-trio'
    def run(exe,data,*args):
        r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
        return r.returncode,r.stdout
    parts=[((here/'fixtures'/f'{k}.S' if i!=1 else root/'stdlib/native/armrv/number-uadd.S').read_bytes(),abi,
            (here/'fixtures'/f'{tag}-{k}.o').read_bytes()) for i,k in enumerate(['app-direct','stdlib','provider-multi-text'])]
    roles=['app','stdlib','provider']
    def author(i,p):
        wanted=lock(m,i+1,p)
        assert run(tool,request(p),'--author-'+roles[i])==(0,wanted),(arch,i)
        return wanted
    a,b,c=[author(i,p) for i,p in enumerate(parts)]
    obj=parts[2][2];sec=sections(obj)
    helper,wrapper=sec['.text.helper'][1],sec['.text.provider'][1]
    rel=sec['.rela.text.provider'][1][4]; relh=sec['.rela.text.helper'][1][4]
    sy=sec['.symtab'][1][4]
    sym=sy+24*struct.unpack_from('<I',obj,rel+12)[0]
    assert helper[8]==32 and wrapper[8]==16
    changed=mutate(obj,sec['.rodata'][1][4],'I',24)
    newc=author(2,parts[2][:2]+(changed,))
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'app'
        for rec,want in [(a+b+c,47),(a+b+newc,48)]:
            rc,img=run(tool,rec);assert rc==0,(arch,'link')
            exe.write_bytes(img);exe.chmod(0o700)
            assert run(exe,struct.pack('<HH',9,10))==(0,struct.pack('<H',want)),(arch,want,run(exe,struct.pack('<HH',9,10)))
            assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
            assert run(tool,rec)==(0,img)
    defects=[
      mutate(obj,rel,'Q',wrapper[5]),            # relocation outside originating section
      mutate(obj,rel+16,'q',4),                 # unsupported call addend
      mutate(obj,rel+12,'I',0),                 # missing target
      mutate(obj,sym+8,'Q',helper[5]),          # function outside section
      mutate(obj,sym+16,'Q',helper[5]+1),       # extent crosses its original section
      mutate(obj,sym+5,'B',2),                  # hidden helper not supported
      mutate(obj,sec['.rela.text.helper'][0]+44,'I',sec['.text.provider'][2]), # two relocation sections claim same text
      mutate(obj,relh+12,'I',0),                # missing standard target
      mutate(obj,sec['.text.helper'][0]+48,'Q',128), # unsupported alignment
    ]
    for invalid in defects:
        p=parts[2][:2]+(invalid,)
        assert run(tool,request(p),'--author-provider')==(1,b''),(arch,'author reject')
        assert run(tool,a+b+lock(m,3,p))==(1,b''),(arch,'link reject')
    assert run(tool,a+b+c[:-len(obj)]+changed)==(1,b'')
    print(arch,'two aligned code sections; helper calls stdlib; 47 -> 48; overflow and 19 invalid author/replay records refused',flush=True)
