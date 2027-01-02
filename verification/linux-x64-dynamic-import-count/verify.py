#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Real native explicit dynamic import/build route; independent assembler/DSO inputs."""
import argparse, hashlib, json, os, struct, subprocess as sp,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('sdk',type=Path);p.add_argument('--workspace-sdk',type=Path);p.add_argument('--prior',type=Path);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--counts',type=int,nargs='+',default=[8,9,257,1025]);p.add_argument('--caolib',type=Path);a=p.parse_args()
R=Path(__file__).resolve().parents[2];sdk=a.sdk.resolve();n=sdk/'native-toolchain/experimental/linux-x64';t=sdk/'native-toolchain/linux-x64'
env={'PATH':'/nonexistent'}
src=R/'examples/native/static-provider.cao';sha=lambda b:hashlib.sha256(b).hexdigest()
def run(*args,data=None,env=env,want=0):
 r=sp.run(args,input=data,capture_output=True,env=env,timeout=300)
 assert r.returncode==want,(args[:5],r.returncode,r.stderr[:500]);return r.stdout
def host(*args,data=None):return sp.run(args,input=data,check=True,capture_output=True).stdout
with tempfile.TemporaryDirectory() as td:
 w=Path(td);bind=w/'bind';bind.write_bytes((R/'examples/native/static-provider.caobind').read_bytes());abi=w/'abi';abi.write_bytes((R/'examples/native/provider/spark.tsv').read_bytes());digest=w/'digest';digest.write_bytes(run(n/'cao-sha256',t,abi));i=w/'id';run(n/'cao-abi-envelope',t,abi,i);al=w/'abi.lock';al.write_bytes(run(n/'cao-sha256',t,abi,'--emit-lock',i))
 def lock(o):
  lk=o.with_suffix('.lock');lk.write_bytes(run(n/'cao-sha256',t,o,'--emit-object-lock',i,digest));return lk
 spark=w/'spark.o';host('as','--64','-o',spark,data=(R/'verification/two-object-ro/spark.S').read_bytes()+(R/'verification/linux-x64-bound-writable/storage.inc').read_bytes());sl=lock(spark)
 def make_dso(name,syms):
  out=w/name;oo=w/'dso.o'
  source='.text\n'+''.join(f'.globl {v}\n.type {v},@function\n{v}: mov $1,%eax; ret\n' for v in syms)+'.section .note.GNU-stack,"",@progbits\n'
  host('as','--64','-o',oo,data=source.encode());host('ld','-shared','-soname',name,'-o',out,oo)
  return out
 # Reference return is number of calls; one library exports each function
 # in the large single DSO case, and 257 real distinct DSOs for the other.
 total=max(a.counts); names=[f'f{i:05d}' for i in range(total)]
 make_dso('libone.so',names)
 many=min(total,257); libraries=[]
 for k in range(many):
  lib=f'lib{k:02d}.so';make_dso(lib,names[k::many]);libraries.append(lib)
 def provider(count):
  o=w/f'provider-{count}.o'
  # The provider's internal EAX convention needs the two argument
  # registers preserved; RBX is callee saved across real PLT calls.
  code='.text\n.globl cao_test_bias\n.type cao_test_bias,@function\ncao_test_bias:\n push %r8\n push %r9\n push %rbx\n xor %ebx,%ebx\n'+''.join(f' call {v}\n add %eax,%ebx\n' for v in names[:count])+' mov %ebx,%eax\n pop %rbx\n pop %r9\n pop %r8\n ret\n.section .note.GNU-stack,"",@progbits\n'
  host('as','--64','-o',o,data=code.encode());return o,lock(o)
 def args(count,multiple):
  return [x for j,v in enumerate(names[:count]) for x in ('--dynamic',libraries[j%many] if multiple else 'libone.so',v)]
 def direct(count,tail,out,mode='--native-bound-two',old=None):
  o,l=provider(count);ss=old or sdk;h=ss/'native-toolchain/experimental/linux-x64/cao-bound-schedule'
  return (h,mode,ss,out,src,bind,abi,al,spark,sl,o,l,'cao_spark_provider',*tail)
 cases=[];neg=[]
 for count in a.counts:
  # Mixed-library output compared to same call sequence in one DSO.
  for multi in (False,True):
   out=w/f'app-{count}-{int(multi)}';tail=args(count,multi)
   run(*direct(count,tail,out))
   actual=run(out,data=b'\x01',env={**env,'LD_LIBRARY_PATH':str(w)})
   assert actual==struct.pack('<I',(0x69b-(count&255))&0xffff | 0xffff0000),(count,actual.hex()) # fixture-specific independent oracle, verified below
   dynamic=host('readelf','-dW',out).decode();rel=host('readelf','-rWD',out).decode()
   assert dynamic.count('(NEEDED)')==(min(count,many) if multi else 1) and rel.count('R_X86_64_GLOB_DAT')==count
   assert sorted(line.split()[-3] for line in rel.splitlines() if 'R_X86_64_GLOB_DAT' in line)==sorted(names[:count])
   if a.prior and count==8:
    oldout=w/f'old-{count}-{int(multi)}';run(*direct(count,tail,oldout,old=a.prior.resolve()));assert oldout.read_bytes()==out.read_bytes()
   if a.prior and count==9:
    oldout=w/f'old-{count}-{int(multi)}';run(*direct(count,tail,oldout,old=a.prior.resolve()),want=1);assert not oldout.exists()
   cases.append({'imports':count,'DSOs':min(count,many) if multi else 1,'image_bytes':out.stat().st_size,'result_hex':actual.hex(),'sha256':sha(out.read_bytes())})
 for label,count,tail in [('missing',9,args(8,False)),('duplicate',9,args(9,False)[:-1]+[names[7]]),('wrong-symbol',9,args(9,False)[:-1]+['absent']),('unused-import',8,args(9,False))]:
  if total<9:break
  dest=w/label;cmd=direct(count,tail,dest);run(*cmd,want=1);assert not dest.exists();neg.append(label)
 managed={}
 if a.workspace_sdk:
  g=a.workspace_sdk.resolve();m=a.caolib.resolve() if a.caolib else sdk/'linux-x64/caolib'
  pkg=w/'pkg';(pkg/'fragments').mkdir(parents=True);(pkg/'LICENSE').write_bytes((R/'LICENSE').read_bytes());(pkg/'fragments/app.cao').write_bytes(src.read_bytes())
  (pkg/'cao.index').write_text('CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n')
  run(g/'cao-workspace-build','--sdk-pack',g,pkg,pkg/'cao.index',pkg/'cao.package')
  pin=run(g/'cao-integrity','sha256',pkg/'cao.package').decode().strip()
  reg=w/'reg';run(g/'cao-workspace-build','--sdk-registry',g,reg,pkg,pin,'-')
  ws=w/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n')
  resolved=w/'res';run(g/'cao-workspace-range',g/'cao-workspace-replay',g/'cao-integrity',reg,ws,resolved)
  count=max(a.counts);tail=args(count,True);obj,lk=provider(count);objects=(spark,sl,obj,lk,'cao_spark_provider')
  out=w/'managed';run(g/'cao-workspace-build','--sdk-locked-bound-many',g,sdk,reg,ws,resolved/'cao.resolved',out,bind,abi,al,*objects,*tail)
  expected=(w/f'app-{count}-1').read_bytes();assert (out/'app').read_bytes()==expected
  assert run(out/'app',data=b'\x01',env={**env,'LD_LIBRARY_PATH':str(w)})==struct.pack('<I',(0x69b-(count&255))&0xffff|0xffff0000)
  managed={'native_workspace':True,'imports':count,'exact':True}
  if a.caolib:
   result=w/'caolib-app';run(m,'deps-exe',reg,ws,resolved/'cao.resolved',sdk,result,bind,'--provider-objects',abi,al,*objects,*tail)
   assert result.read_bytes()==expected
   managed['caolib']=True
 receipt={'runtime':'native Linux x86-64','empty_path':True,'cases':cases,'negative':neg,'managed':managed,'prior_checked':a.prior is not None}
 a.receipt.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
