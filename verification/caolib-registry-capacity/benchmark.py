#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Same 128-row scanner workload, alternating prior/candidate, Linux runtimes."""
import argparse, hashlib, json, os, statistics, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser()
for x in ('old','new','qemu','receipt'):p.add_argument(x,type=Path)
a=p.parse_args();assert __debug__
raw=b'CAO-REGISTRY\t1\n'+b''.join(f'package\tprovider\t1.0.{i}\tpath-{i:04d}-'.encode()+b'x'*48+b'\n' for i in range(128))
env={'PATH':'/nonexistent'}
out=[]
for t,isa in [('x64',None),('arm64','aarch64'),('riscv64','riscv64')]:
 q=[a.qemu.resolve()/('qemu-'+isa)] if isa else []
 times=[[],[]]; rss=[[],[]]; baseline=None
 for n in range(7):
  for i in (range(2) if n%2==0 else reversed(range(2))):
   tool=(a.old if i==0 else a.new).resolve()/t
   with tempfile.TemporaryFile() as inp, tempfile.TemporaryFile() as stdout:
    inp.write(raw);inp.seek(0)
    start=time.monotonic_ns()
    child=subprocess.Popen([*q,tool],stdin=inp,stdout=stdout,stderr=subprocess.DEVNULL,env=env)
    _,status,usage=os.wait4(child.pid,0)
    child.returncode=os.waitstatus_to_exitcode(status)
    elapsed=(time.monotonic_ns()-start)/1e6
    assert child.returncode==0
    stdout.seek(0);result=stdout.read()
   if baseline is None:baseline=result
   assert baseline==result
   times[i].append(elapsed);rss[i].append(usage.ru_maxrss)
 out.append({'target':t,'registry_rows':128,'input_bytes':len(raw),'receipt_sha256':hashlib.sha256(baseline).hexdigest(),'prior_ms':times[0],'new_ms':times[1],'median_prior_ms':statistics.median(times[0]),'median_new_ms':statistics.median(times[1]),'prior_max_rss_kib':rss[0],'new_max_rss_kib':rss[1],'median_prior_max_rss_kib':statistics.median(rss[0]),'median_new_max_rss_kib':statistics.median(rss[1]),'runtime':'QEMU user' if q else 'native x64'})
a.receipt.write_text(json.dumps({'schema':'cao-registry-scan-same-workload-v1','targets':out},indent=2)+'\n')
