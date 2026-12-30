#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Wide raw ELF, shifted real metadata, ar, CMR1 and independent exact locks."""
import argparse,json,struct,subprocess as sp,tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from fixtures import h,members,pack,move,archive
root=Path(__file__).resolve().parents[2];fix=root/'verification/armrv-trio/fixtures'
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--target',choices=('arm64','riscv64'));a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'};abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
def verify(spec):
    t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);tool=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio'
    def run(exe,*args,data=b'',rc=0):
        r=sp.run([q,exe,*args],input=data,capture_output=True,env=env,timeout=180);assert r.returncode==rc,(t,args,r.returncode,r.stderr[:200]);assert rc==0 or not r.stdout;return r.stdout
    def req(s,obj):return struct.pack('<4sIII',b'CBI3',len(s),len(abi),len(obj))+s+abi+obj
    def locked(role,s,obj):return struct.pack('<4sIIIII',b'CBL3',m,role,len(s),len(abi),len(obj))+b''.join(h(x).encode() for x in (s,abi,obj))+s+abi+obj
    def auth(role,obj):
        s=b'wide-elf';got=run(tool,'--author-'+['app','stdlib','provider'][role-1],data=req(s,obj));assert got==locked(role,s,obj);return got
    raw=[(fix/f'{tag}-{name}.o').read_bytes() for name in ('app-direct','stdlib','provider')]
    base=[auth(i+1,o) for i,o in enumerate(raw)];reference=run(tool,data=b''.join(base));cases=[];neg=0
    with tempfile.TemporaryDirectory(prefix='cao-wide-object-') as td:
        exe=Path(td)/'app'
        def check(image,expected):
            exe.write_bytes(image);exe.chmod(0o700);assert run(exe,data=struct.pack('<HH',9,10))==struct.pack('<H',expected);assert run(exe,data=struct.pack('<HH',65535,1),rc=6)==b''
        for n in (65535,65536,65537,131073,1048577):
            objs=[move(o,n) for o in raw]
            records=[auth(i+1,o) for i,o in enumerate(objs)];image=run(tool,data=b''.join(records));assert image==reference;check(image,42)
            assert run(tool,'--classify',data=objs[1])==b'\x02' and run(tool,'--classify',data=objs[2])==b'\x03'
            for i in range(3):
                bad=list(records);z=bytearray(bad[i]);z[-1]^=1;bad[i]=z;run(tool,data=b''.join(bad),rc=1);neg+=1
            cases.append({'raw_elf_bytes_each':n,'section_table_offsets':[struct.unpack_from('<Q',x,40)[0] for x in objs],'record_sha256':list(map(h,records)),'image_sha256':h(image),'result':42})
        original=members((fix/f'{tag}-provider-bundle-3.cmr').read_bytes())
        ref=run(tool,data=base[0]+base[1]+auth(3,pack(original)));wide=[move(x,524289) for x in original]
        for desc,payload in [('wide-members',pack(wide)),('wide-gnu-ar',pack([wide[0],archive(wide[1:])])),('wide-bsd-ar',pack([wide[0],archive(wide[1:],bsd=True)]))]:
            record=auth(3,payload);image=run(tool,data=base[0]+base[1]+record);assert image==ref;check(image,24)
            cases.append({'container':desc,'payload_bytes':len(payload),'member_elf_sizes':list(map(len,wide)),'record_sha256':h(record),'image_sha256':h(image),'result':24})
        for bsd in (False,True):assert run(tool,'--classify',data=archive(wide[1:],bsd))==b'\x04'
        # Preserve the former exact aggregate boundary and exceed it using
        # all 14 structurally permitted provider members.
        many=members((fix/f'{tag}-provider-bundle-14.cmr').read_bytes())
        many_ref=run(tool,data=base[0]+base[1]+auth(3,pack(many)))
        for n in (65536,65537):
            payload=pack([move(o,n) for o in many]);record=auth(3,payload)
            image=run(tool,data=base[0]+base[1]+record);assert image==many_ref;check(image,35)
            cases.append({'container':'14-members','payload_bytes':len(payload),'member_bytes_each':n,'record_sha256':h(record),'image_sha256':h(image),'result':35})
        # Reject bad exact lengths, archive length overflow, shifted metadata
        # outside file, wrong role and non-ELF, without any partial output.
        bad=bytearray(move(raw[2],65537));struct.pack_into('<Q',bad,40,2**64-64)
        arc=bytearray(archive(wide[1:]));arc[8+48:8+58]=b'4294967296'
        invalid=[bad,pack([wide[0],arc]),pack(wide)[:-1],pack(wide)+b'X',b'CMR1'+struct.pack('<II',2,0xffffffff)+wide[0],pack([wide[0],wide[1]])[:64],bytes(65537)]
        for blob in invalid:
            run(tool,'--author-provider',data=req(b'wide-elf',blob),rc=1);neg+=1
            run(tool,data=base[0]+base[1]+locked(3,b'wide-elf',blob),rc=1);neg+=1
        run(tool,'--classify',data=bad,rc=1);neg+=1
        run(tool,'--classify',data=arc,rc=1);neg+=1
        run(tool,'--author-provider',data=struct.pack('<4sIII',b'CBI3',1,len(abi),0xffffffff)+b'X'+abi+b'\x7fELF',rc=1);neg+=1
    return {'target':t,'runtime':'matching QEMU-user','cases':cases,'negative_cases':neg,'path_empty':True,'independent_u32_fields':True}
specs=[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)];specs=[s for s in specs if not a.target or s[0]==a.target]
with ThreadPoolExecutor(max_workers=len(specs)) as ex:rows=list(ex.map(verify,specs))
a.receipt.write_text(json.dumps({'schema':'cao-wide-object-v1','targets':rows},indent=2)+'\n');print(json.dumps(rows),flush=True)
