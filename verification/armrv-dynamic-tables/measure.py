#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare identical CBL3 inputs under matching QEMU-user; includes emulator cost."""
import argparse,hashlib,json,struct,subprocess as sp,time,statistics,tempfile,os
from pathlib import Path
from fixtures import fix,root
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('baseline',type=Path);p.add_argument('receipt',type=Path);a=p.parse_args()
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';h=lambda b:hashlib.sha256(b).hexdigest()
rows=[]
with tempfile.TemporaryDirectory() as td:
 for t,isa,tag,m in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]:
  src=b'table-measure';q=a.qemu.resolve()/('qemu-'+isa);before=a.baseline.resolve()/f'{t}-trio';after=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio'
  payload=b''
  for i,k in enumerate(('app-direct','stdlib','provider'),1):
   o=(fix/f'{tag}-{k}.o').read_bytes();payload+=struct.pack('<4sIIIII',b'CBL3',m,i,len(src),len(abi),len(o))+b''.join(h(x).encode() for x in (src,abi,o))+src+abi+o
  out={k:[] for k in ('before','after')};image=None
  for i in range(7):
   for key,tool in ([('before',before),('after',after)] if i%2==0 else [('after',after),('before',before)]):
    with tempfile.TemporaryFile() as inp,tempfile.TemporaryFile() as output,tempfile.TemporaryFile() as err:
     inp.write(payload);inp.seek(0);start=time.monotonic_ns()
     proc=sp.Popen([q,tool],stdin=inp,stdout=output,stderr=err,env={'PATH':'/nonexistent'})
     _,status,usage=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status)
     elapsed=(time.monotonic_ns()-start)/1e6
     err.seek(0);assert proc.returncode==0,err.read()
     output.seek(0);result=output.read()
    if image is None:image=result
    assert result==image
    out[key].append({'wall_ms':round(elapsed,3),'host_maxrss_kib':usage.ru_maxrss})
  rows.append({'target':t,'input_sha256':h(payload),'input_bytes':len(payload),'output_sha256':h(image),'output_bytes':len(image),'samples':out,'median_wall_ms':{k:statistics.median([x['wall_ms'] for x in v]) for k,v in out.items()},'median_host_maxrss_kib':{k:statistics.median([x['host_maxrss_kib'] for x in v]) for k,v in out.items()}})
a.receipt.write_text(json.dumps({'schema':'cao-armrv-dynamic-tables-identical-input-v1','note':'Concurrent QEMU-user/host wall and RSS measurements include emulator and scheduling noise; not native speed or guest peak memory.','targets':rows},indent=2)+'\n')
