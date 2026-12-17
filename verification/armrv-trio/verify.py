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
    print(arch,'3 object locks / 2 relocations /',24,'runs /',len(wrong)+len(defects),'refusals;',base,revised)
