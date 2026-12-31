#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independently execute registry emitter chunks with both prior tool generations."""
import argparse, hashlib, importlib.util, json, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

root=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser()
for v in ('qemu','compilers','references','output'):p.add_argument(v,type=Path)
p.add_argument('--jobs',type=int,default=8)
a=p.parse_args(); assert __debug__
out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
spec=importlib.util.spec_from_file_location('previous',root/'verification/armrv-prel-lock/replay-native.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
env={'PATH':'/nonexistent'}
sha=lambda b:hashlib.sha256(b).hexdigest()
products={}; jobs=[]
for t,isa in [('x64',None),('arm64','aarch64'),('riscv64','riscv64')]:
 q=[a.qemu.resolve()/('qemu-'+isa)] if isa else []
 src=root/f'source/runtime/linux-{t}-workspace-registry.cao'
 ref=(a.references.resolve()/t).read_bytes()
 chunks=list(m.split(src.read_text(),800))
 assert b''.join(oracle for _,oracle in chunks)==ref
 for gen in (1,2):
  compiler=a.compilers.resolve()/t/f'g{gen}'; assert compiler.read_bytes()==(root/f'bootstrap/linux-{t}/cao').read_bytes()
  folder=out/t/f'g{gen}';folder.mkdir(parents=True,exist_ok=True)
  key=(t,gen); products[key]=(q,compiler,src,ref,chunks,folder)
  for i,(s,oracle) in enumerate(chunks):jobs.append((key,i,s,oracle))
def compile_chunk(job):
 key,i,s,oracle=job
 q,compiler,src,ref,chunks,folder=products[key]
 dest=folder/f'{i:04d}.bin'
 if dest.exists() and dest.read_bytes()==oracle:return
 with tempfile.TemporaryDirectory(dir=folder) as td:
  td=Path(td);cs=td/'emit.cao';ex=td/'emit';cs.write_text(s)
  subprocess.run([*q,compiler,cs,ex],env=env,check=True,timeout=600)
  received=subprocess.check_output([*q,ex],env=env,timeout=60)
  assert received==oracle,(key,i,sha(received),sha(oracle))
  tmp=td/'verified';tmp.write_bytes(received);tmp.replace(dest)
 print(*key,i,len(oracle),'verified',flush=True)
with ThreadPoolExecutor(max_workers=a.jobs) as pool:
 list(pool.map(compile_chunk,sorted(jobs,key=lambda x:(x[1],x[0]))))
receipts=[]
for (t,g),(q,compiler,src,ref,chunks,folder) in products.items():
 image=b''.join((folder/f'{i:04d}.bin').read_bytes() for i in range(len(chunks)))
 assert image==ref
 result=folder/'tool';result.write_bytes(image);result.chmod(0o755)
 if q:
  decoder=root/f'native-toolchain/experimental/linux-{t}/cao-sdk-rebuild'
  decoded=folder/'direct-decoded'
  if not decoded.exists():subprocess.run([*q,decoder,'--emit-native',src,decoded],env=env,check=True)
  assert decoded.read_bytes()==image
 receipts.append({'target':t,'generation':g,'compiler_sha256':sha(compiler.read_bytes()),'source_sha256':sha(src.read_bytes()),'chunks':len(chunks),'chunk_bytes':800,'binary_sha256':sha(image),'bytes':len(image),'direct_native_decoder_matches':bool(q),'runtime':'QEMU-user' if q else 'native Linux x64'})
(out/'dual.json').write_text(json.dumps({'schema':'cao-registry-scanner-dual-v1','products':receipts,'empty_path':True},indent=2)+'\n')
