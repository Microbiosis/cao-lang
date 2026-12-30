#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Raw CMR1 capacity: exact record bytes, valid ELF members and real execution."""
import argparse, hashlib, json, struct, subprocess as sp, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[2];fix=root/'verification/armrv-trio/fixtures'
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--target',choices=('arm64','riscv64'));a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'};abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
limit=65536;bundle_max=8+14*(4+limit)
def h(b):return hashlib.sha256(b).hexdigest()
def members(b):
 assert b[:4]==b'CMR1';at=8;out=[]
 for _ in range(struct.unpack_from('<I',b,4)[0]):
  n=struct.unpack_from('<I',b,at)[0];at+=4;out.append(b[at:at+n]);at+=n
 assert at==len(b);return out
def pack(objs):return b'CMR1'+struct.pack('<I',len(objs))+b''.join(struct.pack('<I',len(x))+x for x in objs)
def pad(objs,n):
 extra=n-len(pack(objs));assert extra>=0;out=[]
 for x in objs:
  k=min(extra,limit-len(x));out.append(x+bytes(k));extra-=k
 assert extra==0 and len(pack(out))==n;return pack(out)
def verify(spec):
 t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);tool=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio'
 def run(exe,*args,data=b'',rc=0):
  r=sp.run([q,exe,*args],input=data,capture_output=True,env=env,timeout=120);assert r.returncode==rc,(t,r.returncode,rc,args,r.stderr[:100]);return r.stdout
 def req(s,obj):return struct.pack('<4sIII',b'CBI3',len(s),len(abi),len(obj))+s+abi+obj
 def locked(role,s,obj):return struct.pack('<4sIIIII',b'CBL3',m,role,len(s),len(abi),len(obj))+b''.join(h(x).encode() for x in (s,abi,obj))+s+abi+obj
 def auth(role,s,obj):
  got=run(tool,'--author-'+['app','stdlib','provider'][role-1],data=req(s,obj));assert got==locked(role,s,obj);return got
 pref=auth(1,b'app',(fix/f'{tag}-app-direct.o').read_bytes())+auth(2,b'std',(fix/f'{tag}-stdlib.o').read_bytes())
 rows=[];negative=0
 with tempfile.TemporaryDirectory(prefix='cao-wide-cmr1-') as td:
  image=Path(td)/'app'
  for count,sizes in ((3,(65535,65536,65537,131073)),(14,(bundle_max,))):
   objs=members((fix/f'{tag}-provider-bundle-{count}.cmr').read_bytes());base=auth(3,b'provider',pack(objs));reference=run(tool,data=pref+base)
   for n in sizes:
    payload=pad(objs,n);record=auth(3,b'provider',payload);exe=run(tool,data=pref+record);assert exe==reference
    image.write_bytes(exe);image.chmod(0o755);assert run(image,data=struct.pack('<HH',9,10))==struct.pack('<H',19+count+2)
    bad=bytearray(record);bad[-1]^=1
    assert not run(tool,data=pref+bad,rc=1);negative+=1
    assert not run(tool,data=pref+record[:-1],rc=1);negative+=1
    assert not run(tool,data=pref+record+b'X',rc=1);negative+=1
    rows.append({'bytes':n,'members':count,'member_lengths':list(map(len,members(payload))),'record_sha256':h(record),'image_sha256':h(exe),'application_result':19+count+2})
  objs=members((fix/f'{tag}-provider-bundle-3.cmr').read_bytes())
  over=objs[0]+bytes(limit+1-len(objs[0]))
  # The next wide-object generation accepts individual members above the
  # historical size. The old CMR1 fixtures remain valid and exact.
  auth(3,b'provider',over)
  assert run(tool,data=pref+auth(3,b'provider',pack([over,*objs[1:]])))==run(tool,data=pref+auth(3,b'provider',pack(objs)))
  bad_packets=[pack(objs)+b'X',pack(objs)[:-1],b'CMR1'+struct.pack('<I',15)+bytes(64)]
  for bad in bad_packets:
   assert not run(tool,'--author-provider',data=req(b'provider',bad),rc=1);negative+=1
   assert not run(tool,data=pref+locked(3,b'provider',bad),rc=1);negative+=1
  # Raw application / standard library also accept a larger object.
  for role,name in ((1,'app-direct'),(2,'stdlib')):
   obj=(fix/f'{tag}-{name}.o').read_bytes();obj+=bytes(limit+1-len(obj));auth(role,b'x',obj)
  for n in (bundle_max+1,0xffffffff):
   assert not run(tool,'--author-provider',data=struct.pack('<4sIII',b'CBI3',1,len(abi),n)+b'X',rc=1);negative+=1
 return {'target':t,'runtime':'matching QEMU-user','cases':rows,'negative_cases':negative,'historical_aggregate_fixture_bytes':bundle_max,'historical_member_fixture_bytes':limit,'wide_member_accepted':True,'path_empty':True}
specs=[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)];specs=[s for s in specs if not a.target or s[0]==a.target]
with ThreadPoolExecutor(max_workers=len(specs)) as ex:rows=list(ex.map(verify,specs))
a.receipt.write_text(json.dumps({'schema':'cao-wide-cmr1-v1','targets':rows},indent=2)+'\n');print(json.dumps(rows),flush=True)
