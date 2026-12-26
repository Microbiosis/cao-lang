#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native fixed-image conditional branches: taken and untaken branches to ABI, local and cross-object targets."""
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
parts=[((HERE/'fixtures'/f'{tag}-{r}-conditional-object.cao').read_bytes(),abi,(HERE/'fixtures'/f'{tag}-{r}-conditional.o').read_bytes()) for r in roles]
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
# Exercise alternate condition and register-width encodings with the same
# false/true test structure. All comparisons use zero against zero.
variant_runs=0
variants=[(4,5),(6,7)] if not arm else [(0,0)]
for falsefun,truefun in variants:
    alternate=locks.copy()
    for i,name in enumerate(('.text.calc','.text.add_entry','.text.provider_extra')):
        raw=parts[i][2];sec=sections(raw);at=sec[name][4];rel=sec['.rela'+name][4]
        if arm and i==1:continue
        for j in range(2):
            slot=at+struct.unpack_from('<Q',raw,rel+24*j)[0]
            word=struct.unpack_from('<I',raw,slot)[0]
            if arm:word|=0x80000000 # XZR / bit 32 rather than WZR / bit 0
            else:word=(word&~0x7000)|((falsefun if j==0 else truefun)<<12)
            raw=mutate(raw,slot,'I',word)
        alternate[i]=author(i,parts[i][:2]+(raw,))
    rc,image=run(tool,b''.join(alternate));assert rc==0
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'variant';exe.write_bytes(image);exe.chmod(0o700)
        for x,y in ((0,0),(9,10),(255,1),(1000,1000),(65500,5)):
            assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+33)&65535))
            variant_runs+=1
        assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
        assert run(exe,b'')==(1,b'');variant_runs+=2
bad=[]
for i,name in enumerate(('.text.calc','.text.add_entry','.text.provider_extra')):
    raw=parts[i][2];sec=sections(raw);at=sec[name][4];rel=sec['.rela'+name][4]
    typ=struct.unpack_from('<I',raw,rel+8)[0]
    assert typ==((279 if i==2 else 280) if arm else 16)
    # Both relocations require canonical zero immediate, named function,
    # zero addend, and the correct instruction class and condition.
    for j in range(2):
        row=rel+j*24
        slot=at+struct.unpack_from('<Q',raw,row)[0]
        word=struct.unpack_from('<I',raw,slot)[0]
        bad.extend([(i,mutate(raw,row+16,'q',4)),(i,mutate(raw,row+12,'I',0)),
                    (i,mutate(raw,slot,'I',word|(32 if arm else 128))),
                    (i,mutate(raw,slot,'I',0x94000000 if arm else 0xef)),
                    (i,mutate(raw,row+8,'I',282 if arm else 17))])
        if i==1 or not arm:
            bad.append((i,mutate(raw,slot,'I',(word&~15)|14 if arm else (word&~0x7000)|0x2000)))
    bad.append((i,mutate(raw,rel+24,'Q',struct.unpack_from('<Q',raw,rel)[0])))
for i,raw in bad:
    changed=parts[i][:2]+(raw,)
    assert run(tool,request(changed),'--author-'+roles[i])==(1,b''),(a.target,i,'author')
    rec=locks.copy();rec[i]=lock(i,changed)
    assert run(tool,b''.join(rec))==(1,b''),(a.target,i,'replay')

# Independently construct valid padded app and stdlib code pools, so the
# app->stdlib conditional target is well beyond RV's signed branch range.
# No executable is emitted on a valid-lock but unrepresentable relocation.
def padded(raw,name,count):
    b=bytearray(raw);sh=struct.unpack_from('<Q',b,40)[0]
    n,st=struct.unpack_from('<HH',b,60)
    hs=[struct.unpack_from('<IIQQQQIIQQ',b,sh+64*i) for i in range(n)]
    names=b[hs[st][4]:hs[st][4]+hs[st][5]]
    idx=next(i for i,h in enumerate(hs) if names[h[0]:].split(b'\0')[0].decode()==name)
    h=hs[idx];payload=b[h[4]:h[4]+h[5]]
    off=(len(b)+3)&~3;b.extend(bytes(off-len(b)));b.extend(payload);b.extend(bytes(count-len(payload)))
    struct.pack_into('<QQ',b,sh+idx*64+24,off,count)
    return bytes(b)
if not arm:
    padded_app=padded(parts[0][2],'.text.app_branch_trap',3600)
    padded_std=padded(parts[1][2],'.text.add_impl',3600)
    wide=[author(0,parts[0][:2]+(padded_app,)),author(1,parts[1][:2]+(padded_std,)),locks[2]]
    assert run(tool,b''.join(wide))==(1,b''),'conditional displacement overflow'
    overflow=1
else:
    # Ten additional members, all valid and uniquely named, keep the
    # final TSTBR14 within range before padding; nine 3900-byte code
    # pools then move it more than 32 KiB from the same stdlib target.
    raw=(HERE/'fixtures/arm-provider-bundle-10.cmr').read_bytes()
    at=8;members=[]
    for i in range(struct.unpack_from('<I',raw,4)[0]):
        size=struct.unpack_from('<I',raw,at)[0];at+=4
        members.append(raw[at:at+size]);at+=size
    assert at==len(raw) and len(members)==10
    far=(HERE/'fixtures/arm-conditional-far.o').read_bytes()
    def bundle(extra):
        objs=[parts[2][2],*extra,far]
        return b'CMR1'+struct.pack('<I',len(objs))+b''.join(struct.pack('<I',len(x))+x for x in objs)
    near=author(2,parts[2][:2]+(bundle(members[1:]),))
    assert run(tool,b''.join(locks[:2])+near)[0]==0
    wide=author(2,parts[2][:2]+(bundle([padded(m,'.text',3900) for m in members[1:]]),))
    assert run(tool,b''.join(locks[:2])+wide)==(1,b''),'TSTBR14 displacement overflow'
    overflow=1
print(f'{a.target}: taken and untaken conditional branches, {21+variant_runs} runs, {len(bad)*2} malformed author/replay refusals, {overflow} layout overflow refusal, upgrade and old replay')
