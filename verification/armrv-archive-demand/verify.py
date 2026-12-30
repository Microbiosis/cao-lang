#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native archive extraction order, exact locks, already-defined demands and CPU.
Every fixture is real target ELF; prior and candidate consume identical CBL3.
"""
import argparse,hashlib,json,os,re,statistics,struct,subprocess as sp,sys,tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'verification/armrv-dynamic-tables'))
from fixtures import assemble,counts,fix
# Import archive fixtures directly without the duplicate fixtures module name.
import importlib.util
spec=importlib.util.spec_from_file_location('ar_fixtures',root/'verification/armrv-wide-object/fixtures.py');ar=importlib.util.module_from_spec(spec);spec.loader.exec_module(ar)
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--clang',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();assert __debug__
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';env={'PATH':'/nonexistent'};h=lambda b:hashlib.sha256(b).hexdigest()
def target(spec):
 t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);old=a.baseline.resolve()/f'{t}-trio';new=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio'
 with tempfile.TemporaryDirectory(prefix='cao-archive-demand-') as td:
  d=Path(td);app=(fix/f'{tag}-app-direct.o').read_bytes();flags=[] if isa=='aarch64' else ['-march=rv64im','-mabi=lp64']
  def asm(name,txt):
   s=d/(name+'.S');o=d/(name+'.o');s.write_text(txt);sp.run([a.clang,f'--target={isa}-linux-gnu',*flags,'-c',s,'-o',o],check=True,capture_output=True);return o.read_bytes()
  def leaf(name,k):
   start='' if isa=='aarch64' else '.option norvc\n.option norelax\n'
   ins=f'add w0,w0,#{k}' if isa=='aarch64' else f'addi a0,a0,{k}'
   return asm(name,start+f'.text\n.p2align 2\n.globl {name}\n.type {name},%function\n{name}:\n{ins}\nret\n.size {name},.-{name}\n')
  def provider(n,extra):
   text=(fix/'provider-wide.S').read_text()
   text=re.sub(r'^\.irp n,.*$','.irp n,'+','.join(map(str,range(n))),text,flags=re.M)
   text=text.replace('#define CAO_WIDE_COUNT 48','#define CAO_WIDE_COUNT '+str(n))
   call='bl ' if isa=='aarch64' else 'jal ra,'
   text=text.replace('.endr\n','.endr\n'+''.join(call+x+'\n' for x in extra))
   return asm('provider-'+str(n)+'-'+str(len(extra)),text)
  u=leaf('unused1',9);f=leaf('wanted1',3);g=leaf('wanted2',7);f2=leaf('wanted1',4)
  def run(exe,*args,data=b'',rc=0):
   x=sp.run([q,exe,*args],input=data,capture_output=True,env=env,timeout=300)
   assert x.returncode==rc,(t,exe,args,x.returncode,rc,x.stderr[:200])
   if rc:assert not x.stdout
   return x.stdout
  def lock(role,raw):
   parts=(b'archive-demand',abi,raw)
   return struct.pack('<4sIIIII',b'CBL3',m,role,*map(len,parts))+b''.join(h(x).encode() for x in parts)+b''.join(parts)
  def author(role,raw):
   parts=(b'archive-demand',abi,raw);req=struct.pack('<4sIII',b'CBI3',*map(len,parts))+b''.join(parts)
   a1=run(old,'--author-'+('app','stdlib','provider')[role-1],data=req);a2=run(new,'--author-'+('app','stdlib','provider')[role-1],data=req)
   assert a1==a2==lock(role,raw);return a1
  rows=[]
  def check(n,archives,extras,expected,tag,perf=False,explicit=()):
   s=assemble(a.clang,d,isa,'stdlib-wide',n);pobj=provider(n,extras)
   packet=author(1,app)+author(2,s)+author(3,ar.pack([pobj,*explicit,*archives]))
   before=run(old,data=packet);after=run(new,data=packet);assert before==after
   out=d/'app';out.write_bytes(after);out.chmod(0o755)
   for x,y in ((0,0),(9,10),(100,200)):assert run(out,data=struct.pack('<HH',x,y))==struct.pack('<H',x+y+expected),(t,tag,x,y)
   run(out,data=struct.pack('<HH',65535,1),rc=6)
   row={'profile':tag,'named_imports':len(extras)+n,'already_defined_named_imports':n,'locked_input_sha256':h(packet),'image_sha256':h(after),'result_9_10':19+expected,'object_counts':counts(pobj),'lock_bytes':len(packet)}
   if perf:
    samples={'prior':[],'candidate':[]};inp=d/'input';inp.write_bytes(packet)
    for i in range(5):
     for label,exe in ([('prior',old),('candidate',new)] if i%2==0 else [('candidate',new),('prior',old)]):
      with inp.open('rb') as stream,(d/'out').open('wb') as dst:
       proc=sp.Popen([q,exe],stdin=stream,stdout=dst,stderr=sp.DEVNULL,env=env);_,st,usage=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(st)
      assert proc.returncode==0 and (d/'out').read_bytes()==after
      samples[label].append({'cpu_seconds':usage.ru_utime+usage.ru_stime,'rss_kib':usage.ru_maxrss})
    row['samples']=samples;row['medians']={k:{field:statistics.median(x[field] for x in v) for field in ('cpu_seconds','rss_kib')} for k,v in samples.items()}
   rows.append(row);print(t,tag,row.get('medians'),flush=True)
  # All imports already supplied, then late unresolved symbol after many real members.
  check(16,[ar.archive([u]*16)],[],16,'defined-16x16',True)
  check(512,[ar.archive([u]*257)],[],512,'defined-512x257',True)
  check(512,[ar.archive([u]*256+[f])],['wanted1'],515,'late-512x257',True)
  check(128,[ar.archive([u]*1023+[f])],['wanted1'],131,'late-128x1024',True)
  # Demand order and candidate order differ; GNU/BSD cross-container ordinal wins.
  check(64,[ar.archive([u]*32+[g],False),ar.archive([f,f2],True)],['wanted1','wanted2'],74,'cross-archive-earliest',False)
  check(64,[ar.archive([u]*32+[f2,f,g],False)],['wanted1','wanted2'],75,'reversed-duplicate',False)
  check(64,[ar.archive([f2,u,g],False)],['wanted1','wanted2'],74,'explicit-definition-preferred',False,explicit=(f,))
  s=assemble(a.clang,d,isa,'stdlib-wide',64);v=provider(64,['wanted1']);packet=author(1,app)+author(2,s)+author(3,ar.pack([v,ar.archive([u]*257)]))
  for exe in (old,new):run(exe,data=packet,rc=1)
  bad=bytearray(packet);bad[-1]^=1
  for exe in (old,new):run(exe,data=bad,rc=1)
  return {'target':t,'runtime':'QEMU-user matching ISA; not hardware','baseline_sha256':h(old.read_bytes()),'candidate_sha256':h(new.read_bytes()),'rows':rows,'missing_demand_refused':True,'tamper_refused':True,'path_empty':True}
with ThreadPoolExecutor(max_workers=2) as pool:rows=list(pool.map(target,[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]))
a.receipt.write_text(json.dumps({'schema':'cao-archive-demand-index-v1','targets':rows},indent=2)+'\n')
