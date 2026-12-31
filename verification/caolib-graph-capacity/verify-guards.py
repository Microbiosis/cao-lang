#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A reconvergent wide DAG and independent search-work guard."""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('manager',type=Path);p.add_argument('receipt',type=Path);a=p.parse_args()
env={'PATH':'/nonexistent'};h=lambda b:hashlib.sha256(b).hexdigest()
lic=b'MIT\n';src='·艹\n'.encode()
def run(*cmd,fail=False):
 r=subprocess.run([a.manager.resolve(),*map(str,cmd)],env=env,capture_output=True,timeout=600)
 assert (r.returncode!=0)==fail,(cmd,r.stderr);return r
with tempfile.TemporaryDirectory() as td:
 d=Path(td);reg=d/'registry';reg.mkdir();idx=reg/'cao.registry';ws=d/'workspace'
 def package(n,v,deps):
  rel=n+'-'+v.replace('.','-');loc=reg/rel;(loc/'fragments').mkdir(parents=True)
  (loc/'LICENSE').write_bytes(lic);(loc/'fragments/emit.cao').write_bytes(src)
  (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{n}\t{v}\nlicense\t{h(lic)}\nfile\tfragment\temit\t{h(src)}\n')
  if deps:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{a}\t{b}\n' for a,b in deps))
  return f'package\t{n}\t{v}\t{rel}\n'
 names=[f'node-{i:04d}' for i in range(1024)]
 rows=[];edges=0
 for i,n in enumerate(names):
  dep=[(names[k],'1.0.0') for k in (i+1,i+2,i+7) if k<len(names)]
  if i+1<len(names):dep.append((names[i+1],'^1.0.0')) # repeated edge, compatible
  edges+=len(dep);rows.append(package(n,'1.0.0',dep))
 idx.write_text('CAO-REGISTRY\t1\n'+''.join(rows))
 ws.write_text(f'CAO-WORKSPACE\t1\nrequire\t{names[0]}\t1.0.0\nuse\t{names[-1]}\tfragment\temit\n')
 lock=d/'dag.lock';run('deps-lock',reg,ws,lock);run('deps-check',reg,ws,lock)
 assert len([l for l in lock.read_bytes().splitlines() if l.startswith(b'package\t')])==1024
 tree=run('deps-tree',reg,ws).stdout
 assert len(tree.splitlines())==edges+1
 # Last vertex points to root to force a deep directed cycle.
 last=reg/(names[-1]+'-1-0-0')/'cao.deps'
 last.write_text(f'CAO-DEPS\t1\nrequire\t{names[0]}\t1.0.0\n')
 bad=d/'cycle.lock';r=run('deps-lock',reg,ws,bad,fail=True);assert b'DependencyCycle' in r.stderr and not bad.exists()
 # Search-work guard has a distinct reason, despite only 14 selected names.
 choices=[f'choice-{i:03d}' for i in range(14)];rows=[]
 for i,name in enumerate(choices):
  dep=[(choices[i+1],'^1.0.0')] if i+1<len(choices) else [('zz-missing','1.0.0')]
  for v in ('1.0.0','1.0.1'):rows.append(package(name,v,dep))
 idx.write_text('CAO-REGISTRY\t1\n'+''.join(rows))
 ws.write_text(f'CAO-WORKSPACE\t1\nrequire\t{choices[0]}\t^1.0.0\nuse\t{choices[0]}\tfragment\temit\n')
 guard=d/'guard.lock';r=run('deps-lock',reg,ws,guard,fail=True)
 assert b'DependencySearchLimit' in r.stderr and not guard.exists(),r.stderr
 result={'schema':'cao-graph-independent-guards-v1','wide_dag':{'selected_packages':1024,'dependency_declarations':edges,'lock_bytes':lock.stat().st_size,'tree_edges_exact':True,'deep_cycle_refused':True},'search_guard':{'candidate_rows':28,'maximum_depth':14,'work_limit_refused':True,'no_partial_output':True}}
 a.receipt.write_text(json.dumps(result,indent=2)+'\n')
 print(result)
