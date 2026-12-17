# SPDX-License-Identifier: MIT
"""Run both native author/link/app paths and check what bytes were relocated."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import struct
import subprocess
import tempfile

here=Path(__file__).resolve().parent
root=here.parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--rebuilt',type=Path)
args=p.parse_args()
abi=b'cao-abi-v1\nprovider(u32)->u32\n'
def emit(magic,fields,data):
    return struct.pack('<4s'+'I'*len(fields),magic,*fields)+data
def author(*parts):
    return emit(b'CBI2',list(map(len,parts)),b''.join(parts))
def lock(machine,role,*parts):
    return emit(b'CBL2',[machine,role,*map(len,parts)],
                b''.join(sha256(x).hexdigest().encode() for x in parts)+b''.join(parts))
def read32(x,p):
    return struct.unpack_from('<I',x,p)[0]
def read64(x,p):
    return struct.unpack_from('<Q',x,p)[0]
def fields(obj):
    base=read64(obj,40)
    n=struct.unpack_from('<H',obj,60)[0]
    sh=[struct.unpack_from('<IIQQQQIIQQ',obj,base+64*i) for i in range(n)]
    text=next(i for i,s in enumerate(sh) if s[1]==1 and s[2]==6 and s[5])
    sym=next(s for s in sh if s[1]==2)
    rel=next((s for s in sh if s[1]==4 and s[7]==text),None)
    return base,sh,text,sym,rel
def put(obj,fmt,off,x):
    a=bytearray(obj)
    struct.pack_into('<'+fmt,a,off,x)
    return bytes(a)
def flip(x,p):
    return x[:p]+bytes([x[p]^1])+x[p+1:]
def snapshot(tag,role):
    p=here/'fixtures'/f'{tag}-{role}'
    return (p.with_suffix('.S').read_bytes(),abi,p.with_suffix('.o').read_bytes())

for target,isa,tag,machine in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]:
    q=Path(os.environ.get('QEMU_BIN_DIR','/usr/bin'))/f'qemu-{isa}'
    dist=root/f'native-toolchain/experimental/linux-{target}/cao-prel-link-pair'
    tool=dist
    if args.rebuilt:
        tool=(args.rebuilt/f'{target}-cao-prel-link-pair').resolve()
        assert tool.read_bytes()==dist.read_bytes()
    def run(exe,data=b'',*cli):
        return subprocess.run([q,exe,*cli],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=30)
    def minted(role, parts):
        result=run(tool,author(*parts),'--author-'+('app' if role==1 else 'provider'))
        expected=lock(machine,role,*parts)
        assert (result.returncode,result.stdout)==(0,expected),(target,role,result.returncode,result.stderr)
        return result.stdout

    app=snapshot(tag,'app')
    provider=snapshot(tag,'provider')
    lapp=minted(1,app)
    lprov=minted(2,provider)
    abase,asec,ati,asy,arela=fields(app[2])
    pbase,psec,pti,psy,prela=fields(provider[2])
    assert arela and not prela
    start,rsite=asec[ati][4],read64(app[2],arela[4])
    pp,ps,align=psec[pti][4],psec[pti][5],psec[pti][8]
    app_size=asec[ati][5]
    dst=(app_size+align-1)&~(align-1)
    def actual(pobj,frames,answer):
        result=run(tool,frames)
        assert result.returncode==0,(target,result.returncode,result.stderr)
        image=result.stdout
        assert image[:4]==b'\x7fELF' and len(image)==4096+dst+ps
        assert read64(image,24)==0x401000 and read32(image,68)==5
        assert read32(image,4096+rsite)==dst-rsite
        assert image[4096:4096+rsite]==app[2][start:start+rsite]
        assert image[4096+app_size:4096+dst]==bytes(dst-app_size)
        assert image[4096+dst:]==pobj[pp:pp+ps]
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'app'
            out.write_bytes(image)
            out.chmod(0o700)
            assert run(out).returncode==answer
        return sha256(image).hexdigest()

    initial=actual(provider[2],lapp+lprov,42)
    oldword=read32(provider[2],pp)
    changed=put(provider[2],'I',pp,oldword+(1<<(10 if machine==183 else 20)))
    changed_parts=(provider[0].replace(b'23',b'24'),abi,changed)
    fresh=minted(2,changed_parts)
    updated=actual(changed,lapp+fresh,43)
    alt=243 if machine==183 else 183
    assert initial!=updated

    provider_def=psy[4]+psy[5]-24
    duplicate=bytearray(provider[2])
    duplicate[psy[4]+24:psy[4]+48]=provider[2][provider_def:provider_def+24]
    symbol=read32(app[2],arela[4]+12)
    target_symbol=asy[4]+24*symbol
    provider_name=read32(provider[2],provider_def)
    pn=psec[psy[6]][4]+provider_name
    app_bad=[flip(app[2],arela[4]+8), flip(app[2],arela[4]+12),
             flip(app[2],arela[4]+16), put(app[2],'Q',arela[4],app_size),
             flip(app[2],start+rsite), flip(app[2],target_symbol+5),
             put(app[2],'H',target_symbol+6,ati)]
    prov_bad=[bytes(duplicate),flip(provider[2],pn),flip(provider[2],provider_def+4),
              put(provider[2],'H',provider_def+6,0),
              put(provider[2],'Q',pbase+64*pti+48,3),
              put(provider[2],'Q',pbase+64*pti+24,len(provider[2]))]
    bad=[lapp, lprov, lprov+lapp, lapp+lapp, app[2]+provider[2], lapp+lprov+b'x',
         lapp+lprov[:-1], flip(lapp,24)+lprov, flip(lapp,88)+lprov, lapp+flip(lprov,152),
         lapp+flip(lprov,216),lapp+flip(lprov,216+len(provider[0])),
         lapp+lprov[:-len(changed)]+changed, lock(alt,1,*app)+lprov, lapp+lock(alt,2,*provider),
         lapp+lock(machine,2,provider[0],flip(abi,11),provider[2])]
    standalone=[]
    for role,mutations,snap in [(1,app_bad,app),(2,prov_bad,provider)]:
        for obj in mutations:
            parts=snap[:2]+(obj,)
            record=lock(machine,role,*parts)
            bad.append(record+lprov if role==1 else lapp+record)
            standalone.append((role,parts))
    for i,frame in enumerate(bad):
        result=run(tool,frame)
        assert (result.returncode,result.stdout)==(1,b''),(target,i,result.returncode)
    for i,(role,parts) in enumerate(standalone):
        result=run(tool,author(*parts),'--author-'+('app' if role==1 else 'provider'))
        assert (result.returncode,result.stdout)==(1,b''),(target,'author',i,result.returncode)
    print(target,'two separately authored objects; PREL32',dst-rsite,'exit 42/43;',
          len(bad)+len(standalone),'rejected; ELF SHA256',initial,updated)
