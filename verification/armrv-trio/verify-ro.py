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
group=parser.add_mutually_exclusive_group()
group.add_argument('--provider-dependency',action='store_true')
group.add_argument('--pool',action='store_true')
group.add_argument('--named',action='store_true')
group.add_argument('--writable',action='store_true')
group.add_argument('--bss',action='store_true')
args=parser.parse_args()
if args.bss: args.writable=True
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
    provider='provider-bss' if args.bss else 'provider-rw' if args.writable else 'provider-stdlib' if args.provider_dependency else 'provider-ro-named' if args.named else 'provider-ro-pool' if args.pool else 'provider-ro'
    length,bias_offset,mult=(16,8,2) if args.pool or args.named else (4,0,1)
    if args.writable: mult=3 if args.bss else 2
    app='app-multi' if args.writable else 'app-direct'
    for fixture,src in [(app,here/'fixtures'/f'{app}.S'),('stdlib',sdk/'stdlib/native/armrv/number-uadd.S'),(provider,here/'fixtures'/f'{provider}.S')]:
        parts.append((src.read_bytes(),abi,(here/'fixtures'/f'{tag}-{fixture}.o').read_bytes()))
    opts=('--author-app','--author-stdlib','--author-provider')
    locks=[lock(machine,i+1,p) for i,p in enumerate(parts)]
    for opt,p,expected in zip(opts,parts,locks):
        assert run(tool,request(p),opt)==(0,expected),(arch,opt)
    p=parts[2][2]
    ss=sections(p)
    rs,ro=next(e for e in ss if e[1][1:3]==(1,2) and e[1][5]==length)
    rw_head,rw=next(e for e in ss if e[1][1:3]==(1,3) and e[1][5]==4) if args.writable else (None,None)
    bs_head,bs=next(e for e in ss if e[1][1:3]==(8,3) and e[1][5]==4096) if args.bss else (None,None)
    _,rel=next(e for e in ss if e[1][1]==4)
    relocations=list(range(rel[4],rel[4]+rel[5],24))
    kind=lambda offset:struct.unpack_from('<I',p,offset+8)[0]
    sites=[i for i in relocations if kind(i)==(261 if machine==183 else 57)]
    assert len(sites)==mult
    at=sites[0]
    direct=None
    if args.provider_dependency:
        direct=next(i for i in relocations if kind(i)==(283 if machine==183 else 17))
        assert len(relocations)==2
    else:
        assert len(relocations)==mult
    patch=struct.unpack_from('<Q',p,at)[0]
    def text(data):
        return next(s for _,s in sections(data) if s[1:3]==(1,6) and s[5])
    a,b,c=(text(x[2]) for x in parts)
    std=(a[5]+b[8]-1)&-b[8]
    ext=(std+b[5]+c[8]-1)&-c[8]
    for bias in (23,24):
        updated=put(p,(rw if args.writable else ro)[4]+bias_offset,'I',bias)
        pp=(parts[2][0],abi,updated)
        fresh=lock(machine,3,pp)
        assert run(tool,request(pp),opts[2])==(0,fresh)
        rc,image=run(tool,b''.join(locks[:2])+fresh)
        assert rc==0
        assert struct.unpack_from('<H',image,56)==(4 if args.writable else 3,)
        rx,stack,r=tuple(struct.unpack_from('<II6Q',image,64+56*i) for i in range(3))
        boundary=r[2]
        assert boundary%page==0 and boundary>=4096+ext+c[5]
        assert rx==(1,5,0,0x400000,0x400000,boundary,boundary,page)
        assert stack[:2]==(0x6474e551,6)
        assert r==(1,4,boundary,0x400000+boundary,0x400000+boundary,length,length,page)
        assert image[boundary:boundary+length]==updated[ro[4]:ro[4]+length]
        if args.writable:
            rwload=struct.unpack_from('<II6Q',image,64+56*3)
            writable=rwload[2]
            assert writable%page==0 and writable>=boundary+length
            assert rwload==(1,6,writable,0x400000+writable,0x400000+writable,4,32+4096 if args.bss else 4,page)
            assert image[writable:]==updated[rw[4]:rw[4]+4]
        else:
            assert len(image)==boundary+length
        targets=(8,12) if args.named else [bias_offset]*mult
        for index,(fix,target) in enumerate(zip(sites,targets)):
            site=4096+ext+struct.unpack_from('<Q',p,fix)[0]
            assert struct.unpack_from('<i',image,site)==((writable+32+4092 if args.bss and index==2 else writable if args.writable and index else boundary)+target-site,)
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
            pairs=[(0,0),(9,10),(255,1),(65534,1),(65535,1),(32768,32768)]
            if args.writable: pairs.append((9,10)) # a second process starts with the same counter
            for x,y in pairs:
                want=(0,struct.pack('<H',(x+y+(2*(7+bias)+1+int(args.bss) if args.writable else bias+29 if args.named else mult*bias))&65535)) if x+y<65536 else (6,b'')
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
    defects=[put(p,rs+8,'Q',7),put(p,rs+8,'Q',6),put(p,rs+32,'Q',4097),
                put(p,at+16,'q',1),put(p,at+12,'I',0),put(p,at,'Q',c[5]),
                put(p,c[4]+patch,'I',1)]
    if direct is not None:
        call=struct.unpack_from('<Q',p,direct)[0]
        defects.extend([put(p,direct+12,'I',0),put(p,direct+16,'q',4),
                        put(p,direct,'Q',patch),put(p,c[4]+call,'I',0)])
    if args.pool or args.named:
        sy=next(e[1] for e in ss if e[1][1]==2)
        sym=sy[4]+24*struct.unpack_from('<I',p,at+12)[0]
        defects.extend([put(p,sites[1],'Q',patch), put(p,sym+8,'Q',length),
                        put(p,sym+8,'Q',length-1)]) # object extent exceeds its data section
        if args.named:
            second=sy[4]+24*struct.unpack_from('<I',p,sites[1]+12)[0]
            assert second!=sym
            defects.extend([put(p,second,'I',struct.unpack_from('<I',p,sym)[0]),
                            put(p,second+8,'Q',bias_offset), put(p,second+4,'B',0x12),
                            put(p,second+16,'Q',8)])
    if args.writable:
        defects.extend([put(p,rw_head+8,'Q',7),put(p,rw_head+4,'I',7),
                        put(p,sites[1]+12,'I',struct.unpack_from('<I',p,at+12)[0]),
                        put(p,sites[1],'Q',patch)])
    if args.bss:
        defects.extend([put(p,bs_head+32,'Q',0x100000000),put(p,bs_head+48,'Q',3),
                        put(p,sites[2]+12,'I',struct.unpack_from('<I',p,at+12)[0])])
    for bad in defects:
        bp=(parts[2][0],abi,bad)
        assert run(tool,request(bp),opts[2])==(1,b'')
        assert run(tool,prefix+lock(machine,3,bp))==(1,b'')
    print(arch,2*len(pairs),'runtime checks /',1+2*len(defects),'refusals',flush=True)
