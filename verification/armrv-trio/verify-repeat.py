#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Repeated provider -> standard calls, real relocations and freshly locked upgrade."""
import os
from pathlib import Path
import struct
import subprocess
import tempfile
from hashlib import sha256

here=Path(__file__).resolve().parent
root=here.parents[1]
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
def sections(obj):
    off,n=struct.unpack_from('<Q',obj,40)[0],struct.unpack_from('<H',obj,60)[0]
    return [struct.unpack_from('<IIQQQQIIQQ',obj,off+64*i) for i in range(n)]
def put(obj,offset,fmt,val):
    b=bytearray(obj);struct.pack_into('<'+fmt,b,offset,val);return bytes(b)
def u32(obj,at):return struct.unpack_from('<I',obj,at)[0]
def u64(obj,at):return struct.unpack_from('<Q',obj,at)[0]
def request(parts):
    return struct.pack('<4sIII',b'CBI3',*map(len,parts))+b''.join(parts)
def lock(m,role,parts):
    return struct.pack('<4sIIIII',b'CBL3',m,role,*map(len,parts))+b''.join(sha256(x).hexdigest().encode() for x in parts)+b''.join(parts)
for arch,isa,tag,m in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]:
    q=Path(os.environ['QEMU_BIN_DIR'])/('qemu-'+isa)
    tool=root/f'native-toolchain/experimental/linux-{arch}/cao-prel-link-trio'
    def run(exe,data,*args):
        r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=30)
        return r.returncode,r.stdout
    roles=['app','stdlib','provider']
    parts=[((here/'fixtures'/f'{k}.S' if i!=1 else root/'stdlib/native/armrv/number-uadd.S').read_bytes(),abi,
        (here/'fixtures'/f'{tag}-{k}.o').read_bytes()) for i,k in enumerate(['app-direct','stdlib','provider-repeat'])]
    def author(i,p):
        want=lock(m,i+1,p)
        assert run(tool,request(p),'--author-'+roles[i])==(0,want),(arch,i)
        return want
    a,b,c=[author(i,p) for i,p in enumerate(parts)]
    obj=parts[2][2]
    tx=next(s for s in sections(obj) if s[1:3]==(1,6) and s[5])
    ro=next(s for s in sections(obj) if s[1:3]==(1,2) and s[5])
    r=next(s for s in sections(obj) if s[1]==4 and s[5])
    assert r[5]==72
    rel=r[4]; sites=[u64(obj,rel+24*j) for j in range(3)]
    assert [u32(obj,rel+24*j+8) for j in range(3)]==([283,283,261] if m==183 else [19,17,57])
    # Verify app -> std and provider -> std execute distinct calls by changing
    # the stdlib's successful result, while keeping its ABI and fresh lock.
    st=parts[1][2]; sx=next(s for s in sections(st) if s[1:3]==(1,6) and s[5])
    at=sx[4]+(20 if m==183 else 28)
    changed_std=put(st,at,'I',0x11000440 if m==183 else 0x00128513)
    newb=author(1,(parts[1][0]+b'\n/* updated result */\n',abi,changed_std))
    changed=put(obj,ro[4],'I',24)
    newc=author(2,(parts[2][0]+b'\n/* new bias */\n',abi,changed))
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'app'
        for rec,want in [(a+b+c,65),(a+b+newc,67),(a+newb+c,68)]:
            rc,img=run(tool,rec)
            assert rc==0,(arch,'link')
            exe.write_bytes(img);exe.chmod(0o700)
            assert run(exe,struct.pack('<HH',9,10))==(0,struct.pack('<H',want)),(arch,want,run(exe,struct.pack('<HH',9,10)))
            assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
            assert run(exe,b'')==(1,b'')
            print(arch,want,sha256(img).hexdigest(),flush=True)
    defects=[
      put(obj,rel+24,'Q',sites[0]), # two calls overlap
      put(obj,rel+24,'Q',sites[0]+4), # second word of RV long call, or wrong opcode on AArch64
      put(obj,rel+24+16,'q',4),
      put(obj,rel+24+12,'I',0),
      put(obj,rel+24,'Q',tx[5]),
      put(obj,tx[4]+sites[1],'I',0),
      put(obj,rel+48,'Q',sites[1]), # constant overlaps call
    ]
    for bad in defects:
        p=parts[2][:2]+(bad,)
        assert run(tool,request(p),'--author-provider')==(1,b''),(arch,'author reject')
        assert run(tool,a+b+lock(m,3,p))==(1,b''),(arch,'link reject')
    assert run(tool,a+b+c[:-len(obj)]+changed)==(1,b'')
    assert run(tool,a+b[:-len(st)]+changed_std+c)==(1,b'')
    print(arch,'9 runtime checks / 16 refusals',flush=True)

    for count in (16,17,24,25,48,49):
        fixture=here/'fixtures'
        pp=((fixture/'provider-limit.S').read_bytes()+f"\n/* CAO_CALL_COUNT={count} */\n".encode(),abi,
            (fixture/f'{tag}-provider-limit-{count}.o').read_bytes())
        if count==49:
            assert run(tool,request(pp),'--author-provider')==(1,b'')
            assert run(tool,a+b+lock(m,3,pp))==(1,b'')
            continue
        rc,img=run(tool,a+b+author(2,pp))
        assert rc==0
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/'app';exe.write_bytes(img);exe.chmod(0o700)
            assert run(exe,struct.pack('<HH',9,10))==(0,struct.pack('<H',19+count))
    print(arch,'16, 17, 24, 25 and 48 provider calls run; 49 rejected at author and link',flush=True)
