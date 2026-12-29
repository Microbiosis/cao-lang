#!/usr/bin/env python3
"""Actual public lowering driver, checked mode selected by source size."""
import argparse,hashlib,json,os,statistics,struct,subprocess,tempfile,time
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('baseline',type=Path);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--pairs',type=int,default=5)
a=p.parse_args();assert a.pairs>=3
root=Path(__file__).resolve().parents[2];base=a.baseline.resolve()
def h(x):return hashlib.sha256(x).hexdigest()
with tempfile.TemporaryDirectory() as td:
 d=Path(td);src=d/'checked.cao';count=d/'calls';count.write_bytes(b'\0\0\xa3')
 # 1080000 UTF-8 bytes, 2.88 million primitive additions.
 # All groups cancel modulo 256; no massive code emission confound.
 src.write_bytes(('曹草'*180000).encode());assert src.stat().st_size>838860
 frame=bytes([2,0,0])+src.read_bytes()+b'\xff'
 def sample(cmd,data):
  with tempfile.TemporaryFile() as i,tempfile.TemporaryFile() as o:
   i.write(data);i.seek(0);t=time.monotonic()
   pr=subprocess.Popen([str(x) for x in cmd],stdin=i,stdout=o,env={'PATH':'/nonexistent'})
   _,status,u=os.wait4(pr.pid,0);pr.returncode=os.waitstatus_to_exitcode(status);assert pr.returncode==0
   wall=time.monotonic()-t;o.seek(0);out=o.read()
   return {'cpu_seconds':u.ru_utime+u.ru_stime,'wall_seconds':wall,'maxrss_kib':u.ru_maxrss,'bytes':len(out),'sha256':h(out)},out
 report={'source_bytes':src.stat().st_size,'expanded_primitives':2880000,'pairs':a.pairs}
 for stage in ('plan','lower'):
  rows={'prior':[],'candidate':[]};expected=None
  for k in range(a.pairs):
   for label,r in [('prior',base),('candidate',root)] if k%2==0 else [('candidate',root),('prior',base)]:
    tool=r/'native-toolchain/linux-x64'
    cmd=[tool/'native-source-plan'] if stage=='plan' else [r/'native-toolchain/experimental/linux-x64/cao-lower-x64',tool,src,count]
    row,out=sample(cmd,frame if stage=='plan' else b'')
    if expected is None:expected=out
    assert out==expected
    if stage=='plan':assert out==b'\xa4\xa7'
    rows[label].append(row)
  report[stage]={'rows':rows,'median':{label:{k:statistics.median(row[k] for row in v) for k in ('cpu_seconds','wall_seconds','maxrss_kib')} for label,v in rows.items()}}
  a.receipt.write_text(json.dumps(report,indent=2)+'\n')
  print(stage,report[stage]['median'],flush=True)
