#!/usr/bin/env python3
"""Paired actual lowering and source-plan timing on identical legal sources."""
import argparse,hashlib,json,os,statistics,struct,subprocess,tempfile,time
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--pairs',type=int,default=5)
a=p.parse_args();assert a.pairs>=3
root=Path(__file__).resolve().parents[2];base=a.baseline.resolve()
prior_v3=subprocess.run([base/'native-toolchain/linux-x64/native-source-plan'],input=b'\x03\0\0\xff',capture_output=True,env={'PATH':'/nonexistent'},check=True).stdout==b'\xa4\xa7'
profiles={'small':('草· ·· 曹草 ·· ··\n'*2048).encode(),'mixed':('草曹 草操 艹曹 艹操 屮· 槽· 䒑· 糙· 襙· 艚· 螬·\n'*64).encode(),'large':('曹草'*180000).encode(),'exact_old_cap':('曹草'*262144).encode()}
def sha(b):return hashlib.sha256(b).hexdigest()
def sample(cmd,data):
 with tempfile.TemporaryFile() as i,tempfile.TemporaryFile() as o:
  i.write(data);i.seek(0);t=time.monotonic()
  pr=subprocess.Popen([str(x) for x in cmd],stdin=i,stdout=o,env={'PATH':'/nonexistent'})
  _,status,u=os.wait4(pr.pid,0);pr.returncode=os.waitstatus_to_exitcode(status);assert pr.returncode==0
  wall=time.monotonic()-t;o.seek(0);out=o.read()
  return {'cpu_seconds':u.ru_utime+u.ru_stime,'wall_seconds':wall,'maxrss_kib':u.ru_maxrss,'bytes':len(out),'sha256':sha(out)},out
report={'schema':'cao-plan-streaming-v3-benchmark','pairs':a.pairs,'affinity':sorted(os.sched_getaffinity(0)),'baseline':subprocess.check_output(['git','rev-parse','HEAD'],cwd=base,text=True).strip(),'profiles':{}}
with tempfile.TemporaryDirectory() as td:
 d=Path(td);src=d/'source';cnt=d/'count';cnt.write_bytes(b'\0\0\xa3')
 for name,raw in profiles.items():
  src.write_bytes(raw);item={'source_bytes':len(raw)}
  for stage in ('plan','lower'):
   rows={'prior':[],'candidate':[]};expected=None
   for k in range(a.pairs):
    for label,r in (('prior',base),('candidate',root)) if k%2==0 else (('candidate',root),('prior',base)):
     tool=r/'native-toolchain/linux-x64'
     mode=(1 if len(raw)<=838860 else 2) if label=='prior' and not prior_v3 else 3
     cmd=[tool/'native-source-plan'] if stage=='plan' else [r/'native-toolchain/experimental/linux-x64/cao-lower-x64',tool,src,cnt]
     row,out=sample(cmd,bytes([mode,0,0])+raw+b'\xff' if stage=='plan' else b'')
     if expected is None:expected=out
     assert out==expected
     rows[label].append(row)
   item[stage]={'rows':rows,'median':{l:{k:statistics.median(row[k] for row in v) for k in ('cpu_seconds','wall_seconds','maxrss_kib')} for l,v in rows.items()},'frame_bytes':len(expected),'sha256':sha(expected)}
   if stage=='plan':item['records']=(len(expected)-2)//5
   print(name,stage,item[stage]['median'],flush=True)
  report['profiles'][name]=item
  a.receipt.write_text(json.dumps(report,indent=2)+'\n')
