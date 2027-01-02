#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Same-packet previous/current native Cao CMX process CPU, wall and peak RSS."""
import argparse,subprocess as sp,os,statistics,time,tempfile,json
from pathlib import Path
from fixtures import generate,frame,real,packet
p=argparse.ArgumentParser();p.add_argument('--prior',required=True,type=Path);p.add_argument('--receipt',required=True,type=Path);a=p.parse_args()
root=Path(__file__).resolve().parents[2]
m,hh,ii=generate(real[:4]+[real[5],real[4]],False,False)
small=frame(m,hh,*ii)
out={}
with tempfile.TemporaryDirectory() as td:
    d=Path(td);h=d/'runner'
    sp.run(['cc','-O2','-fPIE','-pie',root/'verification/fixtures/win64-coff-provider/pe-abi-harness.c','-o',h],check=True)
    prior=a.prior/'cao-coff-multi-link.exe';current=root/'native-toolchain/experimental/win64/cao-coff-multi-link.exe'
    for name,exe,pkt in (('old-six',prior,small),('new-six',current,small),('new-257',current,packet(257,True,True)),('new-4097',current,packet(4097,True,True))):
        wall=[];cpu=[];rss=[]
        for _ in range(12):
            with tempfile.TemporaryFile() as f,tempfile.TemporaryFile() as output:
                f.write(pkt);f.seek(0);start=time.perf_counter();pid=os.fork()
                if pid==0:
                    os.dup2(f.fileno(),0);os.dup2(output.fileno(),1);os.execve(h,[str(h),str(exe)],{'PATH':''})
                _,status,r=os.wait4(pid,0);assert os.waitstatus_to_exitcode(status)==0
                wall.append((time.perf_counter()-start)*1000);cpu.append((r.ru_utime+r.ru_stime)*1000);rss.append(r.ru_maxrss)
        out[name]={'packet_bytes':len(pkt),'runs':12,'wall_ms_median':statistics.median(wall),'cpu_ms_median':statistics.median(cpu),'rss_KiB_median':statistics.median(rss)}
a.receipt.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
