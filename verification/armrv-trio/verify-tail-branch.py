#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native fixed-image tail branches: ABI entry, local and cross-object targets."""
import argparse,hashlib,struct,subprocess,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
p=argparse.ArgumentParser()
p.add_argument('qemu_dir',type=Path)
p.add_argument('--target',choices=('arm64','riscv64'),required=True)
p.add_argument('--link',type=Path)
a=p.parse_args();arm=a.target=='arm64'
q=a.qemu_dir/('qemu-aarch64' if arm else 'qemu-riscv64')
tool=a.link or ROOT/f'native-toolchain/experimental/linux-{a.target}/cao-prel-link-trio'
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
tag='arm' if arm else 'rv';machine=183 if arm else 243
roles=['app','stdlib','provider']
parts=[((HERE/'fixtures'/f'{tag}-{r}-tail-object.cao').read_bytes(),abi,(HERE/'fixtures'/f'{tag}-{r}-tail.o').read_bytes()) for r in roles]
def run(exe,data,*args):
    r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=120)
    return r.returncode,r.stdout
def request(parts):return struct.pack('<4sIII',b'CBI3',*map(len,parts))+b''.join(parts)
def lock(i,parts):
    return struct.pack('<4sIIIII',b'CBL3',machine,i+1,*map(len,parts))+b''.join(hashlib.sha256(b).hexdigest().encode() for b in parts)+b''.join(parts)
def author(i,parts):
    expected=lock(i,parts)
    assert run(tool,request(parts),'--author-'+roles[i])==(0,expected)
    return expected
def sections(data):
    sh=struct.unpack_from('<Q',data,40)[0];n,st=struct.unpack_from('<HH',data,60)
    hs=[struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i) for i in range(n)]
    ns=data[hs[st][4]:hs[st][4]+hs[st][5]]
    return {ns[h[0]:].split(b'\0')[0].decode():h for h in hs}
def mutate(data,at,format,value):
    b=bytearray(data);struct.pack_into('<'+format,b,at,value);return bytes(b)
locks=[author(i,p) for i,p in enumerate(parts)]
provider=parts[2][2];po=sections(provider)['.rodata'][4]
upgrade=author(2,parts[2][:2]+(mutate(provider,po,'I',24),))
with tempfile.TemporaryDirectory() as d:
    exe=Path(d)/'app'
    images=[]
    for records,bias in [(locks,33),(locks[:2]+[upgrade],34),(locks,33)]:
        rc,img=run(tool,b''.join(records));assert rc==0
        images.append(img);exe.write_bytes(img);exe.chmod(0o700)
        for x,y in [(0,0),(9,10),(255,1),(1000,1000),(65500,5)]:
            assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535)),(a.target,x,y)
        assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
        assert run(exe,b'')==(1,b'')
    assert images[0]==images[2] and images[0]!=images[1]
    if not arm:
        alternate=locks.copy()
        for i,name in ((1,'.text.add_entry'),(2,'.text.provider_extra')):
            raw=parts[i][2]
            at=sections(raw)['.rela'+name][4]
            alternate[i]=author(i,parts[i][:2]+(mutate(raw,at+8,'I',18),))
        # CALL and CALL_PLT encode identical fixed-image pairs.
        assert run(tool,b''.join(alternate))==(0,images[0])
bad=[]
for i,name in enumerate(('.text.calc','.text.add_entry','.text.provider_extra')):
    raw=parts[i][2];sec=sections(raw);at=sec[name][4];rel=sec['.rela'+name][4]
    typ=struct.unpack_from('<I',raw,rel+8)[0]
    assert typ==(282 if arm else (17 if i==0 else 19))
    assert struct.unpack_from('<I',raw,at)[0]==(0x14000000 if arm else (0x6f if i==0 else 0x317))
    bad.extend([(i,mutate(raw,rel+16,'q',4)),(i,mutate(raw,rel+12,'I',0))])
    if arm:
        # JUMP26 with BL opcode, and CALL26 with B opcode, both invalid.
        bad.extend([(i,mutate(raw,at,'I',0x94000000)),(i,mutate(raw,rel+8,'I',283)),(i,mutate(raw,at,'I',0x14000001))])
    elif i==0:
        bad.extend([(i,mutate(raw,at,'I',0x16f)),(i,mutate(raw,at,'I',0x10006f))])
    else:
        bad.extend([(i,mutate(raw,at,'I',0x297)),(i,mutate(raw,at+4,'I',0x300e7)),(i,mutate(raw,at+4,'I',0x130067))])
for i,raw in bad:
    changed=parts[i][:2]+(raw,)
    assert run(tool,request(changed),'--author-'+roles[i])==(1,b''),(a.target,i,'author')
    rec=locks.copy();rec[i]=lock(i,changed)
    assert run(tool,b''.join(rec))==(1,b''),(a.target,i,'replay')
print(f'{a.target}: local, fixed ABI and independent tail branches, 21 run checks, {len(bad)*2} malformed author/replay refusals, upgrade and old replay')
