#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check complete native profile still uses the new serializer and fixed CDG2 boundary."""
import argparse, hashlib, json, subprocess, tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('target');p.add_argument('receipt',type=Path);a=p.parse_args()
work=a.work.resolve();t=a.target;root=Path(__file__).resolve().parents[2]
isa={'x64':None,'arm64':'aarch64','riscv64':'riscv64'}[t]
q=[work/'qemu/usr/bin'/('qemu-'+isa)] if isa else []
m=[*q,work/'managers'/('caolib-'+t)]
flags=['--native-workspace',work/'profile',*(['--native-lock-runner',q[0]] if q else []),'--native-registry',root/f'native-toolchain/experimental/linux-{t}/cao-workspace-registry']
h=lambda b:hashlib.sha256(b).hexdigest()
def call(*args,fail=False):
 r=subprocess.run([str(x) for x in args],env={'PATH':'/nonexistent'},capture_output=True,timeout=600)
 assert (r.returncode!=0)==fail,(args,r.returncode,r.stderr[:500])
 return r
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);lic=b'MIT\n';src='草·\n'.encode();reg=d/'registry';reg.mkdir();ws=d/'work';idx=reg/'cao.registry'
 names=[f'unit-{i:02}' for i in range(49)]
 for n in names:
  loc=reg/n;(loc/'fragments').mkdir(parents=True);(loc/'LICENSE').write_bytes(lic);(loc/'fragments/item.cao').write_bytes(src)
  (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{n}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\titem\t{h(src)}\n')
 ws.write_text(f'CAO-WORKSPACE\t1\nrequire\t{names[0]}\t1.0.0\nuse\t{names[0]}\tfragment\titem\n')
 for count in [48,49]:
  for i in range(count):
   dep=reg/names[i]/'cao.deps'
   if i+1<count:dep.write_text(f'CAO-DEPS\t1\nrequire\t{names[i+1]}\t1.0.0\n')
   else:dep.unlink(missing_ok=True)
  idx.write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{x}\t1.0.0\t{x}\n' for x in names[:count]))
  lock=d/f'lock-{count}'
  if count==48:
   base=d/'baseline';call(*m,'deps-lock',reg,ws,base);call(*m,'deps-lock',reg,ws,lock,*flags);assert lock.read_bytes()==base.read_bytes();call(*m,'deps-check',reg,ws,lock,*flags)
  else:
   r=call(*m,'deps-lock',reg,ws,lock,*flags,fail=True);assert b'NativeGraphPackageLimit' in r.stderr and not lock.exists(),r.stderr
a.receipt.write_text(json.dumps({'target':t,'cdl2_profile_48':True,'cdg2_refused_49':True},indent=2)+'\n')
