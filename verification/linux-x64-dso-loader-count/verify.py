#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual high-index loader-view exports in GNU/SysV/both and version definitions."""
import argparse, hashlib, json, subprocess as sp, tempfile
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('sdk',type=Path);p.add_argument('--workspace-sdk',type=Path);p.add_argument('--caolib',type=Path);p.add_argument('--prior',type=Path);p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();R=Path(__file__).resolve().parents[2];sdk=a.sdk.resolve();n=sdk/'native-toolchain/experimental/linux-x64';t=sdk/'native-toolchain/linux-x64';env={'PATH':'/nonexistent'};src=R/'examples/native/static-provider.cao'
sha=lambda b:hashlib.sha256(b).hexdigest()
def run(*args,data=None,env=env,want=0):
 r=sp.run(args,input=data,capture_output=True,env=env,timeout=300)
 assert r.returncode==want,(args[:5],r.returncode,r.stderr[:500]);return r.stdout
def host(*args,data=None):return sp.run(args,input=data,check=True,capture_output=True).stdout
def u(b,o,width=4):return int.from_bytes(b[o:o+width],'little')
def put(b,o,v,width=4):b[o:o+width]=v.to_bytes(width,'little')
def sections(b):
 sh=u(b,40,8);num=u(b,60,2);names=sh+64*u(b,62,2);sn=u(b,names+24,8)
 return {b[sn+u(b,x):].split(b'\0',1)[0].decode(): (u(b,x+24,8),u(b,x+32,8)) for x in range(sh,sh+64*num,64)}
def strip(b):
 put(b,40,0,8);put(b,58,0,2);put(b,60,0,2);put(b,62,0,2)
