#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Selected-vector movement while retaining independent mixed data pools."""
import argparse, hashlib, json, struct, subprocess as sp, tempfile
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[2];fix=root/'verification/armrv-trio/fixtures'
sys.path.insert(0,str(root/'verification/armrv-wide-object'))
from fixtures import pack
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();assert __debug__
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';h=lambda x:hashlib.sha256(x).hexdigest();rows=[]
for t,isa,tag,m in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]:
 q=a.qemu.resolve()/('qemu-'+isa);new=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio';old=a.baseline.resolve()/f'{t}-trio'
 def run(tool,data,*args,rc=0):
  r=sp.run([q,tool,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=300);assert r.returncode==rc,(t,tool,args,r.returncode,r.stderr)
  if rc:assert not r.stdout
  return r.stdout
 def record(role,raw):
  sc=b'selected-data';vals=[sc,abi,raw];return struct.pack('<4sIIIII',b'CBL3',m,role,*map(len,vals))+b''.join(h(x).encode() for x in vals)+b''.join(vals)
 def req(raw):return struct.pack('<4sIII',b'CBI3',len(b'selected-data'),len(abi),len(raw))+b'selected-data'+abi+raw
 app=(fix/f'{tag}-app-data-origin.o').read_bytes();std=(fix/f'{tag}-stdlib-data-origin.o').read_bytes()
 objs=[(fix/f'{tag}-provider-dataonly-{k}.o').read_bytes() for k in ('entry','helper','extra','constants','state')]
 prefix=record(1,app)+record(2,std);small=prefix+record(3,pack(objs));assert run(new,small)==run(old,small)
 def rename(raw,i):
  for name in (b'cao_provider_bias',b'provider_ptr',b'provider_state',b'provider_zero'):
   replacement=(f'd{i:03d}').encode()+name[4:];assert len(replacement)==len(name)
   raw=raw.replace(name+b'\0',replacement+b'\0')
  return raw
 # Insert 31 distinct RO pointer + RW/BSS pairs before the real constants and
 # state. The original app reads the final resident data through PREL32.
 extras=[rename(obj,i) for i in range(31) for obj in objs[3:]]
 raw=pack(objs[:3]+extras+objs[3:]);rec=record(3,raw)
 assert run(new,req(raw),'--author-provider')==rec
 run(old,req(raw),'--author-provider',rc=1);run(old,prefix+rec,rc=1)
 image=run(new,prefix+rec);assert run(new,prefix+rec)==image
 with tempfile.TemporaryDirectory() as td:
  exe=Path(td)/'app';exe.write_bytes(image);exe.chmod(0o755)
  for x,y in ((9,10),(0,0),(100,200)):assert run(exe,struct.pack('<HH',x,y))==struct.pack('<H',x+y+70)
  run(exe,struct.pack('<HH',65535,1),rc=6)
  # Every copied pointer references its own renamed writable state. Decode
  # PT_LOAD data, verify the 32 pointers independently by following each
  # signed relative access and reading the initialized value 11.
  phoff=struct.unpack_from('<Q',image,32)[0];n=struct.unpack_from('<H',image,56)[0]
  ph=[struct.unpack_from('<IIQQQQQQ',image,phoff+56*i) for i in range(n)]
  ro=next(x for x in ph if x[:2]==(1,4));rw=next(x for x in ph if x[:2]==(1,6))
  ptrs=[]
  for at in range(ro[2],ro[2]+ro[5],4):
   delta=struct.unpack_from('<i',image,at)[0];dest=at+delta
   if rw[2]<=dest<=rw[2]+rw[5]-4 and struct.unpack_from('<I',image,dest)[0]==11:ptrs.append(dest)
  assert len(ptrs)==32 and len(set(ptrs))==32,(t,ptrs)
 for bad in (pack(objs[:3]+extras+objs[3:-1]),pack(objs[:3]+extras+[extras[-1]]+objs[3:])):
  run(new,prefix+record(3,bad),rc=1)
 rows.append({'target':t,'selected':len(objs)+len(extras)+2,'independent_readonly_pointer_targets':len(ptrs),'image_sha256':h(image),'image_bytes':len(image),'result_9_10':89,'old_refused':True,'missing_duplicate_refused':True,'path_empty':True})
 print(rows[-1],flush=True)
a.receipt.write_text(json.dumps({'schema':'cao-selected-vector-data-v1','targets':rows},indent=2)+'\n')
