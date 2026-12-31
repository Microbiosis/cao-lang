#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Large reconvergent graph and backtracking through actual x64 caolib entry."""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('old_graph',type=Path);p.add_argument('receipt',type=Path);a=p.parse_args()
root=Path(__file__).resolve().parents[2];w=a.work.resolve();m=w/'managers/caolib-x64'
g=w/'graph-x64';writer=w/'profile/native-workspace/linux-x64/lock-write'
flags=['--native-graph-gate',g,'--native-lock-writer',writer]
h=lambda b:hashlib.sha256(b).hexdigest()
def run(*args,fail=False,expected=None):
 r=subprocess.run([str(x) for x in args],env={'PATH':'/nonexistent'},capture_output=True,timeout=300)
 assert (r.returncode!=0)==fail,(args,r.returncode,r.stderr[-500:])
 if expected:assert expected in r.stderr,r.stderr
 return r.stdout
with tempfile.TemporaryDirectory(prefix='cao-cdg3-reconverge-') as td:
 d=Path(td);reg=d/'registry';reg.mkdir();ws=d/'work'
 N=1024;names=[f'node-{i:04}' for i in range(N)]
 lic=(root/'LICENSE').read_bytes();inc='草·\n'.encode();emit='？艹\n'.encode();rows=[]
 def package(name,version,rel,needs,src):
  loc=reg/rel;(loc/'fragments').mkdir(parents=True);(loc/'LICENSE').write_bytes(lic)
  (loc/'fragments/item.cao').write_bytes(src)
  (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\nfile\tfragment\titem\t{h(src)}\n')
  if needs:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{n}\t{v}\n' for n,v in needs))
  rows.append(f'package\t{name}\t{version}\t{rel}\n')
 e=0
 for i,n in enumerate(names):
  deps=[(names[j],'^1.0.0' if j==1 else '1.0.0') for j in (i+1,i+2,i+5,i+17) if j<N];e+=len(deps)
  package(n,'1.0.0',n,deps,emit if i==0 else inc)
 idx=reg/'cao.registry';idx.write_text('CAO-REGISTRY\t1\n'+''.join(reversed(rows)))
 ws.write_text(f'CAO-WORKSPACE\t1\nrequire\t{names[0]}\t1.0.0\nuse\t{names[-1]}\tfragment\titem\nuse\t{names[0]}\tfragment\titem\n')
 lock=d/'lock';base=d/'base';exe=d/'exe';bad=d/'bad'
 run(m,'deps-lock',reg,ws,base)
 run(m,'deps-lock',reg,ws,lock,*flags);assert lock.read_bytes()==base.read_bytes()
 assert sum(x.startswith(b'package\t') for x in lock.read_bytes().splitlines())==N
 run(m,'deps-exe',reg,ws,lock,root,exe,*flags);assert run(exe)==b'1\n'
 run(m,'deps-lock',reg,ws,bad,'--native-graph-gate',a.old_graph.resolve(),'--native-lock-writer',writer,fail=True,expected=b'BadNativeGraphReceipt');assert not bad.exists()
 # A highest-version candidate induces a cycle; the lower acyclic candidate must win.
 package(names[1],'1.0.1','higher',[(names[0],'1.0.0'),(names[2],'1.0.0')],inc)
 idx.write_bytes(idx.read_bytes()+rows[-1].encode())
 again=d/'again';run(m,'deps-lock',reg,ws,again,*flags)
 assert again.read_bytes()==lock.read_bytes()
 # Force the same cyclic higher candidate.
 dep=reg/names[0]/'cao.deps';dep.write_text(dep.read_text().replace('^1.0.0','1.0.1'))
 run(m,'deps-lock',reg,ws,bad,*flags,fail=True,expected=b'DependencyCycle');assert not bad.exists()
a.receipt.write_text(json.dumps({'selected':N,'edges':e,'image_output':'1','native_default_lock_equal':True,'higher_cycle_backtrack':True,'forced_cycle_rejected':True,'cdg2_helper_rejected':True},indent=2)+'\n')
