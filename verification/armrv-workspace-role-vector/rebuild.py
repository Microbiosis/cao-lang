#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exact target-compiler chunk reconstruction using separately verified generations."""
import argparse, concurrent.futures, hashlib, importlib.util, json, os, subprocess as sp, tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[2];p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('compilers',type=Path);p.add_argument('references',type=Path);p.add_argument('output',type=Path);p.add_argument('--jobs',type=int,default=8);p.add_argument('--chunk',type=int,default=800);p.add_argument('--tool',choices=('replay','range','build'),help='rebuild only one changed tool');a=p.parse_args();assert __debug__
s=importlib.util.spec_from_file_location('replay',root/'verification/armrv-prel-lock/replay-native.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);env={'PATH':'/nonexistent'};a.output.mkdir(parents=True,exist_ok=True)
def h(x):return hashlib.sha256(x).hexdigest()
products={};jobs=[]
for t,isa in [('arm64','aarch64'),('riscv64','riscv64')]:
 q=a.qemu.resolve()/('qemu-'+isa)
 for tool,srcname in [(x,'workspace-'+x) for x in ('replay','range','build')]:
  if a.tool and a.tool!=tool:continue
  src=root/f'source/runtime/linux-{t}-{srcname}.cao';ref=(a.references/f'{t}-{tool}').read_bytes();chunks=list(m.split(src.read_text(),a.chunk));assert b''.join(x[1] for x in chunks)==ref
  for gen in (1,2):
   compiler=a.compilers.resolve()/t/f'g{gen}';assert compiler.read_bytes()==(root/f'bootstrap/linux-{t}/cao').read_bytes()
   key=(t,tool,gen);d=a.output/t/tool/f'g{gen}';d.mkdir(parents=True,exist_ok=True);products[key]=(d,compiler,src,ref,chunks,q)
   for i,(text,oracle) in enumerate(chunks):jobs.append((key,i,text,oracle))
# Iterate by chunk index so both generations / both tools and targets make progress.
jobs.sort(key=lambda x:(x[1],x[0]))
def build(job):
 key,i,text,oracle=job;d,compiler,src,ref,chunks,q=products[key];out=d/f'{i:04d}.bin'
 if out.exists() and out.read_bytes()==oracle:return key,i
 with tempfile.TemporaryDirectory(dir=d) as td:
  td=Path(td);s=td/'emit.cao';e=td/'emit';s.write_text(text);sp.run([q,compiler,s,e],env=env,check=True,timeout=900);got=sp.check_output([q,e],env=env,timeout=60);assert got==oracle,(key,i,h(got),h(oracle));tmp=td/'verified';tmp.write_bytes(got);tmp.replace(out)
 print(*key,i,'verified',len(oracle),flush=True);return key,i
with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
 for _ in pool.map(build,jobs):pass
receipt=[]
for key,(d,compiler,src,ref,chunks,q) in products.items():
 t,tool,gen=key;got=b''.join((d/f'{i:04d}.bin').read_bytes() for i in range(len(chunks)));assert got==ref;out=d/'tool';out.write_bytes(got);out.chmod(0o755)
 # The target's official direct decoder must also produce exactly the same bytes.
 decoder=root/f'native-toolchain/experimental/linux-{t}/cao-sdk-rebuild';decoded=d/'direct-decoded';sp.run([q,decoder,'--emit-native',src,decoded],env=env,check=True);assert decoded.read_bytes()==got
 receipt.append({'target':t,'tool':tool,'generation':gen,'compiler_sha256':h(compiler.read_bytes()),'source_sha256':h(src.read_bytes()),'chunks':len(chunks),'chunk_limit':a.chunk,'output_sha256':h(got),'bytes':len(got),'official_decoder_matches':True,'runtime':'matching QEMU-user','path_empty':True})
(a.output/'dual.json').write_text(json.dumps({'schema':'cao-workspace-role-vector-chunk-rebuild-v1','products':receipt},indent=2)+'\n');print(json.dumps(receipt),flush=True)
