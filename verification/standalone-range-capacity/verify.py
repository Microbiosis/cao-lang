#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent native range guard, full actual SDK application and lock oracles."""
from pathlib import Path
import argparse, hashlib, json, subprocess, tempfile,time
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--target',choices=('x64','arm64','riscv64'),required=True)
p.add_argument('--sdk',type=Path,required=True)
p.add_argument('--qemu-bin-dir',type=Path)
p.add_argument('--count',type=int,required=True)
p.add_argument('--old',type=Path)
p.add_argument('--compare-only',action='store_true',help='compare direct native range output and time on the same valid graph')
p.add_argument('--output',type=Path,required=True)
a=p.parse_args();assert __debug__ and a.count>=2
sdk=a.sdk.resolve();x64=a.target=='x64'
q=None if x64 else a.qemu_bin_dir.resolve()/('qemu-aarch64' if a.target=='arm64' else 'qemu-riscv64')
native=() if x64 else (q,)
runner=() if x64 else ('--runner',q)
integrity=sdk/('cao-integrity' if x64 else 'cao-workspace-integrity')
compiler=sdk/('cao' if x64 else 'compiler')
replay=sdk/'cao-workspace-replay';resolver=sdk/'cao-workspace-range';builder=sdk/'cao-workspace-build'
def h(b):return hashlib.sha256(b).hexdigest()
def run(*cmd,ok=True):
 start=time.monotonic()
 r=subprocess.run(cmd,env={'PATH':'/nonexistent'},capture_output=True,timeout=1800)
 assert (r.returncode==0)==ok,(cmd,r.returncode,r.stderr,r.stdout[:200])
 return r.stdout,round(time.monotonic()-start,3)
