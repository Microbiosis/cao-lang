#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Linux Win64 ABI harness launch/CPU/RSS benchmark and independent ar listing."""
import subprocess as sp, os, tempfile, time, json, statistics, struct, hashlib
from pathlib import Path
import argparse
from fixtures import frame, ar, ordinary, imports, app, head, import_tail
repo=Path(__file__).resolve().parents[2]
os.chdir(repo)
parser=argparse.ArgumentParser()
parser.add_argument('--prior',type=Path,required=True,help='previous Win64 executable directory')
parser.add_argument('--receipt',type=Path,required=True)
parser.add_argument('--ar-receipt',type=Path,required=True)
args=parser.parse_args()
prior=(args.prior/'cao-coff-multi-link.exe').resolve()
curr=Path('native-toolchain/experimental/win64/cao-coff-multi-link.exe').resolve()
out={}
with tempfile.TemporaryDirectory() as td:
 d=Path(td);h=d/'runner';sp.run(['cc','-O2','-fPIE','-pie','verification/fixtures/win64-coff-provider/pe-abi-harness.c','-o',h],check=True)
 for typ in ('ordinary','import'):
  for n,exe,tag in [(16,prior,'prior16'),(16,curr,'new16'),(4096,prior,'prior4096'),(4096,curr,'new4096'),(16385,curr,'new16385')]:
   pkt=frame(app,ar(ordinary(n))) if typ=='ordinary' else frame(app,head,import_tail,ar(imports(n)))
   wall=[];cpu=[];rss=[]
   for i in range(12):
    with tempfile.TemporaryFile() as f, tempfile.TemporaryFile() as output:
     f.write(pkt);f.seek(0);start=time.perf_counter();pid=os.fork()
     if pid==0:
      os.dup2(f.fileno(),0);os.dup2(output.fileno(),1);os.execve(h,[str(h),str(exe)],{'PATH':''})
     _,status,r=os.wait4(pid,0);assert os.waitstatus_to_exitcode(status)==0
     wall.append((time.perf_counter()-start)*1000);cpu.append((r.ru_utime+r.ru_stime)*1000);rss.append(r.ru_maxrss)
   out[typ+'-'+tag]={'members':n,'packet_bytes':len(pkt),'runs':12,'wall_ms_median':statistics.median(wall),'CPU_ms_median':statistics.median(cpu),'max_RSS_KiB_median':statistics.median(rss)}
 # Independent standard ar reader confirms actual archive record count.
 a=ar(ordinary(16385));f=d/'wide.lib';f.write_bytes(a)
 read=sp.check_output(['ar','t',f]).splitlines();assert len(read)==16385
 assert read[0]==b'm0000000.obj' and read[-1]==b'm0016384.obj'
 args.ar_receipt.write_text(f'GNU ar t: {len(read)} ordinary records, first={read[0].decode()} last={read[-1].decode()}\narchive sha256={hashlib.sha256(a).hexdigest()}\n')
args.receipt.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out,indent=2))
