#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Dynamic selected objects, against the exact preceding CMR1 generation."""
import argparse, hashlib, json, os, shutil, statistics, struct, subprocess as sp, sys, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[2];fix=root/'verification/armrv-trio/fixtures'
sys.path.insert(0,str(root/'verification/armrv-wide-object'))
from fixtures import pack,archive
sys.path.insert(0,str(root/'verification/armrv-wide-cmr1'))
from emit import source
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--clang',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--managed',action='store_true');p.add_argument('--target',choices=('arm64','riscv64'));a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'};abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';h=lambda x:hashlib.sha256(x).hexdigest()
def task(spec):
 t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);old=a.baseline.resolve()/f'{t}-trio';dist=root/f'native-toolchain/experimental/linux-{t}';new=dist/'cao-prel-link-trio'
 app=(fix/f'{tag}-app-direct.o').read_bytes();std=(fix/f'{tag}-stdlib.o').read_bytes()
 def run(*cmd,data=b'',rc=0):
  r=sp.run([str(x) for x in cmd],input=data,capture_output=True,env=env,timeout=2400)
  assert r.returncode==rc,(t,cmd,r.returncode,rc,r.stderr[:200])
  if rc:assert not r.stdout
  return r.stdout
 def req(raw,sc):return struct.pack('<4sIII',b'CBI3',len(sc),len(abi),len(raw))+sc+abi+raw
 def record(role,raw,sc):return struct.pack('<4sIIIII',b'CBL3',m,role,len(sc),len(abi),len(raw))+b''.join(h(x).encode() for x in (sc,abi,raw))+sc+abi+raw
 def author(tool,role,raw,sc=b'selected-vector'):
  out=run(q,tool,'--author-'+('app','stdlib','provider')[role-1],data=req(raw,sc));assert out==record(role,raw,sc);return out
 with tempfile.TemporaryDirectory(prefix='cao-selected-') as td:
  d=Path(td);prefix=author(new,1,app)+author(new,2,std);assert prefix==author(old,1,app)+author(old,2,std)
  def chain(n):
   objs=[]
   for i in range(n):
    dst=d/f'part{i}.o';args=[f'-DENTRY={("provider" if not i else "helper"+str(i))}',f'-DLEAF=3' if i==n-1 else f'-DCALLEE=helper{i+1}']
    sp.run([str(a.clang),f'--target={isa}-linux-gnu',*(['-march=rv64im','-mabi=lp64'] if isa=='riscv64' else []),*args,'-c',str(fix/'provider-bundle.S'),'-o',str(dst)],check=True,capture_output=True)
    objs.append(dst.read_bytes())
   return objs
  exe=d/'app';rows=[];negative=0;managed_raw=None
  for n in (3,14,15,31,63,64,127):
   objs=chain(n);raw=pack(objs);r=author(new,3,raw);image=run(q,new,data=prefix+r)
   if n<=14:assert r==author(old,3,raw) and run(q,old,data=prefix+r)==image
   else:run(q,old,'--author-provider',data=req(raw,b'selected-vector'),rc=1);run(q,old,data=prefix+r,rc=1)
   # Reverse archive ordering; demand must pull each unique unresolved name.
   ar=pack([objs[0],archive(objs[:0:-1],True)]);ra=author(new,3,ar);assert run(q,new,data=prefix+ra)==image
   if n<=14:assert run(q,old,data=prefix+author(old,3,ar))==image
   else:assert ra==author(old,3,ar);run(q,old,data=prefix+ra,rc=1)
   # App + standard + n provider-side pieces. All n functions execute.
   exe.write_bytes(image);exe.chmod(0o755)
   for x,y in ((9,10),(0,0),(100,200)):assert run(q,exe,data=struct.pack('<HH',x,y))==struct.pack('<H',x+y+n+2)
   run(q,exe,data=struct.pack('<HH',65535,1),rc=6)
   rows.append({'selected':n+2,'explicit_bytes':len(raw),'archive_bytes':len(ar),'image_sha256':h(image),'result_9_10':n+21,'old_accepted':n<=14})
   if n==15:managed_raw=raw;managed_image=image
   if n==14:shared_input=prefix+r;shared_image=image
   if n==63:
    for bad in (pack(objs[:-1]),pack(objs+[objs[-1]]),pack([objs[0],archive(objs[1:-1])])):
     run(q,new,data=prefix+author(new,3,bad),rc=1);negative+=1
    for bad in (raw[:-1],raw+b'X',raw[:4]+struct.pack('<I',0xffffffff)+raw[8:]):
     run(q,new,'--author-provider',data=req(bad,b'bad'),rc=1);run(q,new,data=prefix+record(3,bad,b'bad'),rc=1);negative+=2
    corrupt=bytearray(r);corrupt[-1]^=1;run(q,new,data=prefix+corrupt,rc=1);negative+=1
  inp=d/'input';inp.write_bytes(shared_input);samples={'prior':[],'candidate':[]}
  for i in range(5):
   for label,tool in ([('prior',old),('candidate',new)] if i%2==0 else [('candidate',new),('prior',old)]):
    with inp.open('rb') as stream,(d/'out').open('wb') as out:
     proc=sp.Popen([q,tool],stdin=stream,stdout=out,stderr=sp.DEVNULL,env=env);_,st,u=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(st)
    assert proc.returncode==0 and (d/'out').read_bytes()==shared_image
    samples[label].append({'cpu_seconds':u.ru_utime+u.ru_stime,'rss_kib':u.ru_maxrss})
  row={'target':t,'runtime':'matching QEMU-user; not physical hardware','baseline_sha256':h(old.read_bytes()),'candidate_sha256':h(new.read_bytes()),'profiles':rows,'negative_cases':negative,'shared_workload_samples':samples,'medians':{k:{f:statistics.median(x[f] for x in v) for f in ('cpu_seconds','rss_kib')} for k,v in samples.items()},'path_empty':True}
  print(t,rows,row['medians'],flush=True)
  if a.managed:
   sources=[source(app),source(std),source(managed_raw)];payloads=[app,std,managed_raw];frames=[author(new,i+1,x,s) for i,(x,s) in enumerate(zip(payloads,sources))]
   assert run(q,new,data=b''.join(frames))==managed_image
   sdk=d/'sdk';sdk.mkdir();reg=d/'registry';reg.mkdir();lic=(root/'LICENSE').read_bytes()
   for name in ('cao-workspace-sdk','cao-workspace-build','cao-workspace-replay','cao-workspace-integrity','cao-workspace-range','cao-prel-link-trio'):shutil.copy2(dist/name,sdk/name)
   shutil.copy2(root/f'bootstrap/linux-{t}/cao',sdk/'compiler')
   for i,(name,src) in enumerate(zip(('app','stdlib','provider'),sources)):
    loc=reg/name;(loc/'fragments').mkdir(parents=True);(loc/'LICENSE').write_bytes(lic);(loc/'fragments/emit.cao').write_bytes(src)
    (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\temit\t{h(src)}\n')
    if not i:(loc/'cao.deps').write_text('CAO-DEPS\t1\nrequire\tstdlib\t1.0.0\nrequire\tprovider\t1.0.0\n')
   (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{x}\t1.0.0\t{x}\n' for x in ('app','stdlib','provider')))
   ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\n'+''.join(f'use\t{x}\tfragment\temit\n' for x in ('app','stdlib','provider')))
   contract=d/'abi';contract.write_bytes(abi);entry=[q,sdk/'cao-workspace-sdk','--runner',q]
   first=d/'fresh';run(*entry,'--fresh',sdk,reg,ws,contract,first);assert (first/'app').read_bytes()==managed_image
   recs=[first/(x+'.cbl3') for x in ('app','stdlib','provider')];assert [x.read_bytes() for x in recs]==frames
   replay=d/'replay';run(*entry,'--replay',sdk,reg,ws,first,replay);assert (replay/'app').read_bytes()==managed_image
   host=root/'linux-x64/caolib';dep=d/'dep';run(host,'deps-lock',reg,ws,dep);assert dep.read_bytes()==(first/'cao.resolved').read_bytes()
   for authoring in (True,False):
    tail=('--armrv-author',f'linux-{t}',contract) if authoring else ('--armrv-objects',f'linux-{t}',*recs)
    out=d/f'manager-{authoring}';run(host,'deps-exe',reg,ws,dep,root,out,*tail,'--runner',q);assert out.read_bytes()==managed_image;assert run(q,out,data=struct.pack('<HH',9,10))==struct.pack('<H',36)
   src=reg/'provider/fragments/emit.cao';src.write_bytes(sources[2]+b'\n');reject=d/'reject';run(*entry,'--replay',sdk,reg,ws,first,reject,rc=1);assert not reject.exists()
   row['managed']={'selected':17,'source_bytes':len(sources[2]),'raw_bytes':len(managed_raw),'native_fresh':True,'native_reviewed':True,'caolib_author':True,'caolib_reviewed':True,'exact_records':True,'source_tamper_refused':True,'result_9_10':36}
   print(t,row['managed'],flush=True)
  return row
specs=[x for x in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)] if not a.target or x[0]==a.target]
with ThreadPoolExecutor(max_workers=len(specs)) as pool: rows=list(pool.map(task,specs))
a.receipt.write_text(json.dumps({'schema':'cao-selected-vector-v1','targets':rows},indent=2)+'\n')
