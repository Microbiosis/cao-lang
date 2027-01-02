#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Same native output for previous/current CMX name storage; CPU/wall/RSS."""
import argparse,json,os,statistics,subprocess as sp,tempfile,time
from pathlib import Path
from name_fixtures import root,many,frame,ret,app,grouped
p=argparse.ArgumentParser();p.add_argument('--prior',required=True,type=Path);p.add_argument('--receipt',required=True,type=Path);a=p.parse_args()
cur=root/'native-toolchain/experimental/win64/cao-coff-multi-link.exe'
prior=a.prior/'cao-coff-multi-link.exe'
small=frame(*grouped(63)[:2])
big=frame(many(16385,63),ret(b'benign',0))
section=frame(app(b'a_tail')[0],(root/'verification/win64-section-capacity/objects/sections-32767.obj').read_bytes())
out={}
with tempfile.TemporaryDirectory() as td:
    d=Path(td);h=d/'h'
    sp.run(['cc','-O2','-fPIE','-pie',root/'verification/fixtures/win64-coff-provider/pe-abi-harness.c','-o',h],check=True)
    def invoke(exe,pkt):
        q=sp.run([h,exe],input=pkt,env={'PATH':''},capture_output=True,timeout=120);assert q.returncode==0;return q.stdout
    for label,pkt in [('small-63',small),('16385-local-symbols-63-byte',big),('32767-sections',section)]:
        assert invoke(prior,pkt)==invoke(cur,pkt)
        for variant,exe in [('previous',prior),('current',cur)]:
            wall=[];cpu=[];rss=[]
            for _ in range(12):
                with tempfile.TemporaryFile() as f,tempfile.TemporaryFile() as output:
                    f.write(pkt);f.seek(0);start=time.perf_counter();pid=os.fork()
                    if pid==0:
                        os.dup2(f.fileno(),0);os.dup2(output.fileno(),1);os.execve(h,[str(h),str(exe)],{'PATH':''})
                    _,status,r=os.wait4(pid,0);assert os.waitstatus_to_exitcode(status)==0
                    wall.append((time.perf_counter()-start)*1000);cpu.append((r.ru_utime+r.ru_stime)*1000);rss.append(r.ru_maxrss)
            out[label+'-'+variant]={'packet_bytes':len(pkt),'runs':12,'wall_ms_median':statistics.median(wall),'cpu_ms_median':statistics.median(cpu),'rss_KiB_median':statistics.median(rss)}
a.receipt.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
