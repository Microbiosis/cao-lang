#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Large candidate registries through the actual bound manager SDK entry."""
import argparse, hashlib, json, struct, subprocess, tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser()
p.add_argument('managers',type=Path)
p.add_argument('qemu',type=Path)
p.add_argument('receipt',type=Path)
a=p.parse_args(); assert __debug__
env={'PATH':'/nonexistent'}
sha=lambda b:hashlib.sha256(b).hexdigest()
def run(*args,data=b'',fail=False):
 r=subprocess.run([str(v) for v in args],input=data,env=env,capture_output=True,timeout=600)
 assert (r.returncode!=0)==fail,(args,r.returncode,r.stderr[-500:])
 return r.stdout
def task(spec):
 t,isa,tag=spec
 q=[a.qemu.resolve()/('qemu-'+isa)] if isa else []
 manager=[*q,a.managers.resolve()/('caolib-'+t)]
 with tempfile.TemporaryDirectory(prefix='cao-actual-wide-bound-') as td:
  d=Path(td); reg=d/'registry'; reg.mkdir(); lic=(root/'LICENSE').read_bytes()
  def package(name,version,rel,fragment,req=()):
   p=reg/rel;(p/'fragments').mkdir(parents=True); (p/'LICENSE').write_bytes(lic)
   (p/'fragments/emit.cao').write_bytes(fragment)
   (p/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{sha(lic)}\nfile\tfragment\temit\t{sha(fragment)}\n')
   if req:(p/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t{y}\n' for x,y in req))
   return f'package\t{name}\t{version}\t{rel}\n'
  ws=d/'workspace'; idx=reg/'cao.registry'; contract=d/'abi'; lock=d/'lock'; exe=d/'app'
  if q:
   f=root/'verification/armrv-trio/fixtures'
   src={r:(f/f'{tag}-{n}-object.cao').read_bytes() for r,n in [('app','app-direct'),('stdlib','stdlib'),('provider','provider-stdlib')]}
   listing=package('app','1.0.0','app',src['app'],(('stdlib','1.0.0'),('provider','^1.0.0')))
   listing+=package('stdlib','1.0.0','stdlib',src['stdlib'])
   listing+=''.join(package('provider',f'1.0.{i}',f'version-{i:04d}-'+'x'*45,src['provider'],(('stdlib','1.0.0'),)) for i in range(1,1023))
   ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\n'+''.join(f'use\t{r}\tfragment\temit\n' for r in ('app','stdlib','provider')))
   contract.write_bytes(b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n')
   args=['--armrv-author','linux-'+t,contract,'--runner',q[0]]
   desired=b'\x2a\x00'; data=struct.pack('<HH',9,10)
   version='1.0.1022'
  else:
   src=(root/'examples/native/static-provider.cao').read_bytes()
   listing=''.join(package('provider',f'1.0.{i}',f'version-{i:04d}-'+'x'*45,src) for i in range(1,1025))
   ws.write_text('CAO-WORKSPACE\t1\nrequire\tprovider\t^1.0.0\nuse\tprovider\tfragment\temit\n')
   ex=root/'examples/native'; prov=ex/'provider'; bind=d/'bind'
   lines=(ex/'ember-provider.caobind').read_text().splitlines(); lines[0]='CAO-SOURCE-BIND 1 '+sha(src)
   bind.write_text('\n'.join(lines)+'\n')
   args=[bind,'--provider-object',*[prov/x for x in ('ember.tsv','ember.lock','ember.o','ember-object.lock')]]
   desired=bytes.fromhex('4406ffff');data=b'\x01';version='1.0.1024'
  idx.write_text('CAO-REGISTRY\t1\n'+listing)
  assert idx.stat().st_size>65536 and len(idx.read_bytes().splitlines())==1025
  run(*manager,'deps-lock',reg,ws,lock)
  assert f'package\tprovider\t{version}\t'.encode() in lock.read_bytes()
  run(*manager,'deps-check',reg,ws,lock)
  run(*manager,'deps-exe',reg,ws,lock,root,exe,*args)
  assert run(*q,exe,data=data)==desired
  digest=sha(exe.read_bytes())
  replay=d/'replay';run(*manager,'deps-exe',reg,ws,lock,root,replay,*args)
  assert replay.read_bytes()==exe.read_bytes()
  run(*manager,'deps-exe',reg,ws,lock,root,exe,*args,fail=True)
  assert sha(exe.read_bytes())==digest
  idx.write_bytes(idx.read_bytes()+listing.splitlines()[0].encode()+b'\n')
  bad=d/'bad';run(*manager,'deps-exe',reg,ws,lock,root,bad,*args,fail=True);assert not bad.exists()
  print(t,version,desired.hex(),flush=True)
  return {'target':t,'candidates':1024,'selected_provider':version,'runtime_output_hex':desired.hex(),'image_sha256':digest,'exact_locked_rebuild':True,'duplicate_and_occupied_output_refused':True}
with ThreadPoolExecutor(max_workers=3) as pool:
 results=list(pool.map(task,[('x64',None,None),('arm64','aarch64','arm'),('riscv64','riscv64','rv')]))
a.receipt.write_text(json.dumps({'schema':'cao-caolib-registry-bound-v1','targets':results},indent=2)+'\n')
