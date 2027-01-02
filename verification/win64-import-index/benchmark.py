#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native CMX and independent CWP writer, identical inputs, CPU/wall/RSS."""
import argparse,os,statistics,time,tempfile,json,subprocess as sp,sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'verification/win64-import-capacity'))
from fixtures import generate,frame,archive,real
p=argparse.ArgumentParser();p.add_argument('--prior',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
dist=root/'native-toolchain/experimental/win64'
def packet(n,archive_input=False):
    names=[(f'probe_{i:05}'.encode(),b'cao-test.dll',0) for i in range(n)]
    m,h,i=generate(names,True,True,True)
    return b'CMX2'+frame(m,h,*([archive(i)] if archive_input else i))[4:]
m,h,i=generate(real[:4]+[real[5],real[4]],False,False);small=frame(m,h,*i)
out={}
with tempfile.TemporaryDirectory() as td:
    d=Path(td);runner=d/'runner';sp.run(['cc','-O2','-fPIE','-pie',root/'verification/fixtures/win64-coff-provider/pe-abi-harness.c','-o',runner],check=True)
    def invoke(exe,pkt):
        r=sp.run([runner,exe],input=pkt,env={'PATH':''},capture_output=True,timeout=240);assert r.returncode==0;return r.stdout
    producer='cao-coff-multi-link.exe';writer='cao-coff-pe-link.exe'
    direct=packet(4097);arch=packet(4097,True)
    carrier=invoke(a.prior/producer,direct)
    assert carrier==invoke(dist/producer,direct)==invoke(a.prior/producer,arch)==invoke(dist/producer,arch)
    assert invoke(a.prior/writer,carrier)==invoke(dist/writer,carrier)
    for label,exe,pkt in [('small-6',producer,small),('explicit-4097',producer,direct),('archive-4097',producer,arch),('writer-4097',writer,carrier)]:
        assert invoke(a.prior/exe,pkt)==invoke(dist/exe,pkt)
        for variant,base in [('previous',a.prior),('current',dist)]:
            wall=[];cpu=[];rss=[]
            for _ in range(12):
                with tempfile.TemporaryFile() as f,tempfile.TemporaryFile() as output:
                    f.write(pkt);f.seek(0);start=time.perf_counter();pid=os.fork()
                    if pid==0:
                        os.dup2(f.fileno(),0);os.dup2(output.fileno(),1)
                        os.execve(runner,[str(runner),str(base/exe)],{'PATH':''})
                    _,status,r=os.wait4(pid,0);assert os.waitstatus_to_exitcode(status)==0
                    wall.append((time.perf_counter()-start)*1000);cpu.append((r.ru_utime+r.ru_stime)*1000);rss.append(r.ru_maxrss)
            out[label+'-'+variant]={'packet_bytes':len(pkt),'runs':12,'wall_ms_median':statistics.median(wall),'cpu_ms_median':statistics.median(cpu),'rss_KiB_median':statistics.median(rss)}
    for label in ['small-6','explicit-4097','archive-4097','writer-4097']:
        out[label+'-CPU-ratio']=out[label+'-previous']['cpu_ms_median']/out[label+'-current']['cpu_ms_median']
a.receipt.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
