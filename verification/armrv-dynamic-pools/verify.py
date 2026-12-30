#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual widened loaded text and RO/RW/NOBITS, local and cross-object."""
import argparse,hashlib,json,struct,subprocess as sp,tempfile,os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[2];here=Path(__file__).resolve().parent;fix=root/'verification/armrv-trio/fixtures'
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--clang',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();assert __debug__
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';env={'PATH':'/nonexistent'}
def h(b):return hashlib.sha256(b).hexdigest()
def bundle(*items):return b'CMR1'+struct.pack('<I',len(items))+b''.join(struct.pack('<I',len(x))+x for x in items)
def sections(o):
    sh=struct.unpack_from('<Q',o,40)[0];nn,si=struct.unpack_from('<HH',o,60)
    rs=[struct.unpack_from('<IIQQQQIIQQ',o,sh+64*i) for i in range(nn)];r=rs[si];names=o[r[4]:r[4]+r[5]]
    return {names[r[0]:].split(b'\0',1)[0].decode():(sh+64*i,r,i) for i,r in enumerate(rs)}
def symbol(o,name):
    ss=sections(o);s=ss['.symtab'][1];rows=list(ss.values());st=next(x[1] for x in rows if x[2]==s[6]);names=o[st[4]:st[4]+st[5]]
    for off in range(s[4],s[4]+s[5],24):
        n=struct.unpack_from('<I',o,off)[0]
        if names[n:].split(b'\0',1)[0].decode()==name:return off
    raise ValueError(name)
def mutate(o,at,fmt,value):
    b=bytearray(o);struct.pack_into('<'+fmt,b,at,value);return bytes(b)
def verify(spec):
    t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);tool=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio'
    def run(exe,*args,data=b'',rc=0):
        r=sp.run([q,exe,*args],input=data,capture_output=True,env=env,timeout=180);assert r.returncode==rc,(t,args,r.returncode,r.stderr[:200]);assert rc==0 or not r.stdout;return r.stdout
    def lock(role,o):
        s=b'dynamic-pools';return struct.pack('<4sIIIII',b'CBL3',m,role,len(s),len(abi),len(o))+b''.join(h(x).encode() for x in (s,abi,o))+s+abi+o
    def author(role,o,rc=0):
        s=b'dynamic-pools';req=struct.pack('<4sIII',b'CBI3',len(s),len(abi),len(o))+s+abi+o
        out=run(tool,'--author-'+['app','stdlib','provider'][role-1],data=req,rc=rc)
        if not rc:assert out==lock(role,o)
        return out
    raw=[(fix/f'{tag}-{k}.o').read_bytes() for k in ('app-direct','stdlib')];prefix=author(1,raw[0])+author(2,raw[1]);rows=[];neg=0
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        def asm(name,**defs):
            out=d/(name+'.o');flags=[] if t=='arm64' else ['-march=rv64im','-mabi=lp64']
            f=here/('data.S' if name.startswith('data') else 'provider.S')
            sp.run([a.clang,f'--target={isa}-linux-gnu',*flags,*[f'-D{k}={v}' for k,v in defs.items()],'-c',f,'-o',out],check=True,capture_output=True)
            return out.read_bytes()
        def check(image,n,pad):
            exe=d/'app';exe.write_bytes(image);exe.chmod(0o700)
            for x,y in ((9,10),(0,0),(1000,2000)):
                assert run(exe,data=struct.pack('<HH',x,y))==struct.pack('<H',x+y+67),(t,n,pad)
            run(exe,data=struct.pack('<HH',65535,1),rc=6)
            ph=[struct.unpack_from('<II6Q',image,64+56*i) for i in range(struct.unpack_from('<H',image,56)[0])]
            loads={x[1]:x for x in ph if x[0]==1};assert set(loads)=={4,5,6}
            rx,ro,rw=[loads[k] for k in (5,4,6)]
            assert rx[5]>=4096+pad and ro[5]>=n and rw[5]>=n and rw[6]>=rw[5]+n
            assert rx[2]+rx[5]<=ro[2] and ro[2]+ro[5]<=rw[2] and len(image)==rw[2]+rw[5]
            return {'rx_file':rx[5],'ro_file':ro[5],'rw_file':rw[5],'rw_memory':rw[6]}
        for n,pad in ((4095,4092),(4096,4096),(4097,4100),(8193,8192),(131073,131072),(1048577,1048576)):
            more={'LONG_CALL':1} if pad>=1048576 else {}
            local=asm('local',SIZE=n,PAD=pad,**more);record=author(3,local);image=run(tool,data=prefix+record);seg=check(image,n,pad)
            cross=asm('cross',SIZE=n,PAD=pad,CROSS_DATA=1,**more);data=asm('data',SIZE=n)
            assert run(tool,'--classify',data=data)==b'\x04'
            b=bundle(cross,data);other=run(tool,data=prefix+author(3,b));check(other,n,pad)
            rows.append({'each_pool_bytes':n,'actual_padding_code_bytes':pad,'local_object_bytes':len(local),'cross_packet_bytes':len(b),'local_image_sha256':h(image),'cross_image_sha256':h(other),'segments':seg,'application_result':86})
        # Local extent is known during authoring; external extent is verified
        # when an independently authorized symbol definition is resolved.
        local_bad=asm('local_bad',SIZE=8193,PAD=8192,CELL=8192)
        author(3,local_bad,1);neg+=1
        cross_bad=asm('cross_bad',SIZE=8193,PAD=8192,CELL=8192,CROSS_DATA=1)
        bad=bundle(cross_bad,asm('data',SIZE=8193));run(tool,data=prefix+author(3,bad),rc=1);neg+=1
        local=asm('local',SIZE=8193,PAD=8192);bs=sections(local)['.bss.wide'][0];sym=symbol(local,'wide_bss')
        for length in (0x100000000,0xffffffffffffffff):
            bad=mutate(local,bs+32,'Q',length);author(3,bad,1);neg+=1
        # A valid single U32 NOBITS pool fits representation, but its combined
        # image layout cannot fit after text/RO/RW. Refuse before output.
        bad=mutate(mutate(local,bs+32,'Q',0xffffffff),sym+16,'Q',0xffffffff)
        run(tool,data=prefix+author(3,bad),rc=1);neg+=1
        # Branch encodings still enforce architectural span constraints.
        bad=asm('far_bad',SIZE=8193,PAD=65536 if t=='arm64' else 1048576,RANGE_BAD=1)
        run(tool,data=prefix+author(3,bad),rc=1);neg+=1
        bad=asm('pair_bad',SIZE=8193,PAD=4096,PAIR_BAD=1)
        author(3,bad,1);neg+=1
    return {'target':t,'runtime':'matching QEMU-user','cases':rows,'negative_cases':neg,'path_empty':True,'u32_layout_checks':True,'u16_normalized_pair_distance_checked':True}
with ThreadPoolExecutor(max_workers=2) as ex:rows=list(ex.map(verify,[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]))
a.receipt.write_text(json.dumps({'schema':'cao-armrv-dynamic-pools-v1','targets':rows},indent=2)+'\n');print(json.dumps(rows),flush=True)
