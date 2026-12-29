#!/usr/bin/env python3
"""Paired timing of checked-budget plan accounting; require exact outputs."""
import argparse, hashlib, json, os, statistics, struct, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('baseline',type=Path)
p.add_argument('--receipt',type=Path,required=True)
p.add_argument('--pairs',type=int,default=7)
a=p.parse_args();assert a.pairs>=5
root=Path(__file__).resolve().parents[2];prior=a.baseline.resolve()
tools=[x/'native-toolchain/linux-x64/native-source-plan' for x in (prior,root)]
ops=[r.split('\t')[1] for r in (root/'examples/vm/opcodes.tsv').read_text().splitlines()[1:] if r.split('\t')[2] not in ('[',']')]
profiles={
 'mixed':(' '.join(ops)+'\n').encode()*512,
 'clear_stress':('草· ·· 曹草 ·· ··\n'*8192).encode()+(root/'examples/native/static-provider.cao').read_bytes(),
 'compound':('草曹 草操 艹曹 艹操 屮· 槽· 䒑· 糙· 襙· 艚· 螬·\n'*512).encode(),
 'movement':('艹草 漕· 曺· 艹艹 曹曹 操操\n'*2048).encode()}
report={'baseline':subprocess.check_output(['git','rev-parse','HEAD'],cwd=prior,text=True).strip(),'pairs':a.pairs,'affinity':sorted(os.sched_getaffinity(0)),'profiles':{}}
env={'PATH':'/nonexistent'}
def h(b):return hashlib.sha256(b).hexdigest()
def sample(exe,frame):
 with tempfile.TemporaryFile() as i,tempfile.TemporaryFile() as o:
  i.write(frame);i.seek(0);t=time.monotonic_ns()
  child=subprocess.Popen([exe],stdin=i,stdout=o,env=env)
  _,status,usage=os.wait4(child.pid,0);child.returncode=os.waitstatus_to_exitcode(status)
  assert child.returncode==0
  elapsed=(time.monotonic_ns()-t)/1e9;o.seek(0)
  return {'wall_seconds':elapsed,'cpu_seconds':usage.ru_utime+usage.ru_stime,'maxrss_kib':usage.ru_maxrss},o.read()
for name,src,mode in [(name,src,2) for name,src in profiles.items()]+[('small-fast-mixed',profiles['mixed'],1)]:
 assert len(src)<=838860
 ts=''.join(src.decode().split());assert len(ts)%2==0
 bind=sum(ts[i:i+2]=='曹操' for i in range(0,len(ts),2));assert bind<=512
 frame=bytes([mode])+struct.pack('<H',bind)+src+b'\xff'
 _,expected=sample(tools[0],frame);assert expected[:1]==b'\xa4' and expected[-1:]==b'\xa7'
 r={'mode':mode,'source_bytes':len(src),'skeleton_records':(len(expected)-2)//5,'skeleton_sha256':h(expected),'prior':[],'candidate':[]}
 for k in range(a.pairs):
  for i in ((0,1) if k%2==0 else (1,0)):
   row,actual=sample(tools[i],frame);assert actual==expected
   r[('prior','candidate')[i]].append(row)
 r['medians']={v:{k:statistics.median(row[k] for row in r[v]) for k in ('wall_seconds','cpu_seconds','maxrss_kib')} for v in ('prior','candidate')}
 report['profiles'][name]=r
 a.receipt.write_text(json.dumps(report,indent=2)+'\n')
 print(name,r['medians'],flush=True)
