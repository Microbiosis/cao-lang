#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Alternating paired actual compiler builds, same inputs and output hashes."""
import argparse, hashlib, json, os, statistics, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('runner',type=Path);p.add_argument('prior',type=Path);p.add_argument('candidate',type=Path)
p.add_argument('--pairs',type=int,default=5);p.add_argument('--cpu',type=int)
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();assert a.pairs>=5
if a.cpu is not None:os.sched_setaffinity(0,{a.cpu})
r=Path(__file__).resolve().parents[2]
ops={row.split('\t')[1]:row.split('\t')[2] for row in (r/'examples/vm/opcodes.tsv').read_text().splitlines()[1:]}
def sha(b):return hashlib.sha256(b).hexdigest()
report={'environment':'Linux x86-64 Win64 ABI harness; not native Windows OS','schema':'cao-win64-input-buffer-paired-v1','prior_sha256':sha(a.prior.read_bytes()),'candidate_sha256':sha(a.candidate.read_bytes()),'affinity':sorted(os.sched_getaffinity(0)),'pairs':a.pairs,'profiles':{}}
with tempfile.TemporaryDirectory(prefix='cao-core-benchmark-') as td:
 t=Path(td);work=t/'mixed.cao';work.write_text('草· 草艹 曹草 操草 漕· 曺· ··\n'*1024);pad=t/'padding.cao';pad.write_bytes(b' '*131072+'操？·艹'.encode())
 for name,src in [('small',r/'examples/sixteen.cao'),('vm',r/'examples/cao-vm.cao'),('source_plan',r/'source/tools/native-source-plan.cao'),('mixed',work),('whitespace-128k',pad),('compiler',r/'source/compiler.cao')]:
  b=src.read_bytes();tokens=''.join(b.decode().split());row={'source_bytes':len(b),'expanded_primitives':sum(len(ops[x]) for x in (tokens[i:i+2] for i in range(0,len(tokens),2))),'prior':[],'candidate':[]};expected=None
  for i in range(a.pairs):
   for label,exe in ([('prior',a.prior),('candidate',a.candidate)] if i%2==0 else [('candidate',a.candidate),('prior',a.prior)]):
    dst=t/'out';start=time.monotonic_ns();proc=subprocess.Popen([a.runner.resolve(),exe.resolve(),'win64',src,dst],env={'PATH':'/nonexistent'},stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    _,st,u=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(st);wall=(time.monotonic_ns()-start)/1e9
    assert proc.returncode==0,(name,label,proc.stderr.read());proc.stderr.close()
    output=dst.read_bytes();dst.unlink()
    if expected is None:expected=output;row.update(elf_bytes=len(output),elf_sha256_prior=sha(output),code_sha256=sha(output[5632:]))
    assert output[:1536]==expected[:1536] and output[5632:]==expected[5632:]
    row[label].append({'wall_seconds':wall,'cpu_seconds':u.ru_utime+u.ru_stime,'peak_rss_kib':u.ru_maxrss})
  row['medians']={k:{m:statistics.median(v[m] for v in row[k]) for m in ('wall_seconds','cpu_seconds','peak_rss_kib')} for k in ('prior','candidate')}
  report['profiles'][name]=row;print(name,row['medians'],flush=True);a.receipt.write_text(json.dumps(report,indent=2)+'\n')
