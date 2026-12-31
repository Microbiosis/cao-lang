#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare identical accepted frames, using host Linux process peak RSS."""
import argparse,json,os,statistics,struct,tempfile,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('old',type=Path);p.add_argument('new',type=Path);p.add_argument('receipt',type=Path);a=p.parse_args()
def pack(v):return struct.pack(f'<{len(v)}I',*v)
n=4096
raw=b'CDP2'+pack([n,n,1,1,0,n-1,*([1]*n)])+b''.join(pack([1,i+1,1,i+1]) if i+1<n else pack([0]) for i in range(n))
expected=b'\xa7'+pack(range(n))
result={}
for label,exe in [('old',a.old),('new',a.new)]:
    times=[];rss=[]
    for i in range(7):
        t=time.monotonic()
        with tempfile.TemporaryFile() as inp,tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
            inp.write(raw);inp.seek(0)
            actions=[(os.POSIX_SPAWN_DUP2,f.fileno(),i) for i,f in enumerate((inp,out,err))]
            pid=os.posix_spawn(exe.resolve(),[str(exe.resolve())],{'PATH':'/nonexistent'},file_actions=actions)
            _,status,usage=os.wait4(pid,0)
            out.seek(0);err.seek(0)
            assert status==0 and out.read()==expected and not err.read()
        times.append(round((time.monotonic()-t)*1000,3));rss.append(usage.ru_maxrss)
    result[label]={'elapsed_ms':times,'median_ms':statistics.median(times),'rss_kib':rss,'median_rss_kib':statistics.median(rss)}
a.receipt.write_text(json.dumps({'slots':n,'identical_receipt':True,'runs':result},indent=2)+'\n')