def tree(d):return {str(f.relative_to(d)):f.read_bytes() for f in d.rglob('*') if f.is_file()}
with tempfile.TemporaryDirectory(prefix='cao-range-budget-') as tmp:
 d=Path(tmp);reg=d/'reg';reg.mkdir();idx=reg/'cao.registry';ws=d/'ws'
 names=[f'p-{i:05d}' for i in range(a.count)];rows=[];pins={};source={}
 def pkg(n,v,dep=(),src='草·\n'):
  folder=n+'-'+v.replace('.','-');loc=reg/folder;(loc/'fragments').mkdir(parents=True)
  lic=b'MIT\n';b=src.encode();(loc/'LICENSE').write_bytes(lic);(loc/'fragments/part.cao').write_bytes(b)
  m=f'CAO-PACKAGE\t1\npackage\t{n}\t{v}\nlicense\t{h(lic)}\nfile\tfragment\tpart\t{h(b)}\n'.encode()
  deps=('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t{y}\n' for x,y in dep)).encode() if dep else None
  (loc/'cao.package').write_bytes(m)
  if deps:(loc/'cao.deps').write_bytes(deps)
  row=f'package\t{n}\t{v}\t{folder}\n';rows.append(row)
  pins[n,v]=f'package\t{n}\t{v}\t{h(m)}\t{h(deps) if deps else "-"}\n'
  source[n,v]=h(b)
  return loc
 for i,n in enumerate(names):pkg(n,'1.0.0',[(names[i+1],'1.0.0'),(names[i+1],'^1.0.0')] if i+1<len(names) else [],'？艹\n' if i==0 else '草·\n')
 # one actual alternate at root, rejected by a cycle discovered at graph finish.
 # Deep rollback is not charged for each mandatory choice.
 pkg(names[0],'1.1.0',[(names[1],'1.0.0'),(names[0],'^1.0.0')],'草·？艹\n')
 # interleave unrelated candidates with root version records.
 idx.write_text('CAO-REGISTRY\t1\n'+''.join(reversed(rows)))
 def workspace(ver='^1.0.0'):
  ws.write_text(f'CAO-WORKSPACE\t1\nrequire\t{names[0]}\t{ver}\nuse\t{names[-1]}\tfragment\tpart\nuse\t{names[0]}\tfragment\tpart\n')
 def expected(chosen,uses):
  return ('CAO-DEPS-LOCK\t1\nworkspace\t'+h(ws.read_bytes())+'\n'+''.join(pins[n,v] for n,v in sorted(chosen))+''.join(f'use\t{n}\t{v}\tfragment\tpart\t{source[n,v]}\n' for n,v in uses)).encode()
 def direct(out,tool=resolver,ok=True):
  _,secs=run(*native,tool,*runner,replay,integrity,reg,ws,out,ok=ok)
  if not ok:assert not out.exists()
  return secs
 def build(out,mode='range',lock=None,ok=True):
  if x64:args=(builder,'--sdk-'+mode,sdk,reg,ws);extra=(lock,) if mode=='locked' else ()
  else:args=(*native,builder,*runner,'--'+mode,replay,compiler,integrity,reg,ws);extra=(resolver,) if mode=='range' else (lock,) if mode=='locked' else ()
  _,secs=run(*args,*extra,out,ok=ok)
  if not ok:assert not out.exists()
  return secs
 workspace()
 oracle=expected([(n,'1.0.0') for n in names],[(names[-1],'1.0.0'),(names[0],'1.0.0')])
 result={'target':a.target,'selected':len(names),'dependency_declarations':2*(len(names)-1),'lock_bytes':len(oracle),'lock_sha256':h(oracle)}
 if a.compare_only:
  assert a.old
  prior=d/'prior';current=d/'current'
  result['old_seconds']=direct(prior,a.old.resolve())
  result['new_seconds']=direct(current)
  assert tree(prior)==tree(current) and (current/'cao.resolved').read_bytes()==oracle
  result['identical_output']=True
  a.output.write_text(json.dumps(result,indent=2)+'\n')
  print('same valid graph',result,flush=True)
  raise SystemExit(0)
 if a.old:
  result['old_refusal_seconds']=direct(d/'old-refused',a.old.resolve(),False)
 # Test the genuine source-only SDK entry and reviewed replay.
 out=d/'built';result['range_seconds']=build(out)
 assert (out/'cao.resolved').read_bytes()==oracle and run(*native,out/'app')[0]==b'1\n'
 reviewed=d/'reviewed';result['reviewed_seconds']=build(reviewed,'locked',out/'cao.resolved')
 assert tree(out)==tree(reviewed) and run(*native,reviewed/'app')[0]==b'1\n'
 result.update(actual_app_stdout='1\n',deep_cycle_backtracked=True,review_exact=True)
 print('large',result,flush=True)
 # Independent exact guard. Invalid alternatives are valid metadata with
 # an unsatisfied transitive package; 512 retry selections are permitted.
 rows.clear();pins.clear();source.clear()
 count=514;name='choice'
 for i in range(count):pkg(name,f'1.0.{i}',[('zz-missing','1.0.0')] if i else [],'草·？艹\n')
 ws.write_text('CAO-WORKSPACE\t1\nrequire\tchoice\t^1.0.0\nuse\tchoice\tfragment\tpart\n')
 for n in (512,513,514):
  idx.write_text('CAO-REGISTRY\t1\n'+''.join(reversed(rows[:n])))
  o=d/f'branch-{n}';elapsed=direct(o,ok=n!=514)
  if n!=514:
   assert (o/'cao.resolved').read_bytes()==expected([(name,'1.0.0')],[(name,'1.0.0')])
  result[f'{n-1}_alternate_retries']={'accepted':n!=514,'seconds':elapsed}
  print(a.target,n-1,result[f'{n-1}_alternate_retries'],flush=True)
 # Non-search input error/occupied destination must remain no-replace.
 idx.write_text('CAO-REGISTRY\t1\n'+rows[0]);existing=d/'branch-513'
 before=tree(existing);run(*native,resolver,*runner,replay,integrity,reg,ws,existing,ok=False);assert tree(existing)==before
 ws.write_text('CAO-WORKSPACE\t1\nrequire\tchoice\t^2.0.0\nuse\tchoice\tfragment\tpart\n')
 direct(d/'unsatisfied',ok=False)
 assert not list(d.rglob('*.cao-replay.*'))
 result.update(occupied_unchanged=True,unsatisfied_refused=True,no_stage_leaks=True)
a.output.write_text(json.dumps(result,indent=2)+'\n')
