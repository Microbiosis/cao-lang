#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual ordinary native raw compiler across every byte selector."""
import argparse,hashlib,json,subprocess as sp
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('prior',type=Path);p.add_argument('candidate',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();env={'PATH':'/nonexistent'};h=lambda b:hashlib.sha256(b).hexdigest()
prior,candidate=a.prior.resolve(),a.candidate.resolve()
def check(s):
 raw=bytes([s])+'操？·艹'.encode()+b'\0' if s>=0 else b''
 x=sp.run([prior],input=raw,env=env,capture_output=True,timeout=60)
 y=sp.run([candidate],input=raw,env=env,capture_output=True,timeout=60)
 assert (x.returncode,x.stdout,x.stderr)==(y.returncode,y.stdout,y.stderr)
 assert len(y.stdout)==(529920 if 1<=s<=4 else 0)
 return {'selector':s,'exit':y.returncode,'output_bytes':len(y.stdout),'output_sha256':h(y.stdout),'stderr_sha256':h(y.stderr)}
with ThreadPoolExecutor(max_workers=4) as e:rows=list(e.map(check,range(-1,256)))
a.receipt.write_text(json.dumps({'schema':'cao-shared-prefix-raw-native-v1','rows':rows,'all_exact':True,'path_empty':True},indent=2)+'\n')
print('257 actual selector/EOF comparisons exact')
