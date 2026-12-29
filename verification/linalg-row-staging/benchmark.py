#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare actual emitted old and new source package objects on Linux x86-64."""
import argparse, hashlib, json, statistics, subprocess as sp, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent;root=here.parents[1]
p=argparse.ArgumentParser();p.add_argument('old_package',type=Path);p.add_argument('compiler',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
assert __debug__
env={'PATH':'/nonexistent'}
def sha(b):return hashlib.sha256(b).hexdigest()
def run(*cmd,clean=False):return sp.check_output(cmd,env=env if clean else None)
with tempfile.TemporaryDirectory(prefix='cao-linalg-bench-') as tmp:
    d=Path(tmp);files={}
    for key,pkg in [('old',a.old_package),('new',root/'stdlib/native/linux-x64/linalg')]:
        src=pkg/'fragments/obj-linalg.cao';exe=d/(key+'-emitter');obj=d/(key+'.o');bin=d/('bench-'+key)
        run(a.compiler.resolve(),src.resolve(),exe,clean=True);obj.write_bytes(run(exe,clean=True))
        run('cc','-O2','-no-pie',here/'bench.c',obj,'-o',bin)
        files[key]={'source_bytes':src.stat().st_size,'object_bytes':obj.stat().st_size,'object_sha256':sha(obj.read_bytes())}
    cases=[]
    for m,k,n,tag,vec in [(1,1,1,21,0),(2,2,2,22,0),(4,4,4,22,0),(8,8,8,21,0),(8,8,8,22,0),(8,8,8,24,0),(8,8,1,21,1),(8,8,1,22,1),(8,8,1,24,1)]:
        times={'old':[],'new':[]};wall={'old':[],'new':[]};sums=set()
        for i in range(7):
            for key in ('old','new') if i%2==0 else ('new','old'):
                result=run(d/('bench-'+key),*map(str,(m,k,n,tag,vec,300000)),clean=True).split()
                times[key].append(float(result[0]));wall[key].append(float(result[1]));sums.add(int(result[2]))
        assert len(sums)==1
        med={key:statistics.median(v) for key,v in times.items()}
        cases.append({'shape':[m,k,n],'tag':tag,'method':47 if vec else 10,'calls_per_trial':300000,'cpu_ns_per_call':times,'wall_ns_per_call':wall,'median_cpu_ns':med,'cpu_time_reduction_percent':100*(med['old']-med['new'])/med['old'],'matching_checksum':sums.pop()})
    a.receipt.write_text(json.dumps({'schema':'cao-linalg-row-staging-benchmark-v1','runtime':'Linux x86-64 native, actual two emitted objects','files':files,'cases':cases},indent=2)+'\n')
