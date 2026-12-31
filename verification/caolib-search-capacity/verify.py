#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Distinguish deterministic graph and memo size from alternate search."""
import argparse, hashlib, json, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser()
for name in ('new','old','version_gate','writer','receipt'):p.add_argument(name,type=Path)
a=p.parse_args();assert __debug__
root=Path(__file__).resolve().parents[2]; env={'PATH':'/nonexistent'}
new=a.new.resolve();old=a.old.resolve();gate=a.version_gate.resolve();writer=a.writer.resolve();flags=['--native-version-gate',gate,'--native-lock-writer',writer]
h=lambda b:hashlib.sha256(b).hexdigest()
lic=b'MIT\n';source='·艹\n'.encode();inc='草·\n'.encode();emit='？艹\n'.encode()
def run(manager,*args,fail=None):
 start=time.monotonic()
 r=subprocess.run([str(manager),*map(str,args)],env=env,capture_output=True,timeout=1200)
 assert (r.returncode==0)==(fail is None),(args,r.returncode,r.stderr[:500])
 if fail:assert fail.encode() in r.stderr,(args,r.stderr)
 return r,round(time.monotonic()-start,3)
with tempfile.TemporaryDirectory(prefix='cao-search-capacity-') as td:
 d=Path(td);reg=d/'reg';reg.mkdir();idx=reg/'cao.registry';ws=d/'ws'
 def pkg(n,v,dep=(),src=source):
  rel=n+'-'+v.replace('.','-');loc=reg/rel;(loc/'fragments').mkdir(parents=True)
  (loc/'LICENSE').write_bytes(lic);(loc/'fragments/emit.cao').write_bytes(src)
  meta=f'CAO-PACKAGE\t1\npackage\t{n}\t{v}\nlicense\t{h(lic)}\nfile\tfragment\temit\t{h(src)}\n'.encode()
  (loc/'cao.package').write_bytes(meta)
  if dep:
   deps=('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t{y}\n' for x,y in dep)).encode()
   (loc/'cao.deps').write_bytes(deps)
  else:deps=None
  return f'package\t{n}\t{v}\t{rel}\n',f'package\t{n}\t{v}\t{h(meta)}\t{h(deps) if deps else "-"}\n'
 count=12002;names=[f'p-{i:05d}' for i in range(count)];rows=[];expected=[]
 for i,n in enumerate(names):
  dep=[(names[i+1],'1.0.0'),(names[i+1],'^1.0.0')] if i+1<count else []
  row,record=pkg(n,'1.0.0',dep,emit if i==0 else inc)
  rows.append(row);expected.append(record)
 idx.write_text('CAO-REGISTRY\t1\n'+''.join(reversed(rows)))
 ws.write_text(f'CAO-WORKSPACE\t1\nrequire\t{names[0]}\t1.0.0\nuse\t{names[-1]}\tfragment\temit\nuse\t{names[0]}\tfragment\temit\n')
 lock=d/'large.lock';prior=d/'prior.lock'
 _,old_seconds=run(old,'deps-lock',reg,ws,prior,fail='DependencySearchLimit');assert not prior.exists()
 _,new_seconds=run(new,'deps-lock',reg,ws,lock)
 expected_lock=(f'CAO-DEPS-LOCK\t1\nworkspace\t{h(ws.read_bytes())}\n'+''.join(expected)+f'use\t{names[-1]}\t1.0.0\tfragment\temit\t{h(inc)}\nuse\t{names[0]}\t1.0.0\tfragment\temit\t{h(emit)}\n').encode()
 assert lock.read_bytes()==expected_lock
 run(new,'deps-check',reg,ws,lock)
 src=d/'out.cao';run(new,'deps-build',reg,ws,lock,src);assert src.read_bytes()==inc+emit
 app=d/'app';run(new,'deps-exe',reg,ws,lock,root,app);assert run(app)[0].stdout==b'1\n'
 last=reg/(names[-1]+'-1-0-0')/'cao.deps'
 last.write_text(f'CAO-DEPS\t1\nrequire\t{names[0]}\t1.0.0\n')
 bad=d/'bad';run(new,'deps-lock',reg,ws,bad,fail='DependencyCycle');assert not bad.exists()
 last.write_text(f'CAO-DEPS\t1\nrequire\t{names[0]}\t2.0.0\n')
 run(new,'deps-lock',reg,ws,bad,fail='VersionConflict');assert not bad.exists()
 result={'vertices':count,'edges':2*(count-1),'lock_bytes':len(expected_lock),'lock_sha256':h(expected_lock),'old_refusal_seconds':old_seconds,'new_success_seconds':new_seconds,'real_output':'1','deep_cycle_and_conflict_refused':True}
 print('graph',result,flush=True)
 # Every candidate version induces a distinct CVR3 memo query; only
 # highest matching package is materialized, so a large candidate group
 # need not cause 12k actual package installations.
 reg2=d/'versions';reg2.mkdir();idx2=reg2/'cao.registry'
 n='wide';versions=12001
 # Give every alternative an independently valid package directory.
 for v in range(versions):
  loc=reg2/f'v-{v}';(loc/'fragments').mkdir(parents=True)
  (loc/'LICENSE').write_bytes(lic);(loc/'fragments/emit.cao').write_bytes(source)
  (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{n}\t1.0.{v}\nlicense\t{h(lic)}\nfile\tfragment\temit\t{h(source)}\n')
 idx2.write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{n}\t1.0.{v}\tv-{v}\n' for v in range(versions)))
 w2=d/'versions.ws';w2.write_text(f'CAO-WORKSPACE\t1\nrequire\t{n}\t^1.0.0\nuse\t{n}\tfragment\temit\n')
 base=d/'version-base';validated=d/'version-native';rejected=d/'version-old'
 # Native version protocol batches are individually independently checked.
 run(old,'deps-lock',reg2,w2,rejected,*flags,fail='DependencySearchLimit');assert not rejected.exists()
 run(new,'deps-lock',reg2,w2,base)
 run(new,'deps-lock',reg2,w2,validated,*flags)
 assert base.read_bytes()==validated.read_bytes() and b'package\twide\t1.0.12000\t' in base.read_bytes()
 run(new,'deps-check',reg2,w2,validated,*flags)
 result['distinct_version_queries']=versions
 result['native_version_lock_exact']=True
 print('versions',versions,flush=True)
 a.receipt.write_text(json.dumps(result,indent=2)+'\n')
