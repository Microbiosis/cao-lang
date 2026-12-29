#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test independent CBL3 author/link wide source framing and hash correctness."""
import argparse, hashlib, json, struct, subprocess as sp, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[2];fix=root/'verification/armrv-trio/fixtures'
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--target',choices=('arm64','riscv64'));a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'}
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
def h(b):return hashlib.sha256(b).hexdigest()
def one(t,isa,tag,m):
    q=a.qemu.resolve()/('qemu-'+isa);link=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio'
    objects=[(fix/f'{tag}-{k}.o').read_bytes() for k in ('app-direct','stdlib','provider-stdlib')]
    roles=['app','stdlib','provider']
    def run(*args,data=b'',rc=0):
        r=sp.run([q,*args],input=data,capture_output=True,env=env,timeout=300)
        assert r.returncode==rc,(t,args,r.returncode,r.stderr[:200]);return r.stdout
    def req(s,o):return struct.pack('<4sIII',b'CBI3',len(s),len(abi),len(o))+s+abi+o
    def author(role,src,obj):
        real=run(link,'--author-'+roles[role],data=req(src,obj))
        exact=struct.pack('<4sIIIII',b'CBL3',m,role+1,len(src),len(abi),len(obj))+b''.join(h(x).encode() for x in (src,abi,obj))+src+abi+obj
        assert real==exact
        return real
    def link_records(records,rc=0):return run(link,data=b''.join(records),rc=rc)
    refs=[author(i,b'old source',obj) for i,obj in enumerate(objects)]
    reference=link_records(refs)
    sizes=(65535,65536,65537,131073,1048577,16777217)
    rows=[]
    with tempfile.TemporaryDirectory(prefix='cao-cbl3-wide-') as tmp:
        f=Path(tmp)/'app';f.write_bytes(reference);f.chmod(0o755)
        assert run(f,data=struct.pack('<HH',9,10))==struct.pack('<H',42)
        for n in sizes:
            # Each role is independently widened; all other ABI and ELF bytes remain exact.
            i=sizes.index(n)%3
            src=(bytes(range(256))*((n+255)//256))[:n]
            rec=author(i,src,objects[i]);records=refs.copy();records[i]=rec
            assert link_records(records)==reference
            bad=bytearray(rec);bad[216+n-1]^=1;records[i]=bytes(bad)
            assert not link_records(records,1)
            records[i]=rec[:-1];assert not link_records(records,1)
            assert not run(link,'--author-'+roles[i],data=req(src,objects[i])+b'X',rc=1)
            rows.append({'bytes':n,'role':roles[i],'sha256':h(src),'record_sha256':h(rec),'linked_image_sha256':h(reference)})
        # U32 source length at the representation edge with a truncated body:
        # neither arithmetic wrap nor a partial CBL3 record is accepted.
        for n in (0,0xffffffb8,0xffffffff):
            malformed=struct.pack('<4sIII',b'CBI3',n,len(abi),len(objects[0]))+b'X'
            assert not run(link,'--author-app',data=malformed,rc=1)
        # Wrong role/target and a trailing byte after valid records still fail.
        assert not link_records([refs[1],refs[0],refs[2]],1)
        bad=bytearray(refs[0]);struct.pack_into('<I',bad,4,243 if m==183 else 183)
        assert not link_records([bytes(bad),*refs[1:]],1)
        assert not run(link,data=b''.join(refs)+b'X',rc=1)
    return {'target':t,'runtime':'matching QEMU-user','path_empty':True,'cases':rows,'negative_cases':len(rows)*3+6,'actual_exit_value':42,'U32_edge_truncated_only':True}
pairs=[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)];pairs=[x for x in pairs if not a.target or x[0]==a.target]
with ThreadPoolExecutor(max_workers=len(pairs)) as ex:results=list(ex.map(lambda x:one(*x),pairs))
a.receipt.write_text(json.dumps({'schema':'cao-armrv-wide-cbl3-v1','targets':results},indent=2)+'\n')
print(json.dumps(results),flush=True)
