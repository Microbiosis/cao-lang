#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""CMR1 container count is independent from the number of selected objects."""
import argparse, hashlib, json, os, shutil, statistics, struct, subprocess as sp, sys, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[2];fix=root/'verification/armrv-trio/fixtures'
sys.path.insert(0,str(root/'verification/armrv-wide-object'))
from fixtures import pack,members,archive
sys.path.insert(0,str(root/'verification/armrv-wide-cmr1'))
from emit import source
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--managed',action='store_true');p.add_argument('--target',choices=('arm64','riscv64'));a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'};abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';h=lambda x:hashlib.sha256(x).hexdigest()
def task(spec):
 t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);old=a.baseline.resolve()/f'{t}-trio';dist=root/f'native-toolchain/experimental/linux-{t}';new=dist/'cao-prel-link-trio'
 app=(fix/f'{tag}-app-direct.o').read_bytes();std=(fix/f'{tag}-stdlib.o').read_bytes()
 prov,helper,leaf=members((fix/f'{tag}-provider-bundle-3.cmr').read_bytes())
 dead=helper.replace(b'helper1\0',b'unused1\0').replace(b'helper2\0',b'missing\0');assert dead!=helper
 d_ar=archive([dead]);h_ar=archive([helper],True);l_ar=archive([leaf])
 def run(*cmd,data=b'',rc=0):
  r=sp.run([str(x) for x in cmd],input=data,capture_output=True,env=env,timeout=2400)
  assert r.returncode==rc,(t,cmd,r.returncode,rc,r.stderr[:200])
  if rc:assert not r.stdout
  return r.stdout
 def req(raw,sc):return struct.pack('<4sIII',b'CBI3',len(sc),len(abi),len(raw))+sc+abi+raw
 def record(role,raw,sc):return struct.pack('<4sIIIII',b'CBL3',m,role,len(sc),len(abi),len(raw))+b''.join(h(x).encode() for x in (sc,abi,raw))+sc+abi+raw
 def author(tool,role,raw,sc=b'container-test'):
  out=run(q,tool,'--author-'+('app','stdlib','provider')[role-1],data=req(raw,sc));assert out==record(role,raw,sc);return out
 with tempfile.TemporaryDirectory(prefix='cao-cmr1-containers-') as td:
  d=Path(td);prefix=author(new,1,app)+author(new,2,std);assert prefix==author(old,1,app)+author(old,2,std)
  reference=run(q,old,data=prefix+author(old,3,pack([prov,helper,leaf])))
  exe=d/'app';exe.write_bytes(reference);exe.chmod(0o755)
  for x,y in ((0,0),(9,10),(100,200)):assert run(q,exe,data=struct.pack('<HH',x,y))==struct.pack('<H',x+y+5)
  run(q,exe,data=struct.pack('<HH',65535,1),rc=6)
  rows=[];negative=0
  for count in (3,14,15,17,64,1024):
   raw=pack([prov,*([d_ar]*(count-3)),l_ar,h_ar]);rec=author(new,3,raw);assert run(q,new,data=prefix+rec)==reference
   if count<=14:
    assert rec==author(old,3,raw) and run(q,old,data=prefix+rec)==reference
   else:
    run(q,old,'--author-provider',data=req(raw,b'container-test'),rc=1);run(q,old,data=prefix+rec,rc=1)
   rows.append({'containers':count,'archive_candidates':count-1,'selected_objects':5,'bytes':len(raw),'record_sha256':h(rec),'image_sha256':h(reference),'old_accepted':count<=14})
  raw=pack([prov,*([d_ar]*11),l_ar,h_ar]);inp=d/'input';inp.write_bytes(prefix+author(new,3,raw));samples={'prior':[],'candidate':[]}
  for i in range(5):
   for label,tool in ([('prior',old),('candidate',new)] if i%2==0 else [('candidate',new),('prior',old)]):
    with inp.open('rb') as stream,(d/'out').open('wb') as out:
     proc=sp.Popen([q,tool],stdin=stream,stdout=out,stderr=sp.DEVNULL,env=env);_,st,u=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(st)
    assert proc.returncode==0 and (d/'out').read_bytes()==reference
    samples[label].append({'cpu_seconds':u.ru_utime+u.ru_stime,'rss_kib':u.ru_maxrss})
  raw=pack([prov,*([d_ar]*14),l_ar,h_ar])
  bads=[raw[:-1],raw+b'X',raw[:4]+struct.pack('<I',0xffffffff)+raw[8:],raw[:4]+struct.pack('<I',1)+raw[8:],
        pack([prov,*([d_ar]*14),l_ar,h_ar[:-1]]),pack([d_ar,prov,l_ar,h_ar])]
  for bad in bads:
   run(q,new,'--author-provider',data=req(bad,b'bad'),rc=1);run(q,new,data=prefix+record(3,bad,b'bad'),rc=1);negative+=2
  corrupt=bytearray(author(new,3,raw));corrupt[-1]^=1;run(q,new,data=prefix+corrupt,rc=1);negative+=1
  # The old selected cap and old container cap were independent. The
  # new selected-vector generation also accepts seventeen selected objects.
  objs14=members((fix/f'{tag}-provider-bundle-14.cmr').read_bytes());objs15=members((fix/f'{tag}-provider-bundle-15.cmr').read_bytes())
  exact=pack([*objs14[:-1],*([d_ar]*16),archive([objs14[-1]])]);r=author(new,3,exact)
  ref14=run(q,old,data=prefix+author(old,3,pack(objs14)));assert run(q,new,data=prefix+r)==ref14
  exe.write_bytes(ref14);assert run(q,exe,data=struct.pack('<HH',9,10))==struct.pack('<H',35)
  over=pack([*objs15[:-1],*([d_ar]*16),archive([objs15[-1]])]);r=author(new,3,over);img17=run(q,new,data=prefix+r);run(q,old,data=prefix+r,rc=1)
  explicit=pack(objs15);assert run(q,new,data=prefix+author(new,3,explicit))==img17;run(q,old,'--author-provider',data=req(explicit,b'bad'),rc=1);run(q,old,data=prefix+record(3,explicit,b'bad'),rc=1)
  exe.write_bytes(img17);assert run(q,exe,data=struct.pack('<HH',9,10))==struct.pack('<H',36)
  row={'target':t,'runtime':'matching QEMU-user; not physical hardware','baseline_sha256':h(old.read_bytes()),'candidate_sha256':h(new.read_bytes()),'profiles':rows,'selected_16_accepted':True,'selected_17_accepted':True,'historical_selected_17_refused':True,'explicit_15_provider_members_accepted':True,'negative_cases':negative,'shared_workload_samples':samples,'medians':{k:{f:statistics.median(x[f] for x in v) for f in ('cpu_seconds','rss_kib')} for k,v in samples.items()},'path_empty':True}
  print(t,'direct',row['medians'],flush=True)
  if a.managed:
   # This is the explicit three-role path: one Cao provider emitter
   # produces the complete CMR1; no producer workspace role quota is bypassed.
   head=b'CMR1'+struct.pack('<I',17)+struct.pack('<I',len(prov))+prov
   block=struct.pack('<I',len(d_ar))+d_ar
   tail=struct.pack('<I',len(l_ar))+l_ar+struct.pack('<I',len(h_ar))+h_ar
   raw=head+block*14+tail
   composite=(source(head).decode().strip()+'··'+'草·'*14+'？草艹草··'+source(block).decode().strip()+'艹艹草艹？？'+'··'+source(tail).decode()).encode()
   sources=[source(app),source(std),composite];payloads=[app,std,raw];frames=[author(new,i+1,x,s) for i,(x,s) in enumerate(zip(payloads,sources))]
   assert run(q,new,data=b''.join(frames))==reference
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
   first=d/'fresh';run(*entry,'--fresh',sdk,reg,ws,contract,first);assert (first/'app').read_bytes()==reference
   recs=[first/(x+'.cbl3') for x in ('app','stdlib','provider')];assert [x.read_bytes() for x in recs]==frames
   replay=d/'replay';run(*entry,'--replay',sdk,reg,ws,first,replay);assert (replay/'app').read_bytes()==reference
   host=root/'linux-x64/caolib';dep=d/'dep';run(host,'deps-lock',reg,ws,dep);assert dep.read_bytes()==(first/'cao.resolved').read_bytes()
   for authoring in (True,False):
    tail=('--armrv-author',f'linux-{t}',contract) if authoring else ('--armrv-objects',f'linux-{t}',*recs)
    out=d/f'manager-{authoring}';run(host,'deps-exe',reg,ws,dep,root,out,*tail,'--runner',q);assert out.read_bytes()==reference;assert run(q,out,data=struct.pack('<HH',9,10))==b'\x18\0'
   src=reg/'provider/fragments/emit.cao';src.write_bytes(composite+b'\n');reject=d/'reject';run(*entry,'--replay',sdk,reg,ws,first,reject,rc=1);assert not reject.exists()
   src.write_bytes(composite);bad=d/'bad';r=bytearray(frames[2]);r[-1]^=1;bad.write_bytes(r);reject=d/'reject-manager'
   run(host,'deps-exe',reg,ws,dep,root,reject,'--armrv-objects',f'linux-{t}',*recs[:2],bad,'--runner',q,rc=1);assert not reject.exists()
   row['managed']={'containers':17,'source_bytes':len(composite),'raw_bytes':len(raw),'native_fresh':True,'native_reviewed':True,'caolib_author':True,'caolib_reviewed':True,'exact_records':True,'source_tamper_refused':True,'object_tamper_refused':True,'result_9_10':24}
   print(t,row['managed'],flush=True)
  return row
specs=[x for x in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)] if not a.target or x[0]==a.target]
with ThreadPoolExecutor(max_workers=len(specs)) as pool: rows=list(pool.map(task,specs))
a.receipt.write_text(json.dumps({'schema':'cao-cmr1-containers-v1','targets':rows},indent=2)+'\n')
