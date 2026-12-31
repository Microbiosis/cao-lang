#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Differential real-package test for grouped native range candidate search."""
from pathlib import Path
import hashlib,json,random,subprocess,tempfile,sys
sdk,old,manager,out=map(lambda p:Path(p).resolve(),sys.argv[1:]);assert __debug__
new=sdk/'cao-workspace-range';replay=sdk/'cao-workspace-replay';integrity=sdk/'cao-integrity'
rng=random.Random(1921);h=lambda b:hashlib.sha256(b).hexdigest()
names=['alpha','beta','gamma','delta','epsilon'];versions=['1.0.0','1.0.1','1.0.1+a','1.0.1+z','1.1.0-rc.1','2.0.0']
constraints=['^1.0.0','~1.0.0',*versions]
stats={'cases':0,'accepted':0,'refused':0}
for i in range(72):
 with tempfile.TemporaryDirectory(prefix='cao-native-range-oracle-') as td:
  d=Path(td);reg=d/'reg';reg.mkdir();ws=d/'ws';rows=[];lic=b'MIT\n';src='草·？艹\n'.encode()
  for n in names:
   vs=rng.sample(versions,rng.randrange(1,len(versions)+1))
   if i<7:vs=versions if n=='alpha' else ['1.0.0']
   for k,v in enumerate(vs):
    rel=f'{n}-{k}';loc=reg/rel;(loc/'fragments').mkdir(parents=True)
    (loc/'LICENSE').write_bytes(lic);(loc/'fragments/part.cao').write_bytes(src)
    (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{n}\t{v}\nlicense\t{h(lic)}\nfile\tfragment\tpart\t{h(src)}\n')
    dep=[] if i<7 else [(x,rng.choice(constraints)) for x in rng.sample(names,rng.randrange(0,3))]
    if dep:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t{con}\n' for x,con in dep))
    rows.append(f'package\t{n}\t{v}\t{rel}\n')
  rng.shuffle(rows);(reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(rows))
  roots=[('alpha',constraints[i])] if i<7 else [(n,rng.choice(constraints)) for n in rng.sample(names,rng.randrange(1,3))]
  ws.write_text('CAO-WORKSPACE\t1\n'+''.join(f'require\t{n}\t{c}\n' for n,c in roots)+''.join(f'use\t{n}\tfragment\tpart\n' for n,c in roots))
  def run(*cmd):return subprocess.run(cmd,env={'PATH':'/nonexistent'},capture_output=True,timeout=120)
  a,b,c=d/'old',d/'new',d/'oracle'
  r=run(old,replay,integrity,reg,ws,a);s=run(new,replay,integrity,reg,ws,b);t=run(manager,'deps-lock',reg,ws,c)
  assert (r.returncode==0)==(s.returncode==0)==(t.returncode==0),(i,roots,r.stderr,s.stderr,t.stderr)
  if s.returncode==0:
   assert (a/'cao.resolved').read_bytes()==(b/'cao.resolved').read_bytes()==c.read_bytes(),(i,roots)
   assert {f.name:f.read_bytes() for f in (a/'plan').iterdir()}=={f.name:f.read_bytes() for f in (b/'plan').iterdir()}
   stats['accepted']+=1
  else:
   assert not a.exists() and not b.exists() and not c.exists() and not list(d.rglob('*.cao-replay.*'))
   stats['refused']+=1
  stats['cases']+=1
out.write_text(json.dumps(stats,indent=2)+'\n');print(stats)
