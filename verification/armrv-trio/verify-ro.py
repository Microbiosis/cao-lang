# SPDX-License-Identifier: MIT
"""Verify the locked provider's real PREL32 reference and non-executable load."""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile

here=Path(__file__).resolve().parent
sdk=here.parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--rebuilt',type=Path)
args=parser.parse_args()
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
def put(data, off, fmt, v):
    return data[:off]+struct.pack('<'+fmt,v)+data[off+struct.calcsize(fmt):]
def sections(data):
    h=struct.unpack_from('<Q',data,40)[0]
    n=struct.unpack_from('<H',data,60)[0]
    return [(h+i*64,struct.unpack_from('<IIQQQQIIQQ',data,h+i*64)) for i in range(n)]
def sha(x):
    return hashlib.sha256(x).hexdigest()
def request(parts):
    return struct.pack('<4sIII',b'CBI3',*map(len,parts))+b''.join(parts)
def lock(machine,role,parts):
    return struct.pack('<4sIIIII',b'CBL3',machine,role,*map(len,parts))+b''.join(sha(x).encode() for x in parts)+b''.join(parts)

for arch,tag,isa,machine,page in [('arm64','arm','aarch64',183,65536),('riscv64','rv','riscv64',243,4096)]:
    q=Path(os.environ.get('QEMU_BIN_DIR','/usr/bin')).resolve()/f'qemu-{isa}'
    dist=sdk/f'native-toolchain/experimental/linux-{arch}/cao-prel-link-trio'
    tool=dist if args.rebuilt is None else (args.rebuilt/f'{arch}-cao-prel-link-trio').resolve()
    assert tool.read_bytes()==dist.read_bytes()
    def run(exe,data,*args):
        p=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
        return p.returncode,p.stdout
    parts=[]
    for fixture,src in [('app-direct',here/'fixtures/app-direct.S'),('stdlib',sdk/'stdlib/native/armrv/number-uadd.S'),('provider-ro',here/'fixtures/provider-ro.S')]:
        parts.append((src.read_bytes(),abi,(here/'fixtures'/f'{tag}-{fixture}.o').read_bytes()))
    opts=('--author-app','--author-stdlib','--author-provider')
    locks=[lock(machine,i+1,p) for i,p in enumerate(parts)]
    for opt,p,expected in zip(opts,parts,locks):
        assert run(tool,request(p),opt)==(0,expected),(arch,opt)
    p=parts[2][2]
    ss=sections(p)
    rs,ro=next(e for e in ss if e[1][1:3]==(1,2) and e[1][5]==4)
    _,rel=next(e for e in ss if e[1][1]==4)
    at=rel[4]
    patch=struct.unpack_from('<Q',p,at)[0]
    def text(data):
        return next(s for _,s in sections(data) if s[1:3]==(1,6) and s[5])
    a,b,c=(text(x[2]) for x in parts)
    std=(a[5]+b[8]-1)&-b[8]
    ext=(std+b[5]+c[8]-1)&-c[8]
    for bias in (23,24):
        updated=put(p,ro[4],'I',bias)
        pp=(parts[2][0],abi,updated)
        fresh=lock(machine,3,pp)
        assert run(tool,request(pp),opts[2])==(0,fresh)
        rc,image=run(tool,b''.join(locks[:2])+fresh)
        assert rc==0
        assert struct.unpack_from('<H',image,56)==(3,)
        rx,stack,r=tuple(struct.unpack_from('<II6Q',image,64+56*i) for i in range(3))
        boundary=r[2]
        assert boundary%page==0 and boundary>=4096+ext+c[5]
        assert rx==(1,5,0,0x400000,0x400000,boundary,boundary,page)
        assert stack[:2]==(0x6474e551,6)
        assert r==(1,4,boundary,0x400000+boundary,0x400000+boundary,4,4,page)
        assert len(image)==boundary+4 and image[boundary:]==struct.pack('<I',bias)
        site=4096+ext+patch
        assert struct.unpack_from('<i',image,site)==(boundary-site,)
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/'app';exe.write_bytes(image);exe.chmod(0o700)
            for x,y in [(0,0),(9,10),(255,1),(65534,1),(65535,1),(32768,32768)]:
                want=(0,struct.pack('<H',(x+y+bias)&65535)) if x+y<65536 else (6,b'')
                assert run(exe,struct.pack('<HH',x,y))==want,(arch,x,y,bias)
        print(arch,'R-- bias',bias,'ELF SHA-256',sha(image),flush=True)
    prefix=b''.join(locks[:2])
    assert run(tool,prefix+locks[2][:-len(p)]+updated)==(1,b'')
    for bad in [put(p,rs+8,'Q',3),put(p,rs+8,'Q',6),put(p,rs+32,'Q',8),
                put(p,at+16,'q',1),put(p,at+12,'I',0),put(p,at,'Q',c[5]),
                put(p,c[4]+patch,'I',1)]:
        bp=(parts[2][0],abi,bad)
        assert run(tool,request(bp),opts[2])==(1,b'')
        assert run(tool,prefix+lock(machine,3,bp))==(1,b'')
    print(arch,'12 runtime checks / 15 refusals',flush=True)
