#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Alternating 48-node actual lock creation with identical inputs and receipt."""
import argparse, hashlib, json, os, statistics, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser()
for k in ('managers','baseline','qemu','receipt'):p.add_argument(k,type=Path)
a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'}
h=lambda b:hashlib.sha256(b).hexdigest()
out=[]
with tempfile.TemporaryDirectory() as td:
 d=Path(td);reg=d/'registry';reg.mkdir();license=b'MIT\n';src='·艹\n'.encode()
 names=[f'pkg-{i:03d}' for i in range(48)]
 for i,n in enumerate(names):
  loc=reg/n;(loc/'fragments').mkdir(parents=True)
  (loc/'LICENSE').write_bytes(license);(loc/'fragments/emit.cao').write_bytes(src)
  (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{n}\t1.0.0\nlicense\t{h(license)}\nfile\tfragment\temit\t{h(src)}\n')
  if i+1<len(names):(loc/'cao.deps').write_text(f'CAO-DEPS\t1\nrequire\t{names[i+1]}\t1.0.0\n')
 (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{n}\t1.0.0\t{n}\n' for n in names))
 ws=d/'workspace';ws.write_text(f'CAO-WORKSPACE\t1\nrequire\t{names[0]}\t1.0.0\nuse\t{names[-1]}\tfragment\temit\n')
 for t,isa in [('x64',None),('arm64','aarch64'),('riscv64','riscv64')]:
  q=[a.qemu.resolve()/('qemu-'+isa)] if isa else [];times=[[],[]];rss=[[],[]];expected=None
  for n in range(7):
   for i in (range(2) if n%2==0 else reversed(range(2))):
    manager=(a.baseline if i==0 else a.managers).resolve()/('caolib-'+t)
    target=d/f'{t}-{n}-{i}.lock'
    start=time.monotonic_ns();child=subprocess.Popen([*q,manager,'deps-lock',reg,ws,target],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    _,status,usage=os.wait4(child.pid,0);child.returncode=os.waitstatus_to_exitcode(status)
    elapsed=(time.monotonic_ns()-start)/1e6;assert child.returncode==0
    result=target.read_bytes()
    if expected is None:expected=result
    assert result==expected
    times[i].append(elapsed);rss[i].append(usage.ru_maxrss)
  out.append({'target':t,'packages':48,'lock_sha256':h(expected),'prior_ms':times[0],'new_ms':times[1],'prior_peak_rss_kib':rss[0],'new_peak_rss_kib':rss[1],'median_prior_ms':statistics.median(times[0]),'median_new_ms':statistics.median(times[1]),'median_prior_rss_kib':statistics.median(rss[0]),'median_new_rss_kib':statistics.median(rss[1])})
a.receipt.write_text(json.dumps({'schema':'cao-graph-same-workload-v1','targets':out},indent=2)+'\n')
