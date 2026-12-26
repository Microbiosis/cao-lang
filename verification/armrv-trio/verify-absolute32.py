#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fixed-address ELF ABS32 data and function pointers, local and cross-object."""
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
    tools=Path(os.environ.get('ABS32_TOOLS',str(root/'native-toolchain/experimental')))
    tool=tools/('linux-'+arch)/'cao-prel-link-trio'
    def run(exe,data,*args):
        r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
        return r.returncode,r.stdout
    roles=['app','stdlib','provider']
    parts=[((here/'fixtures'/f'{k}-data-origin.S').read_bytes(),abi,
            (here/'fixtures'/f'{tag}-{k}-absolute32.o').read_bytes()) for i,k in enumerate(roles)]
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
            # RO: app constant, data pointer, std ABI pointer, named
            # external pointer, provider constant. RW: fixed provider and
            # local app function pointers, then the std counter and data pointers.
            rx=struct.unpack_from('<II6Q',img,64)
            assert ro[1]==4 and rw[1]==6
            assert struct.unpack_from('<I',img,ro[2]+8)[0]==ro[3]+32, (ro, img[ro[2]:ro[2]+ro[5]].hex())
            assert struct.unpack_from('<I',img,rw[2]+24)[0]==rw[3]+64, (rw,img[rw[2]:rw[2]+rw[5]].hex())
            assert struct.unpack_from('<I',img,rw[2]+32)[0]==rw[3]+16, (rw,img[rw[2]:rw[2]+rw[5]].hex())
            for cell in (ro[2]+16,ro[2]+24,rw[2],rw[2]+8):
                value=struct.unpack_from('<I',img,cell)[0]
                assert rx[3]+4096 <= value < rx[3]+rx[5] and value%4==0,(arch,cell,value)
            assert struct.unpack_from('<I',img,ro[2]+16)==struct.unpack_from('<I',img,rw[2]+40), (arch,'same std ABI address across objects',img[rw[2]:rw[2]+48].hex())
            assert len({struct.unpack_from('<I',img,cell)[0] for cell in (ro[2]+16,ro[2]+24,rw[2],rw[2]+8)})==4
            exe.write_bytes(img);exe.chmod(0o700)
            for x,y in ((0,0),(9,10),(255,1),(1000,1000),(65500,5)):
                assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535)),(arch,x,y,bias)
            assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
            assert run(exe,b'')==(1,b'')
    named=sa['.rela.ptr.a'][1][4]+24
    local=sa['.rela.ptr.aw'][1][4]+24
    fixed=sa['.rela.ptr.aw'][1][4]
    std=sa['.rela.ptr.a'][1][4]
    ar=sa['.rela.rodata.ptr'][1][4]
    duplicate=bytearray(a)
    off=len(duplicate)
    duplicate.extend(a[ar:ar+24]*2)
    struct.pack_into('<QQ',duplicate,sa['.rela.rodata.ptr'][0]+24,off,48)
    bad_inputs=[
        bytes(duplicate),mutate(a,ar,'Q',4),mutate(a,ar+16,'q',-1),
        mutate(a,ar+8,'I',257 if tag=='arm' else 2),
        mutate(a,sa['.rodata.ptr'][1][4],'I',1),
        mutate(a,named+16,'q',4),mutate(a,local+16,'q',4),
        mutate(a,fixed+16,'q',4),mutate(a,std+16,'q',4),
        mutate(a,named+8,'I',261 if tag=='arm' else 57),
        mutate(a,named+12,'I',0),
        mutate(a,sa['.ptr.a'][1][4]+8,'I',1),
        mutate(a,sa['.ptr.a'][0]+48,'Q',2),
        mutate(a,local,'Q',4),
    ]
    for bad in bad_inputs:
        bp=parts[0][:2]+(bad,)
        assert run(tool,request(bp),'--author-app')==(1,b''),(arch,'author reject')
        rec=[lock(m,1,bp),*locks[1:]]
        assert run(tool,b''.join(rec))==(1,b''),(arch,'replay reject')
    pr=sp['.rela.data.indirect_std'][1][4]
    bad=mutate(p,pr+16,'q',4)
    bp=parts[2][:2]+(bad,)
    assert run(tool,request(bp),'--author-provider')==(1,b'')
    assert run(tool,b''.join(locks[:2])+lock(m,3,bp))==(1,b'')
    # Change the third-party export name without altering its callable body.
    renamed=p.replace(b'provider_extra\0',b'provider_other\0')
    assert len(renamed)==len(p) and renamed!=p
    rp=author(2,parts[2][:2]+(renamed,))
    assert run(tool,b''.join(locks[:2])+rp)==(1,b'')
    # Lie about the imported function's type: parser can accept a data import
    # with an ABS32 reference, but symbol-kind matching rejects the link.
    idx=struct.unpack_from('<I',a,named+12)[0]
    typ=sa['.symtab'][1][4]+24*idx+4
    wrong=mutate(a,typ,'B',0x11)
    rec=author(0,parts[0][:2]+(wrong,))
    assert run(tool,rec+b''.join(locks[1:]))==(1,b'')
    assert run(tool,b''.join(locks[:2])+locks[2][:-len(p)]+changed)==(1,b'')
    print(arch,'five ABS32 indirect calls, local/named/fixed ABI; 21 runtime cases / 33 refusals; 78 -> 79 -> 78',flush=True)
