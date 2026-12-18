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
parser.add_argument('--provider-dependency',action='store_true')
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
    provider='provider-stdlib' if args.provider_dependency else 'provider-ro'
    for fixture,src in [('app-direct',here/'fixtures/app-direct.S'),('stdlib',sdk/'stdlib/native/armrv/number-uadd.S'),(provider,here/'fixtures'/f'{provider}.S')]:
        parts.append((src.read_bytes(),abi,(here/'fixtures'/f'{tag}-{fixture}.o').read_bytes()))
    opts=('--author-app','--author-stdlib','--author-provider')
    locks=[lock(machine,i+1,p) for i,p in enumerate(parts)]
    for opt,p,expected in zip(opts,parts,locks):
        assert run(tool,request(p),opt)==(0,expected),(arch,opt)
    p=parts[2][2]
    ss=sections(p)
    rs,ro=next(e for e in ss if e[1][1:3]==(1,2) and e[1][5]==4)
    _,rel=next(e for e in ss if e[1][1]==4)
    relocations=list(range(rel[4],rel[4]+rel[5],24))
    kind=lambda offset:struct.unpack_from('<I',p,offset+8)[0]
    at=next(i for i in relocations if kind(i)==(261 if machine==183 else 57))
    direct=None
    if args.provider_dependency:
        direct=next(i for i in relocations if kind(i)==(283 if machine==183 else 17))
        assert len(relocations)==2
    else:
        assert len(relocations)==1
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
        if direct is not None:
            callsite=struct.unpack_from('<Q',p,direct)[0]+ext
            ins=struct.unpack_from('<I',image,4096+callsite)[0]
            if machine==183:
                assert ins>>26==0b100101
                imm=ins&0x3ffffff
                delta=(imm-(1<<26) if imm&(1<<25) else imm)*4
            else:
                assert ins&0xfff==0xef
                imm=((ins>>31)<<20)|(((ins>>21)&0x3ff)<<1)|(((ins>>20)&1)<<11)|(ins&0xff000)
                delta=imm-(1<<21) if imm&(1<<20) else imm
            assert delta<0 and callsite+delta==std,(arch,delta,callsite,std)
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/'app';exe.write_bytes(image);exe.chmod(0o700)
            for x,y in [(0,0),(9,10),(255,1),(65534,1),(65535,1),(32768,32768)]:
                want=(0,struct.pack('<H',(x+y+bias)&65535)) if x+y<65536 else (6,b'')
                assert run(exe,struct.pack('<HH',x,y))==want,(arch,x,y,bias)
        print(arch,'R-- bias',bias,'ELF SHA-256',sha(image),flush=True)
    if direct is not None:
        original=parts[1][2]
        place=b[4]+(20 if machine==183 else 28)
        assert struct.unpack_from('<I',original,place)[0]==(0x2a0203e0 if machine==183 else 0x00028513)
        altered=put(original,place,'I',0x11000440 if machine==183 else 0x00128513)
        modified=(parts[1][0]+b'\n/* proof fixture: success result plus one */\n',abi,altered)
        fresh_std=lock(machine,2,modified)
        assert run(tool,request(modified),opts[1])==(0,fresh_std)
        assert run(tool,locks[0]+locks[1][:-len(original)]+altered+locks[2])==(1,b'')
        rc,image=run(tool,locks[0]+fresh_std+locks[2])
        assert rc==0
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/'dependency';exe.write_bytes(image);exe.chmod(0o700)
            # A single standard call would add just one. The third-party
            # provider calls the very same independently relocked library.
            assert run(exe,struct.pack('<HH',9,10))==(0,struct.pack('<H',44))
        print(arch,'standard-library relock observed by both callers: 42 -> 44',flush=True)
    prefix=b''.join(locks[:2])
    assert run(tool,prefix+locks[2][:-len(p)]+updated)==(1,b'')
    defects=[put(p,rs+8,'Q',3),put(p,rs+8,'Q',6),put(p,rs+32,'Q',8),
                put(p,at+16,'q',1),put(p,at+12,'I',0),put(p,at,'Q',c[5]),
                put(p,c[4]+patch,'I',1)]
    if direct is not None:
        call=struct.unpack_from('<Q',p,direct)[0]
        defects.extend([put(p,direct+12,'I',0),put(p,direct+16,'q',4),
                        put(p,direct,'Q',patch),put(p,c[4]+call,'I',0)])
    for bad in defects:
        bp=(parts[2][0],abi,bad)
        assert run(tool,request(bp),opts[2])==(1,b'')
        assert run(tool,prefix+lock(machine,3,bp))==(1,b'')
    print(arch,'12 runtime checks /',1+2*len(defects),'refusals',flush=True)
