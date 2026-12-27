# SPDX-License-Identifier: MIT
"""Drive three native locks, two independent relocations and both library calls."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import struct
import subprocess
import tempfile

here=Path(__file__).resolve().parent
root=here.parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--rebuilt',type=Path)
args=parser.parse_args()
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
def packet(magic,nums,data):
    return struct.pack('<4s'+'I'*len(nums),magic,*nums)+data
def req(*p):
    return packet(b'CBI3',list(map(len,p)),b''.join(p))
def lock(m,role,*p):
    return packet(b'CBL3',[m,role,*map(len,p)],b''.join(sha256(x).hexdigest().encode() for x in p)+b''.join(p))
def read(data,at,fmt):
    return struct.unpack_from('<'+fmt,data,at)[0]
def put(data,at,fmt,val):
    buf=bytearray(data)
    struct.pack_into('<'+fmt,buf,at,val)
    return bytes(buf)
def flip(data,at):
    return data[:at]+bytes([data[at]^1])+data[at+1:]
def sections(data):
    sh,n=read(data,40,'Q'),read(data,60,'H')
    return [struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i) for i in range(n)]
def info(obj):
    ss=sections(obj)
    txt=next(i for i,s in enumerate(ss) if s[1:3]==(1,6) and s[5])
    sy=next(s for s in ss if s[1]==2)
    st=ss[sy[6]]
    syms={}
    for i in range(1,sy[5]//24):
        off=sy[4]+24*i
        name=st[4]+read(obj,off,'I')
        syms[i]=(obj[name:obj.index(b'\0',name)],off)
    rela=next((s for s in ss if s[1]==4 and s[7]==txt and s[5]), None)
    return ss[txt],syms,rela
def align(x,n):
    return (x+n-1)&-n

for arch,isa,tag,machine in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]:
    q=Path(os.environ.get('QEMU_BIN_DIR','/usr/bin'))/f'qemu-{isa}'
    dist=root/f'native-toolchain/experimental/linux-{arch}/cao-prel-link-trio'
    tool=dist
    if args.rebuilt:
        tool=(args.rebuilt/f'{arch}-cao-prel-link-trio').resolve()
        assert tool.read_bytes()==dist.read_bytes()
    def run(exe,data,*opt):
        return subprocess.run([q,exe,*opt],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=30)
    def read_parts(role):
        source=(root/'stdlib/native/armrv/number-uadd.S') if role=='stdlib' else here/'fixtures'/f'{role}.S'
        return (source.read_bytes(),abi,(here/'fixtures'/f'{tag}-{role}.o').read_bytes())
    roles=['app','stdlib','provider']
    inputs=[read_parts(x) for x in roles]
    binaries=[p[2] for p in inputs]
    def author(i,parts):
        want=lock(machine,i+1,*parts)
        got=run(tool,req(*parts),'--author-'+roles[i])
        assert (got.returncode,got.stdout)==(0,want),(arch,roles[i],got.returncode,got.stderr)
        return want
    records=[author(i,p) for i,p in enumerate(inputs)]
    tx, symbols, reloc=info(binaries[0])
    stdt, stdsym, stdrel=info(binaries[1])
    ext, extsym, extrel=info(binaries[2])
    assert stdrel is extrel is None and reloc[5]==48
    std_at=align(tx[5],stdt[8])
    ext_at=align(std_at+stdt[5],ext[8])
    starts={b'cao_number_uadd':std_at,b'provider':ext_at}
    words={}
    for i in range(2):
        r=reloc[4]+24*i
        name,_=symbols[read(binaries[0],r+12,'I')]
        site=read(binaries[0],r,'Q')
        words[site]=starts[name]-site
    assert len(words)==2
    def image(frames,minusplus):
        linked=run(tool,b''.join(frames))
        assert linked.returncode==0,(arch,'link',linked.returncode,linked.stderr)
        data=linked.stdout
        assert data[:4]==b'\x7fELF' and len(data)==4096+ext_at+ext[5]
        actual=bytearray(data[4096:4096+tx[5]])
        for off,delta in words.items():
            assert read(actual,off,'I')==delta
            struct.pack_into('<I',actual,off,0)
        assert bytes(actual)==binaries[0][tx[4]:tx[4]+tx[5]]
        assert data[4096+std_at:4096+std_at+stdt[5]]==binaries[1][stdt[4]:stdt[4]+stdt[5]]
        assert data[4096+tx[5]:4096+std_at]==bytes(std_at-tx[5])
        assert data[4096+std_at+stdt[5]:4096+ext_at]==bytes(ext_at-std_at-stdt[5])
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/'app';exe.write_bytes(data);exe.chmod(0o700)
            for a,b in [(0,0),(9,10),(255,1),(65534,1),(255,256),(31,53),(32768,32767),
                        (65535,1),(65535,65535),(32768,32768),(32769,32768)]:
                got=run(exe,struct.pack('<HH',a,b))
                expected=(0,struct.pack('<H',(a+b+minusplus)&65535)) if a+b<65536 else (6,b'')
                assert (got.returncode,got.stdout)==expected,(arch,a,b,got.returncode,got.stdout)
            assert (run(exe,b'\x00\x00').returncode)==1
        return sha256(data).hexdigest()

    base=image(records,23)
    at=ext[4]
    changed=put(binaries[2],at,'I',read(binaries[2],at,'I')+(1<<(10 if machine==183 else 20)))
    fresh=author(2,(inputs[2][0].replace(b'23',b'24'),abi,changed))
    revised=image(records[:2]+[fresh],24)
    assert revised!=base

    a,b,c=records
    wrong=[b+a+c,a+c+b,a+b,a+b+b,b''.join(records)+b'\x00',a+b+c[:-1],
           flip(a,4)+b+c,a+flip(b,88)+c,a+b+flip(c,152),
           a+b+c[:-len(changed)]+changed,a+lock(machine,2,inputs[1][0],flip(abi,31),binaries[1])+c]
    app=binaries[0]; ro=reloc[4]
    defects=[
        (0,put(app,ro+24,'Q',read(app,ro,'Q'))), # overlapping patches
        (0,put(app,ro+36,'I',read(app,ro+12,'I'))), # both refer to same symbol
        (0,flip(app,ro+8)),(0,flip(app,ro+40)),
        (0,flip(app,tx[4]+read(app,ro,'Q'))),
        (1,flip(binaries[1],next(off+4 for key,off in stdsym.values() if key==b'cao_number_uadd'))),
        (2,put(binaries[2],next(off+6 for key,off in extsym.values() if key==b'provider'),'H',0)),
        (1,binaries[2]),(2,binaries[1]),
    ]
    for i,obj in defects:
        parts=inputs[i][:2]+(obj,)
        new=records[:]
        new[i]=lock(machine,i+1,*parts)
        wrong.append(b''.join(new))
        rejected=run(tool,req(*parts),'--author-'+roles[i])
        assert (rejected.returncode,rejected.stdout)==(1,b''),(arch,'author',i,rejected.returncode)
    for i,bad in enumerate(wrong):
        rejected=run(tool,bad)
        assert (rejected.returncode,rejected.stdout)==(1,b''),(arch,'link-negative',i,rejected.returncode)
    # Direct-call application from independent assembly, accepted only with a
    # canonical call placeholder and the locked defined target.
    direct_parts=((here/'fixtures'/'app-direct.S').read_bytes(),abi,
                  (here/'fixtures'/f'{tag}-app-direct.o').read_bytes())
    direct=direct_parts[2]
    dr=author(0,direct_parts)
    dt,ds,rr=info(direct)
    std0=align(dt[5],stdt[8])
    ext0=align(std0+stdt[5],ext[8])
    direct_targets={b'cao_number_uadd':std0,b'provider':ext0}
    rela=rr[4]
    assert rr[5]==48
    link=run(tool,dr+b+c)
    assert link.returncode==0,(arch,'direct link',link.returncode,link.stderr)
    image_bytes=link.stdout
    assert len(image_bytes)==4096+ext0+ext[5]
    patched=bytearray(image_bytes[4096:4096+dt[5]])
    expected_type=283 if machine==183 else 17
    for j in range(2):
        ri=rela+24*j
        site=read(direct,ri,'Q')
        assert read(direct,ri+8,'I')==expected_type
        target=direct_targets[ds[read(direct,ri+12,'I')][0]]
        ins=read(patched,site,'I')
        if machine==183:
            assert ins>>26==0b100101
            x=ins&0x3ffffff
            delta=(x-(1<<26) if x&(1<<25) else x)*4
        else:
            assert ins&0xfff==0xef
            x=((ins>>31)<<20)|(((ins>>21)&0x3ff)<<1)|(((ins>>20)&1)<<11)|(ins&0xff000)
            delta=x-(1<<21) if x&(1<<20) else x
        assert site+delta==target,(arch,site,delta,target)
        struct.pack_into('<I',patched,site,0x94000000 if machine==183 else 0xef)
    assert bytes(patched)==direct[dt[4]:dt[4]+dt[5]]
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'direct';exe.write_bytes(image_bytes);exe.chmod(0o700)
        for x,y in [(0,0),(9,10),(256,0),(65534,1),(1,65535),(65535,65535)]:
            got=run(exe,struct.pack('<HH',x,y))
            want=(0,struct.pack('<H',(x+y+23)&65535)) if x+y<65536 else (6,b'')
            assert (got.returncode,got.stdout)==want,(arch,'direct run',x,y,got)
        assert run(exe,b'').returncode==1
    site=read(direct,rela,'Q')
    defects_direct=[
       put(direct,dt[4]+site,'I',0x14000000 if machine==183 else 0x13), # invalid for this relocation; RV JAL x0 is now a supported tail branch
       flip(direct,dt[4]+site+(0 if machine==183 else 3)), # nonzero embedded immediate
       put(direct,rela+16,'q',4), # addend not part of this contract
       put(direct,rela,'Q',dt[5]), # outside application code
       put(direct,rela+8,'I',expected_type+1), # unknown relocation
    ]
    for defect in defects_direct:
        parts=direct_parts[:2]+(defect,)
        for data, opt in [(req(*parts),('--author-app',)),(lock(machine,1,*parts)+b+c,())]:
            result=run(tool,data,*opt)
            assert (result.returncode,result.stdout)==(1,b''),(arch,'direct reject',result)
    print(arch,'direct calls / 7 runs / 10 refusals;',sha256(image_bytes).hexdigest())
    print(arch,'3 object locks / 2 relocations /',24,'runs /',len(wrong)+len(defects),'refusals;',base,revised)

    mult=((here/'fixtures/app-multi.S').read_bytes(),abi,
          (here/'fixtures'/f'{tag}-app-multi.o').read_bytes())
    obj=mult[2]; mt,ms,mr=info(obj); r=mr[4]
    assert mr[5]==72
    assert [read(obj,r+24*j+8,'I') for j in range(3)]==[283 if machine==183 else 19]*3
    assert [ms[read(obj,r+24*j+12,'I')][0] for j in range(3)]==[b'cao_number_uadd',b'provider',b'provider']
    app_lock=author(0,mult)
    pl=c
    if machine==243:
        provider=((here/'fixtures/provider-stdlib.S').read_bytes(),abi,
                  (here/'fixtures/rv-provider-long.o').read_bytes())
        pl=author(2,provider)
    linked=run(tool,app_lock+b+pl)
    assert linked.returncode==0,(arch,linked.stderr)
    with tempfile.TemporaryDirectory() as d:
        exe=Path(d)/'multi';exe.write_bytes(linked.stdout);exe.chmod(0o700)
        for data,error,output in [
          (struct.pack('<HH',9,10),0,struct.pack('<H',65)),
          (bytes(4),0,struct.pack('<H',46)),
          (struct.pack('<HH',65535,1),6,b''),
          (b'',1,b''),
        ]:
            got=run(exe,data)
            assert (got.returncode,got.stdout)==(error,output),(arch,data,got)
    site=read(obj,r,'Q')
    negatives=[
        put(obj,r+24,'Q',site), # repeated target is fine, overlapping sites are not
        put(obj,r+16,'q',4),    # nonzero addend outside the bounded contract
        flip(obj,mt[4]+site+(4 if machine==243 else 0)), # bad CALL placeholder
    ]
    if machine==243:
        negatives.extend([
            put(obj,r+8,'I',51), # R_RISCV_RELAX is not supported
            put(obj,r,'Q',mt[5]-4), # two-word fixup may not straddle text end
        ])
    for bad in negatives:
        parts=mult[:2]+(bad,)
        for data, opt in [(req(*parts),('--author-app',)),(lock(machine,1,*parts)+b+pl,())]:
            result=run(tool,data,*opt)
            assert (result.returncode,result.stdout)==(1,b''),(arch,'multi reject',result)
    print(arch,'repeated provider call and standard call / 4 runs /',2*len(negatives),'refusals')
