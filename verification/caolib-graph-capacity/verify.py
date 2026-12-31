#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual long dependency graphs through caolib lock/check/vendor/build/exe."""
import argparse, hashlib, json, os, statistics, subprocess, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
root=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser()
for name in ('managers','baseline','qemu','receipt'):p.add_argument(name,type=Path)
p.add_argument('--target',choices=('x64','arm64','riscv64'))
p.add_argument('--native-profile',type=Path)
a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'}
h=lambda b:hashlib.sha256(b).hexdigest()
def run(*cmd,fail=False,data=b''):
 start=time.monotonic_ns()
 r=subprocess.run([str(x) for x in cmd],input=data,env=env,capture_output=True,timeout=600)
 assert (r.returncode!=0)==fail,(cmd,r.returncode,r.stderr[:500])
 return r.stdout,r.stderr,round((time.monotonic_ns()-start)/1e6,3)
def task(pair):
 t,isa=pair;q=[a.qemu.resolve()/('qemu-'+isa)] if isa else []
 new=[*q,a.managers.resolve()/('caolib-'+t)]
 old=[*q,a.baseline.resolve()/('caolib-'+t)]
 with tempfile.TemporaryDirectory(prefix='cao-selected-graph-') as tmp:
  d=Path(tmp);reg=d/'registry';reg.mkdir();idx=reg/'cao.registry';ws=d/'workspace'
  names=[f'p-{i:04d}-'+'x'*55 for i in range(1024)]
  assert len(names[0])==62
  lic=(root/'LICENSE').read_bytes();inc='草·\n'.encode();emit='？艹\n'.encode()
  for i,name in enumerate(names):
   loc=reg/name;(loc/'fragments').mkdir(parents=True)
   (loc/'LICENSE').write_bytes(lic)
   (loc/'fragments/emit.cao').write_bytes(emit if i==0 else inc)
   (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\temit\t{h(emit if i==0 else inc)}\n')
  def dep(i,needs):
   f=reg/names[i]/'cao.deps'
   if not needs:f.unlink(missing_ok=True);return
   f.write_text('CAO-DEPS\t1\n'+''.join(f'require\t{n}\t{v}\n' for n,v in needs))
  def make_graph(count):
   for i in range(count-1):dep(i,[(names[i+1],'1.0.0')])
   dep(count-1,[])
   # Deliberately reverse registry order. Lock ordering remains canonical.
   idx.write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{n}\t1.0.0\t{n}\n' for n in reversed(names[:count])))
   ws.write_text(f'CAO-WORKSPACE\t1\nrequire\t{names[0]}\t1.0.0\nuse\t{names[count-1]}\tfragment\temit\nuse\t{names[0]}\tfragment\temit\n')
  profiles=[]; legacy_gates=[]
  for count in (48,49,128,512,1024):
   make_graph(count); lock=d/f'new-{count}.lock'
   _,_,ms=run(*new,'deps-lock',reg,ws,lock)
   data=lock.read_bytes();rows=[x for x in data.splitlines() if x.startswith(b'package\t')]
   assert len(rows)==count and [x.split(b'\t')[1].decode() for x in rows]==names[:count]
   # Independent canonical lock based on exact package and deps bytes.
   expected=f'CAO-DEPS-LOCK\t1\nworkspace\t{h(ws.read_bytes())}\n'
   for n in names[:count]:
    loc=reg/n;dp=loc/'cao.deps'
    expected+=f'package\t{n}\t1.0.0\t{h((loc/"cao.package").read_bytes())}\t{h(dp.read_bytes()) if dp.exists() else "-"}\n'
   expected+=f'use\t{names[count-1]}\t1.0.0\tfragment\temit\t{h(inc)}\nuse\t{names[0]}\t1.0.0\tfragment\temit\t{h(emit)}\n'
   assert data==expected.encode()
   prior=d/f'old-{count}.lock'
   _,err,prior_ms=run(*old,'deps-lock',reg,ws,prior,fail=count>48)
   if count==48:
    assert prior.read_bytes()==data
    run(*new,'deps-check',reg,ws,prior)
   else:assert not prior.exists() and b'TooManyResolvedPackages' in err,err
   run(*new,'deps-check',reg,ws,lock)
   src=d/f'source-{count}.cao';run(*new,'deps-build',reg,ws,lock,src);assert src.read_bytes()==inc+emit
   out=d/f'app-{count}';run(*new,'deps-exe',reg,ws,lock,root,out,*(['--runner',q[0]] if q else []))
   assert run(*q,out)[0]==b'1\n'
   if a.native_profile and count in (48,49):
    profile=a.native_profile.resolve()
    writer=profile/f'native-workspace/linux-{t}/lock-write'
    writer_flags=['--native-lock-writer',writer,*(['--native-lock-runner',q[0]] if q else [])]
    native_lock=d/f'writer-{count}.lock'
    _,err,_=run(*new,'deps-lock',reg,ws,native_lock,*writer_flags,fail=count>48)
    if count==48:assert native_lock.read_bytes()==data
    else:assert b'NativeLockPackageLimit' in err and not native_lock.exists()
    profile_flags=['--native-workspace',profile,*(['--native-lock-runner',q[0]] if q else []),'--native-registry',root/f'native-toolchain/experimental/linux-{t}/cao-workspace-registry']
    native_graph=d/f'graph-{count}.lock'
    _,err,_=run(*new,'deps-lock',reg,ws,native_graph,*profile_flags,fail=count>48)
    if count==48:
     assert native_graph.read_bytes()==data
     run(*new,'deps-check',reg,ws,native_graph,*profile_flags)
    else:assert b'NativeGraphPackageLimit' in err and not native_graph.exists(),err
    legacy_gates.append({'packages':count,'CDL1_and_CDG2_accept':count==48,'prior_protocol_preserved':True})
   profiles.append({'packages':count,'registry_bytes':idx.stat().st_size,'lock_bytes':len(data),'lock_sha256':h(data),'executable_sha256':h(out.read_bytes()),'output':'1','prior_refused':count>48,'new_elapsed_ms':ms,'prior_elapsed_ms':prior_ms})
  assert len(data)>65536 and idx.stat().st_size>65536
  vendor=d/'vendor';run(*new,'deps-vendor',reg,ws,lock,vendor)
  assert len((vendor/'cao.registry').read_bytes().splitlines())==1025
  assert (vendor/'cao.resolved').read_bytes()==data and (vendor/'cao.registry').stat().st_size>65536
  run(*new,'deps-check',vendor,ws,lock)
  offline=d/'offline.cao';run(*new,'deps-build',vendor,ws,lock,offline);assert offline.read_bytes()==inc+emit
  replay=d/'replay';run(*new,'deps-replay-plan',reg,ws,lock,replay)
  assert (replay/'cao.resolved').read_bytes()==data and (replay/'000.cao').read_bytes()==inc and (replay/'001.cao').read_bytes()==emit
  # Tampering, truncation, duplicate/absent pin, symlink, cycle, conflict.
  bad=d/'bad.cao'; original=data; lines=original.splitlines(keepends=True)
  for label,mut in [('duplicate',b''.join(lines[:3]+[lines[2]]+lines[3:])),('missing',b''.join(lines[:3]+lines[4:])),('truncated',original[:-1])]:
   corrupted=d/f'{label}.lock';corrupted.write_bytes(mut)
   run(*new,'deps-build',reg,ws,corrupted,bad,fail=True);assert not bad.exists()
  sym=d/'sym.lock';sym.symlink_to(lock);run(*new,'deps-build',reg,ws,sym,bad,fail=True);assert not bad.exists()
  dep(1023,[(names[0],'1.0.0')])
  _,err,_=run(*new,'deps-lock',reg,ws,bad,fail=True);assert b'DependencyCycle' in err and not bad.exists()
  run(*new,'deps-build',reg,ws,lock,bad,fail=True);assert not bad.exists()
  dep(1023,[(names[0],'2.0.0')])
  _,err,_=run(*new,'deps-lock',reg,ws,bad,fail=True);assert b'VersionConflict' in err and not bad.exists()
  dep(1023,[])
  run(*new,'deps-exe',reg,ws,lock,root,out,*(['--runner',q[0]] if q else []),fail=True)
  assert h(out.read_bytes())==profiles[-1]['executable_sha256']
  run(*new,'deps-vendor',reg,ws,lock,vendor,fail=True)
  # Introduce a higher candidate at the first dependency; it has a cycle
  # only discovered at graph finish. A later valid version must still win.
  higher=reg/'alternative';(higher/'fragments').mkdir(parents=True);(higher/'LICENSE').write_bytes(lic)
  (higher/'fragments/emit.cao').write_bytes(inc)
  (higher/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{names[1]}\t1.0.1\nlicense\t{h(lic)}\nfile\tfragment\temit\t{h(inc)}\n')
  (higher/'cao.deps').write_text(f'CAO-DEPS\t1\nrequire\t{names[2]}\t1.0.0\nrequire\t{names[0]}\t1.0.0\n')
  dep(0,[(names[1],'^1.0.0')])
  idx.write_bytes(idx.read_bytes()+f'package\t{names[1]}\t1.0.1\talternative\n'.encode())
  back=d/'backtrack';run(*new,'deps-lock',reg,ws,back)
  assert f'package\t{names[1]}\t1.0.0\t'.encode() in back.read_bytes()
  assert len([l for l in back.read_bytes().splitlines() if l.startswith(b'package\t')])==1024
  too_high=back.read_bytes().replace(f'package\t{names[1]}\t1.0.0\t'.encode(),f'package\t{names[1]}\t1.0.1\t'.encode())
  altered=d/'wrong-pin';altered.write_bytes(too_high);run(*new,'deps-check',reg,ws,altered,fail=True)
  print(t,profiles,flush=True)
  return {'target':t,'profiles':profiles,'vendor_and_offline_rebuild':True,'replay_exact':True,'negative_cases':10,'legacy_native_gates':legacy_gates,'deep_backtracking':True,'runtime':'QEMU-user' if q else 'native Linux x64'}
targets=[('x64',None),('arm64','aarch64'),('riscv64','riscv64')]
if a.target:targets=[v for v in targets if v[0]==a.target]
with ThreadPoolExecutor(max_workers=len(targets)) as pool:results=list(pool.map(task,targets))
a.receipt.write_text(json.dumps({'schema':'cao-selected-graph-capacity-v1','targets':results},indent=2)+'\n')
