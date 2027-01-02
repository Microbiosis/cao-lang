#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual high-index ordinary ELF64 section tables in multi-object and DSO builds."""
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
 def provider(count):
  o=w/f'provider-{count}.o'
  asm(o,''.join(f'.section .note.test{j:05d},"",@progbits\n' for j in range(count-10))+'.section .text.high,"ax",@progbits\n.globl cao_test_bias\n.type cao_test_bias,@function\ncao_test_bias:\n push %r8\n push %r9\n push %rbx\n call high_sections\n pop %rbx\n pop %r9\n pop %r8\n ret\n')
  b=o.read_bytes();assert u(b,60,2)==count
  sh=u(b,40,8);rows=[sh+64*j for j in range(count)]
  sym=next(x for x in rows if u(b,x+4)==2);rela=next(x for x in rows if u(b,x+4)==4)
  code=u(b,rela+44);assert u(b,sym+24,8)>0 and u(b,rows[code]+4)==1 and u(b,rows[code]+8,8)==6
  assert u(b,u(b,sym+24,8)+24+6,2)==code and u(b,rela+40)==(sym-sh)//64
  return o,lock(o),b,{'sections':count,'live_code_index':code,'rela_index':(rela-sh)//64,'symtab_index':(sym-sh)//64,'file_bytes':len(b)}
 high=w/'high.o';asm(high,'.text\n.globl high_sections\n.type high_sections,@function\nhigh_sections: mov $1,%eax; ret\n');hl=lock(high)
 lib=w/'libhigh.so';host('ld','-shared','--hash-style=both','-soname',lib.name,'-o',lib,high);raw=lib.read_bytes();libdigest=sha(raw)
 def direct(obj,tail,out,root=sdk,static=False):
  objects=(spark,sl,*obj,*((high,hl) if static else ()))
  return (root/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound-'+('three' if static else 'two'),root,out,src,bind,abi,al,*objects,'cao_spark_provider',*tail)
 def execute(path,shared=False):
  return run(path,data=b'\1',env={**env,**({'LD_LIBRARY_PATH':str(w)} if shared else {})}).hex()
 cases=[];negative=[];managed={};smallstatic=None;smalldynamic=None
 for count in (64,65,4096,4097,65279):
  o,lk,b,info=provider(count);obj=(o,lk)
  static=w/f'static-{count}';explicit=w/f'explicit-{count}';auto=w/f'auto-{count}';pin=w/f'pin-{count}'
  run(*direct(obj,[],static,static=True));run(*direct(obj,['--dynamic',lib.name,'high_sections'],explicit))
  run(*direct(obj,['--shared',lib],auto));run(*direct(obj,['--shared-pin',lib,libdigest],pin))
  if smallstatic is None:smallstatic=static.read_bytes();smalldynamic=explicit.read_bytes()
  assert static.read_bytes()==smallstatic and explicit.read_bytes()==auto.read_bytes()==pin.read_bytes()==smalldynamic
  sr=execute(static);dr=execute(pin,True);assert sr==dr=='9a06ffff',(sr,dr)
  if a.prior:
   old=w/f'old-{count}';run(*direct(obj,['--shared',lib],old,a.prior.resolve()),want=0 if count==64 else 1)
   assert old.read_bytes()==smalldynamic if count==64 else not old.exists()
  info.update({'static_result':sr,'dynamic_result':dr,'exact_small':True});cases.append(info)
 def reject(label,mutate):
  bb=bytearray(b);mutate(bb);bad=w/('bad-'+label+'.o');bad.write_bytes(bb);bl=lock(bad);target=w/('reject-'+label)
  run(*direct((bad,bl),['--shared',lib],target),want=1);assert not target.exists();negative.append(label)
 reject('zero-count-extended',lambda b:put(b,60,0,2))
 reject('reserved-count',lambda b:put(b,60,0xff00,2))
 reject('short-count',lambda b:put(b,60,3,2))
 reject('out-of-file-table',lambda b:put(b,40,0xfffffffffffffff8,8))
 reject('table-over-header',lambda b:put(b,40,0,8))
 reject('unaligned-table',lambda b:put(b,40,u(b,40,8)+1,8))
 reject('truncated-table',lambda b:b.__delitem__(slice(len(b)-1,len(b))))
 sh=u(b,40,8);rela=sh+info['rela_index']*64;sym=sh+info['symtab_index']*64
 reject('bad-rela-target',lambda b:put(b,rela+44,65279))
 reject('bad-rela-link',lambda b:put(b,rela+40,65279))
 reject('bad-symbol-section',lambda b:put(b,u(b,sym+24,8)+24+6,0xffff,2))
 # real extended section count produced by GNU as, not just header fields.
 ext=w/'extended.o';asm(ext,''.join(f'.section .note.ext{j:05d},"",@progbits\n' for j in range(65280-10))+'.section .text.high,"ax",@progbits\n.globl cao_test_bias\n.type cao_test_bias,@function\ncao_test_bias: call high_sections; ret\n')
 eb=ext.read_bytes();assert u(eb,60,2)==0 and u(eb,u(eb,40,8)+32,8)>=65280
 target=w/'extended-result';run(*direct((ext,lock(ext)),['--shared',lib],target),want=1);assert not target.exists();negative.append('real-extended-count')
 if a.workspace_sdk:
  g=a.workspace_sdk.resolve();pkg=w/'pkg';(pkg/'fragments').mkdir(parents=True);(pkg/'LICENSE').write_bytes((R/'stdlib/source/LICENSE').read_bytes());(pkg/'fragments/app.cao').write_bytes(src.read_bytes());(pkg/'cao.index').write_text('CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n')
  run(g/'cao-workspace-build','--sdk-pack',g,pkg,pkg/'cao.index',pkg/'cao.package')
  pkgdigest=run(g/'cao-integrity','sha256',pkg/'cao.package').decode().strip();reg=w/'reg';run(g/'cao-workspace-build','--sdk-registry',g,reg,pkg,pkgdigest,'-')
  ws=w/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n');resolved=w/'res';run(g/'cao-workspace-range',g/'cao-workspace-replay',g/'cao-integrity',reg,ws,resolved)
  objects=(spark,sl,o,lk)
  for name,objs,tail,expected,shared in [('static',(*objects,high,hl),[],smallstatic,False),('dynamic',objects,['--shared-pin',lib,libdigest],smalldynamic,True)]:
   out=w/('managed-'+name);objects_role=(*objs,'cao_spark_provider')
   run(g/'cao-workspace-build','--sdk-locked-bound-many',g,sdk,reg,ws,resolved/'cao.resolved',out,bind,abi,al,*objects_role,*tail)
   assert (out/'app').read_bytes()==expected and execute(out/'app',shared)=='9a06ffff'
   managed[name]={'native_locked':True}
   if a.caolib:
    for suffix,opts in ([('raw',['--shared',lib]),('pin',tail)] if shared else [('static',tail)]):
     result=w/('caolib-'+suffix);run(a.caolib.resolve(),'deps-exe',reg,ws,resolved/'cao.resolved',sdk,result,bind,'--provider-objects',abi,al,*objects_role,*opts)
     assert result.read_bytes()==expected and execute(result,shared)=='9a06ffff'
    managed[name]['caolib']=True
 receipt={'native_linux_x64':True,'empty_path':True,'cases':cases,'negative':negative,'managed':managed,'prior_checked':bool(a.prior),'extended_numbering_supported':False}
 a.receipt.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
