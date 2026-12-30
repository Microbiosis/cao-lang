#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual compiler-source expansion headroom, not a larger application format."""
import argparse,hashlib,json,subprocess as sp,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('prior',type=Path);p.add_argument('candidate',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
r=Path(__file__).resolve().parents[2];prior=(a.prior/'source/compiler.cao').read_bytes();new=(r/'source/compiler.cao').read_bytes();compiler=a.candidate.resolve();env={'PATH':'/nonexistent'};h=lambda b:hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory(prefix='cao-prefix-capacity-') as td:
 t=Path(td);rows=[]
 for label,src,n,ok in [('prior',prior,700,False),('candidate',new,700,True),('candidate-overflow',new,900,False)]:
  # Cold deliberately unreachable loop: clear the tape cell, then output N
  # times within a zero-entry loop. Native code still reserves these slots.
  ext=src+b'\n'+('··？草'+'·艹'*n+'？？\n').encode()
  f=t/(label+'.cao');f.write_bytes(ext);dst=t/(label+'.exe')
  proc=sp.run([compiler,'linux-x64',f,dst],env=env,capture_output=True,timeout=300)
  assert (proc.returncode==0)==ok and dst.exists()==ok,(label,proc.returncode,proc.stderr)
  row={'case':label,'additional_unreachable_outputs':n,'accepted':ok,'source_sha256':h(ext)}
  if ok:
   dst.chmod(0o755);out=t/'app';sp.run([dst,r/'examples/sixteen.cao',out],env=env,check=True,timeout=120)
   assert sp.check_output([out],env=env)==b'20\n';row.update(compiler_sha256=h(dst.read_bytes()),application_sha256=h(out.read_bytes()),output='20\n')
  rows.append(row)
a.receipt.write_text(json.dumps({'schema':'cao-shared-prefix-headroom-v1','container_bytes':529920,'path_empty':True,'rows':rows},indent=2)+'\n')
print('actual 700 extra cold outputs enabled; 900 rejected, generated compiler runs')
