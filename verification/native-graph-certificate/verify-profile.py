#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Real 1024-package full native graph/lock/build profile (all Linux targets)."""
import argparse,hashlib,json,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('target',choices=('x64','arm64','riscv64'));p.add_argument('receipt',type=Path);a=p.parse_args()
root=Path(__file__).resolve().parents[2];work=a.work.resolve();t=a.target
isa={'x64':None,'arm64':'aarch64','riscv64':'riscv64'}[t]
q=[work/'qemu/usr/bin'/('qemu-'+isa)] if isa else []
m=[*q,work/'managers'/('caolib-'+t)]
profile=work/'profile';d=work/('full-'+t);reg=d/'registry';ws=d/'workspace'
flags=['--native-workspace',profile,*(['--native-lock-runner',q[0]] if q else []),'--native-registry',root/f'native-toolchain/experimental/linux-{t}/cao-workspace-registry']
h=lambda b:hashlib.sha256(b).hexdigest()
timings={}
def call(label,*args,fail=False):
 start=time.monotonic()
 r=subprocess.run([str(x) for x in args],env={'PATH':'/nonexistent'},capture_output=True,timeout=1800)
 timings[label]=round(time.monotonic()-start,3)
 assert (r.returncode!=0)==fail,(label,args,r.returncode,r.stderr[-1000:])
 print(t,label,timings[label],flush=True)
 return r
# Existing fixture archives may be reused, but no archive is required.
names=[f'p-{i:04d}-'+'x'*55 for i in range(1024)]
lic=(root/'LICENSE').read_bytes();inc='草·\n'.encode();emit='？艹\n'.encode()
if not reg.exists():
 reg.mkdir(parents=True)
 for i,name in enumerate(names):
  loc=reg/name;(loc/'fragments').mkdir(parents=True)
  src=emit if i==0 else inc
  (loc/'LICENSE').write_bytes(lic);(loc/'fragments/emit.cao').write_bytes(src)
  (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\temit\t{h(src)}\n')
  if i+1<len(names):(loc/'cao.deps').write_text(f'CAO-DEPS\t1\nrequire\t{names[i+1]}\t1.0.0\n')
 (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{n}\t1.0.0\t{n}\n' for n in reversed(names)))
 ws.write_text(f'CAO-WORKSPACE\t1\nrequire\t{names[0]}\t1.0.0\nuse\t{names[-1]}\tfragment\temit\nuse\t{names[0]}\tfragment\temit\n')
expected=f'CAO-DEPS-LOCK\t1\nworkspace\t{h(ws.read_bytes())}\n'
for n in names:
 loc=reg/n;dp=loc/'cao.deps'
 expected+=f'package\t{n}\t1.0.0\t{h((loc/"cao.package").read_bytes())}\t{h(dp.read_bytes()) if dp.exists() else "-"}\n'
expected+=f'use\t{names[-1]}\t1.0.0\tfragment\temit\t{h(inc)}\nuse\t{names[0]}\t1.0.0\tfragment\temit\t{h(emit)}\n'
lock=d/'cdg3-lock';base=d/'baseline-1024';app=d/'cdg3-app'
call('lock',*m,'deps-lock',reg,ws,lock,*flags)
data=lock.read_bytes()
assert data==expected.encode() and len([x for x in data.splitlines() if x.startswith(b'package\t')])==1024
if base.exists():assert data==base.read_bytes()
call('check',*m,'deps-check',reg,ws,lock,*flags)
call('exe',*m,'deps-exe',reg,ws,lock,root,app,*flags)
assert call('run',*q,app).stdout==b'1\n'
# Forced real cyclic graph: graph gate must reject it (and not publish a lock).
names=sorted(x.name for x in reg.iterdir() if x.is_dir());last=reg/names[-1]/'cao.deps';assert not last.exists()
last.write_text(f'CAO-DEPS\t1\nrequire\t{names[0]}\t1.0.0\n')
bad=d/'cdg3-cycle'
# Only graph gate (no version gate or writer overhead) for this negative case.
gflags=['--native-graph-gate',profile/f'native-workspace/linux-{t}/graph','--native-lock-writer',profile/f'native-workspace/linux-{t}/lock-write',*(['--native-lock-runner',q[0]] if q else [])]
try:
 r=call('cycle',*m,'deps-lock',reg,ws,bad,*gflags,fail=True)
 assert b'DependencyCycle' in r.stderr and not bad.exists(),r.stderr
finally:last.unlink()
a.receipt.write_text(json.dumps({'target':t,'selected':1024,'lock_bytes':len(data),'lock_sha256':h(data),'exe_sha256':h(app.read_bytes()),'runtime':'QEMU-user' if q else 'native Linux x64','full_native_profile':True,'output':'1','cycle_rejected':True,'elapsed_s':timings},indent=2)+'\n')
