#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Differential and independent exhaustive oracle for the iterative resolver."""
import argparse, hashlib, itertools, json, random, subprocess, tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser();p.add_argument('manager',type=Path);p.add_argument('baseline',type=Path);p.add_argument('receipt',type=Path)
p.add_argument('--native-profile',type=Path);p.add_argument('--native-solver',type=Path)
a=p.parse_args(); assert __debug__
env={'PATH':'/nonexistent'}
rng=random.Random(8291); h=lambda b:hashlib.sha256(b).hexdigest()
names=['alpha','beta','gamma','delta','epsilon']
license=b'MIT\n'; source='·艹\n'.encode()
def call(manager,reg,ws,out,flags=()):
 return subprocess.run([manager.resolve(),'deps-lock',reg,ws,out,*flags],env=env,capture_output=True,timeout=120)
def matches(version,require):return require=='^1.0.0' or require==version
def oracle(candidates,roots,uses):
 for choices in itertools.product(*[[None]+list(candidates[n]) for n in names]):
  selected=dict(zip(names,choices));active=set();stack=list(roots)
  valid=True
  while stack:
   name,con=stack.pop()
   if selected[name] is None or not matches(selected[name],con):valid=False;break
   if name in active:continue
   active.add(name);stack.extend(candidates[name][selected[name]])
  if not valid or active!={n for n in names if selected[n] is not None} or not set(uses)<=active:continue
  graph={n:{req for req,_ in candidates[n][selected[n]]} for n in active}
  while graph:
   leaves={n for n,edges in graph.items() if not edges}
   if not leaves:break
   graph={n:edges-leaves for n,edges in graph.items() if n not in leaves}
  if not graph:yield selected
def versions(n):return [f'1.0.{i}' for i in range(n)]
counts={'cases':0,'succeeded':0,'refused':0,'native_profile':0,'native_solver':0}
for num in range(100):
 with tempfile.TemporaryDirectory(prefix='cao-resolver-small-') as td:
  d=Path(td);reg=d/'reg';reg.mkdir();ws=d/'ws';idx=reg/'cao.registry'
  candidates={n:{} for n in names}
  if num==0:
   # Higher alpha has a cycle; lower alpha leads to valid beta.
   candidates['alpha']={'1.0.1':[('beta','^1.0.0')],'1.0.0':[]};candidates['beta']={'1.0.0':[('alpha','^1.0.0')]}
   roots=[('alpha','^1.0.0')];uses=['alpha']
  elif num==1:
   candidates['alpha']={'1.0.0':[('beta','1.0.1')]};candidates['beta']={'1.0.0':[]}
   roots=[('alpha','^1.0.0')];uses=['alpha']
  else:
   for n in names:
    for v in versions(rng.randrange(1,4)):
     dep=[(other,rng.choice(['^1.0.0','1.0.0','1.0.1','1.0.2'])) for other in rng.sample(names,rng.randrange(0,3))]
     candidates[n][v]=dep
   roots=[(n,rng.choice(['^1.0.0','1.0.0','1.0.1'])) for n in rng.sample(names,rng.randrange(1,3))]
   uses=[n for n,_ in roots]
  rows=[]
  for name,vs in candidates.items():
   for i,(version,deps) in enumerate(vs.items()):
    rel=f'{name}-{i}';loc=reg/rel;(loc/'fragments').mkdir(parents=True)
    (loc/'LICENSE').write_bytes(license);(loc/'fragments/emit.cao').write_bytes(source)
    (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(license)}\nfile\tfragment\temit\t{h(source)}\n')
    if deps:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{n}\t{v}\n' for n,v in deps))
    rows.append(f'package\t{name}\t{version}\t{rel}\n')
  rng.shuffle(rows);idx.write_text('CAO-REGISTRY\t1\n'+''.join(rows))
  ws.write_text('CAO-WORKSPACE\t1\n'+''.join(f'require\t{n}\t{v}\n' for n,v in roots)+''.join(f'use\t{n}\tfragment\temit\n' for n in uses))
  solutions=list(oracle(candidates,roots,uses))
  old=d/'old';new=d/'new'
  prior=call(a.baseline,reg,ws,old); current=call(a.manager,reg,ws,new)
  assert (current.returncode==0)==bool(solutions)==(prior.returncode==0),(num,roots,prior.stderr,current.stderr)
  assert current.stderr==prior.stderr,(num,prior.stderr,current.stderr)
  counts['cases']+=1
  if solutions:
   assert old.read_bytes()==new.read_bytes()
   chosen={n:None for n in names}
   for r in new.read_bytes().splitlines():
    if r.startswith(b'package\t'):
     n,v=r.split(b'\t')[1:3];chosen[n.decode()]=v.decode()
   assert chosen in solutions,(num,chosen,solutions)
   counts['succeeded']+=1
   if a.native_profile and num<12:
    f=['--native-workspace',a.native_profile.resolve(),'--native-registry',root/'native-toolchain/experimental/linux-x64/cao-workspace-registry']
    # Native selected graph and lock protocols continue to match default.
    gate=d/'gate';r=call(a.manager,reg,ws,gate,f)
    assert r.returncode==0 and gate.read_bytes()==new.read_bytes(),(num,r.stderr)
    counts['native_profile']+=1
    if a.native_solver:
     n=d/'solver';r=call(a.manager,reg,ws,n,[*f[:-2],'--native-solver',a.native_solver.resolve(),*f[-2:]])
     assert r.returncode==0,(num,r.stderr)
     actual={k:None for k in names}
     for row in n.read_bytes().splitlines():
      if row.startswith(b'package\t'):
       k,v=row.split(b'\t')[1:3];actual[k.decode()]=v.decode()
     assert actual in solutions
     counts['native_solver']+=1
  else:
   assert not old.exists() and not new.exists()
   counts['refused']+=1
a.receipt.write_text(json.dumps({'schema':'cao-iterative-resolver-differential-v1',**counts},indent=2)+'\n')
print(counts)
