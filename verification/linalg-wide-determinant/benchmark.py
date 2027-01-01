#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Descriptive paired CPU timings of native emitted old/new package objects."""
import argparse,json,os,statistics,subprocess as sp,tempfile
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('old',type=Path);p.add_argument('new',type=Path);p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();here=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp);bins={}
 for name,obj in [('old',a.old),('new',a.new)]:
    bins[name]=d/name;sp.run(['cc','-O2','-no-pie',here/'bench.c',obj,'-o',bins[name]],check=True)
 cpu=min(os.sched_getaffinity(0));os.sched_setaffinity(0,{cpu})
 result={}
 for method,n,count in ((38,1,200000),(38,3,200000),(46,8,200000),(38,4,2000),(38,8,2000)):
    key=f'{method}:{n}';samples={'old':[],'new':[]};expected=None
    for i in range(7):
      for name in (('old','new') if i%2==0 else ('new','old')):
        if method==38 and n>3 and name=='old':continue
        t,k=sp.check_output([bins[name],str(method),str(n),str(count)],text=True).split()
        if expected is None:expected=k
        assert k==expected
        samples[name].append(float(t))
    result[key]={'calls':count,'samples':samples,'median':{k:statistics.median(v) for k,v in samples.items() if v},'checksum':expected}
 a.receipt.write_text(json.dumps({'cpu':cpu,'results':result},indent=2)+'\n')