with tempfile.TemporaryDirectory() as td:
 w=Path(td);bind=w/'bind';bind.write_bytes((R/'examples/native/static-provider.caobind').read_bytes());abi=w/'abi';abi.write_bytes((R/'examples/native/provider/spark.tsv').read_bytes());digest=w/'digest';digest.write_bytes(run(n/'cao-sha256',t,abi));i=w/'id';run(n/'cao-abi-envelope',t,abi,i);al=w/'abi.lock';al.write_bytes(run(n/'cao-sha256',t,abi,'--emit-lock',i))
 def lock(o):
  lk=o.with_suffix('.lock');lk.write_bytes(run(n/'cao-sha256',t,o,'--emit-object-lock',i,digest));return lk
 spark=w/'spark.o';host('as','--64','-o',spark,data=(R/'verification/two-object-ro/spark.S').read_bytes()+(R/'verification/linux-x64-bound-writable/storage.inc').read_bytes());sl=lock(spark)
 def asm(o,source):host('as','--64','-o',o,data=(source+'.section .note.GNU-stack,"",@progbits\n').encode())
 def provider(name,version=None):
  o=w/'provider.o';ref=name if not version else 'requested'
  asm(o,'.text\n'+(f'.symver requested,{name}@{version}\n' if version else '')+f'.globl cao_test_bias\n.type cao_test_bias,@function\ncao_test_bias:\n push %r8\n push %r9\n push %rbx\n call {ref}\n pop %rbx\n pop %r9\n pop %r8\n ret\n')
  return o,lock(o)
 def direct(obj,tail,out,root=sdk):
  return (root/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound-two',root,out,src,bind,abi,al,spark,sl,*obj,'cao_spark_provider',*tail)
 cases=[];negative=[];managed={};managed_cases=[]
 def exercise(lib,b,sym,version=None,prior=True):
  raw=bytearray(b);strip(raw);lib.write_bytes(raw);obj=provider(sym,version)
  explicit=['--dynamic',lib.name,sym]
  out=w/'explicit';auto=w/'auto';pin=w/'pin'
  for x in (out,auto,pin):x.unlink(missing_ok=True)
  if not version:run(*direct(obj,explicit,out))
  else:
   # Explicit public declarations are unversioned. Use a real one-definition
   # DSO with the identical SONAME and version name as a separate oracle.
   small=w/'small';small.mkdir();smalllib=small/lib.name;smallmap=small/'ver.map';smallmap.write_text(f'{version} {{ global: {sym}; }};\n')
   host('ld','-shared','--hash-style=both','-soname',lib.name,'--version-script='+str(smallmap),'-o',smalllib,w/'versions.o')
   run(*direct(obj,['--shared',smalllib],out,a.prior.resolve() if a.prior else sdk))
  run(*direct(obj,['--shared',lib],auto));run(*direct(obj,['--shared-pin',lib,sha(raw)],pin))
  assert out.read_bytes()==auto.read_bytes()==pin.read_bytes()
  actual=run(pin,data=b'\1',env={**env,'LD_LIBRARY_PATH':str(w)})
  assert actual.hex()=='9a06ffff',actual.hex()
  if prior and a.prior:
   bad=w/'prior';bad.unlink(missing_ok=True);run(*direct(obj,['--shared',lib],bad,a.prior.resolve()),want=1);assert not bad.exists()
  info={'file':lib.name,'bytes':len(raw),'name':sym,'version':version,'result':actual.hex(),'exact':True}
  return obj,info,bytearray(raw),out.read_bytes()
 def reject(label,lib,raw,obj,off,value,width=4):
  b=bytearray(raw);put(b,off,value,width);bad=w/('bad-'+label+'.so');bad.write_bytes(b);target=w/('reject-'+label)
  run(*direct(obj,['--shared',bad],target),want=1);assert not target.exists();negative.append(label)
 huge=w/'huge.o'
 asm(huge,'.text\n'+''.join(f'.globl f{i:05d}\n.type f{i:05d},@function\nf{i:05d}: mov $1,%eax; ret\n' for i in range(300000)))
 for style in ('gnu','sysv','both'):
  lib=w/f'lib{style}.so';host('ld','-shared','--hash-style='+style,'-soname',lib.name,'-o',lib,huge)
  b=lib.read_bytes();sec=sections(b);so,ss=sec['.dynsym'];st,_=sec['.dynstr'];index=ss//24-1;assert index>65536
  nm=b[st+u(b,so+24*index):].split(b'\0',1)[0].decode()
  obj,info,raw,expected=exercise(lib,b,nm);info.update({'style':style,'symbol_count':ss//24,'symbol_index':index});cases.append(info)
  if style=='both':managed_cases.append((lib,nm,None,raw,expected))
  if '.gnu.hash' in sec:
   h,_=sec['.gnu.hash'];bo=h+16+8*u(b,h+8);nb=u(b,h);info['gnu_buckets']=nb
   reject(style+'-bad-bloom',lib,raw,obj,h+8,0x80000000)
   reject(style+'-bad-first',lib,raw,obj,h+4,0xffffffff)
   reject(style+'-bad-bucket-span',lib,raw,obj,h,0xffffffff)
   reject(style+'-bad-bucket-index',lib,raw,obj,bo+4*(nb-1),0xffffffff)
  if '.hash' in sec:
   h,_=sec['.hash'];info['sysv_buckets']=u(b,h);reject(style+'-bad-nbucket',lib,raw,obj,h,0xffffffff)
   reject(style+'-bad-nchain',lib,raw,obj,h+4,0xffffffff)
   reject(style+'-bad-index',lib,raw,obj,h+8,0xffffffff)
   if style=='both':reject(style+'-hash-disagreement',lib,raw,obj,h+4,u(b,h+4)+1)
 # Real high version index, not a patched synthetic table.
 lib=w/'libversions.so';oo=w/'versions.o';vs=w/'versions.map'
 asm(oo,'.text\n.globl high_version\n.type high_version,@function\nhigh_version: mov $1,%eax; ret\n')
 vs.write_text(''.join(f'V{i:04d} {{}};\n' for i in range(1,2051))+'V2051 { global: high_version; };\n')
 host('ld','-shared','--hash-style=both','-soname',lib.name,'--version-script='+str(vs),'-o',lib,oo)
 b=lib.read_bytes();sec=sections(b);so,ss=sec['.dynsym'];st,_=sec['.dynstr'];v,_=sec['.gnu.version'];vd,_=sec['.gnu.version_d']
 j=next(j for j in range(1,ss//24) if b[st+u(b,so+24*j):].split(b'\0',1)[0]==b'high_version')
 vi=u(b,v+2*j,2)&0x7fff;assert vi>2048
 obj,info,raw,expected=exercise(lib,b,'high_version','V2051');info.update({'version_index':vi,'version_definitions':2052});cases.append(info);managed_cases.append((lib,'high_version','V2051',raw,expected))
 reject('verdef-zero-next',lib,raw,obj,vd+16,0)
 second=vd+u(b,vd+16);reject('verdef-duplicate',lib,raw,obj,second+4,u(b,vd+4,2),2)
 reject('verdef-bad-aux',lib,raw,obj,second+12,0xffffffff)
 reject('verdef-missing-index',lib,raw,obj,v+2*j,0x7fff,2)
 if a.workspace_sdk:
  g=a.workspace_sdk.resolve();pkg=w/'pkg';(pkg/'fragments').mkdir(parents=True);(pkg/'LICENSE').write_bytes((R/'stdlib/source/LICENSE').read_bytes());(pkg/'fragments/app.cao').write_bytes(src.read_bytes());(pkg/'cao.index').write_text('CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n')
  run(g/'cao-workspace-build','--sdk-pack',g,pkg,pkg/'cao.index',pkg/'cao.package')
  pkgdigest=run(g/'cao-integrity','sha256',pkg/'cao.package').decode().strip();reg=w/'reg';run(g/'cao-workspace-build','--sdk-registry',g,reg,pkg,pkgdigest,'-')
  ws=w/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n');resolved=w/'res';run(g/'cao-workspace-range',g/'cao-workspace-replay',g/'cao-integrity',reg,ws,resolved)
  for lib,sym,version,raw,expected in managed_cases:
   obj=provider(sym,version);tail=['--shared-pin',lib,sha(raw)];objects=(spark,sl,*obj,'cao_spark_provider');out=w/('managed-'+lib.name)
   run(g/'cao-workspace-build','--sdk-locked-bound-many',g,sdk,reg,ws,resolved/'cao.resolved',out,bind,abi,al,*objects,*tail);assert (out/'app').read_bytes()==expected
   assert run(out/'app',data=b'\1',env={**env,'LD_LIBRARY_PATH':str(w)}).hex()=='9a06ffff'
   managed[lib.name]={'native_locked':True}
   if a.caolib:
    for name,tail in [('raw',['--shared',lib]),('pin',tail)]:
     result=w/('caolib-'+name+'-'+lib.name);run(a.caolib.resolve(),'deps-exe',reg,ws,resolved/'cao.resolved',sdk,result,bind,'--provider-objects',abi,al,*objects,*tail);assert result.read_bytes()==expected
    managed[lib.name]['caolib_raw_and_pin']=True
 receipt={'native_linux_x64':True,'empty_path':True,'cases':cases,'negative':negative,'managed':managed,'prior_checked':bool(a.prior)}
 a.receipt.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
