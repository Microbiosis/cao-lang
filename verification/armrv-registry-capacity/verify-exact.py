#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exact-version native authoring and interleaved unchanged-workload measures."""
import argparse,hashlib,json,os,shutil,statistics,subprocess as sp,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('baseline',type=Path);p.add_argument('receipt',type=Path);a=p.parse_args()
assert __debug__
env={'PATH':'/nonexistent'};h=lambda x:hashlib.sha256(x).hexdigest()
def tree(d):return {str(p.relative_to(d)):p.read_bytes() for p in d.rglob('*') if p.is_file()}
def check(*args,rc=0):
 p=sp.run([str(a) for a in args],env=env,capture_output=True,timeout=120)
 assert p.returncode==rc,(args,p.returncode,p.stderr)
 return p.stdout
results=[]
for t,isa in [('arm64','aarch64'),('riscv64','riscv64')]:
 q=a.qemu.resolve()/('qemu-'+isa);sdk=root/f'native-toolchain/experimental/linux-{t}';integrity=sdk/'cao-workspace-integrity'
 with tempfile.TemporaryDirectory() as td:
  d=Path(td);reg=d/'registry';reg.mkdir();ws=d/'workspace';rows=[]
  def pkg(name,version,rel,data,deps=''):
   r=reg/rel;(r/'fragments').mkdir(parents=True);lic=b'fixture license\n';(r/'LICENSE').write_bytes(lic);(r/'fragments/part.cao').write_bytes(data)
   (r/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\nfile\tfragment\tpart\t{h(data)}\n')
   if deps:(r/'cao.deps').write_text(deps)
   rows.append(f'package\t{name}\t{version}\t{rel}\n')
  pkg('app','1.0.0','app','·艹\n'.encode(),'CAO-DEPS\t1\nrequire\tbase\t1.0.0\n')
  pkg('base','1.0.0','base','草·\n'.encode())
  for i in range(1022):pkg('base',f'2.0.{i}',f'base-{i:04d}-'+'y'*45,'草·\n'.encode())
  ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tbase\tfragment\tpart\nuse\tapp\tfragment\tpart\n')
  def setrows(n):
   (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(rows[:n]))
  def cmd(which,dest):
   replay=sdk/'cao-workspace-replay' if which=='new' else a.baseline.resolve()/t/'cao-workspace-replay'
   return [str(x) for x in (q,replay,'--runner',q,'--lock-exact',integrity,reg,ws,dest)]
  setrows(128);out=d/'old';check(*cmd('old',out));gold=tree(out)
  samples={'old':[],'new':[]}
  for i in range(3):
   for which in ('old','new') if i%2==0 else ('new','old'):
    out=d/f'{which}-{i}';p=sp.Popen(cmd(which,out),env=env,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
    _,status,u=os.wait4(p.pid,0);p.returncode=os.waitstatus_to_exitcode(status);assert p.returncode==0 and tree(out)==gold
    samples[which].append({'cpu_seconds':u.ru_utime+u.ru_stime,'rss_kib':u.ru_maxrss})
  for n in (129,1024):
   setrows(n);out=d/f'wide-{n}';check(*cmd('new',out));assert tree(out)==gold
   check(*cmd('old',d/'prior-gate'),rc=1);assert not (d/'prior-gate').exists()
  # The exact author result remains the same even when newer incompatible
  # versions are present at the end, and its plan really produces output.
  image=d/'image'
  check(q,sdk/'cao-workspace-replay','--runner',q,root/f'bootstrap/linux-{t}/cao',integrity,out/'plan/build.csp',out/'plan',image)
  assert check(q,image)==b'\x01'
  result={'target':t,'same_lock_plan_128_129_1024':True,'registry_bytes':(reg/'cao.registry').stat().st_size,'output_hex':'01','samples':samples,'medians':{k:{f:statistics.median(x[f] for x in v) for f in ('cpu_seconds','rss_kib')} for k,v in samples.items()}}
  results.append(result);print(t,result,flush=True)
a.receipt.write_text(json.dumps({'schema':'cao-native-registry-exact-v1','targets':results},indent=2)+'\n')
