#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Rebuild all ten target SDK tools using actual two x64 Cao generations.

Every source chunk is compiled to target machine code and executed in its
matching QEMU, and each reconstructed product is compared with the official
native decoder and release bytes. This is cross-host reconstruction, not
matching-target compiler reconstruction (tested separately for the core).
"""
import argparse, concurrent.futures as cf, hashlib, json, runpy, subprocess as sp, tempfile
from pathlib import Path
r=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser(description=__doc__);p.add_argument('qemu',type=Path);p.add_argument('compilers',type=Path);p.add_argument('output',type=Path);p.add_argument('--jobs',type=int,default=4);p.add_argument('--chunk',type=int,default=800);a=p.parse_args();assert __debug__
split=runpy.run_path(str(r/'verification/armrv-prel-lock/replay-native.py'))['split'];env={'PATH':'/nonexistent'};h=lambda b:hashlib.sha256(b).hexdigest()
compilers=[(a.compilers/f'g{g}').resolve() for g in (1,2)];assert compilers[0].read_bytes()==compilers[1].read_bytes()
products={};jobs=[];a.output.mkdir(parents=True,exist_ok=True)
for target,isa in [('arm64','aarch64'),('riscv64','riscv64')]:
 q=(a.qemu/f'qemu-{isa}').resolve();dist=r/'native-toolchain/experimental'/f'linux-{target}'
 for tool in ('sdk-rebuild','workspace-replay','workspace-build','workspace-integrity','workspace-range','prel-link-trio','workspace-registry','workspace-solve','workspace-sdk','package-pack'):
  sname='trio' if tool=='prel-link-trio' else tool;src=r/'source/runtime'/f'linux-{target}-{sname}.cao';ref=(dist/f'cao-{tool}').read_bytes();chunks=list(split(src.read_text(),a.chunk));assert b''.join(z[1] for z in chunks)==ref
  for g,compiler in enumerate(compilers,1):
   k=(target,tool,g);out=a.output/target/tool/f'g{g}';out.mkdir(parents=True,exist_ok=True);products[k]=(out,compiler,src,ref,chunks,q,dist)
   jobs.extend((k,i,text,oracle) for i,(text,oracle) in enumerate(chunks))
jobs.sort(key=lambda x:(x[1],x[0]))
def build(job):
 k,i,text,oracle=job;out,compiler,src,ref,chunks,q,dist=products[k];f=out/f'{i:04d}.bin'
 if f.is_file() and f.read_bytes()==oracle:return
 with tempfile.TemporaryDirectory(dir=out) as td:
  td=Path(td);s=td/'source.cao';e=td/'emit';s.write_text(text);sp.run([compiler,'linux-'+k[0],s,e],env=env,check=True,timeout=120);got=sp.check_output([q,e],env=env,timeout=30);assert got==oracle,(k,i,h(got),h(oracle));(td/'checked').write_bytes(got);(td/'checked').replace(f)
with cf.ThreadPoolExecutor(max_workers=a.jobs) as pool:
 for i,_ in enumerate(pool.map(build,jobs),1):
  if i%50==0 or i==len(jobs):print(i,'/',len(jobs),flush=True)
rows=[]
for k,(out,compiler,src,ref,chunks,q,dist) in products.items():
 got=b''.join((out/f'{i:04d}.bin').read_bytes() for i in range(len(chunks)));assert got==ref
 f=out/'tool';f.write_bytes(got);f.chmod(0o755)
 decoded=out/'decoded';sp.run([q,dist/'cao-sdk-rebuild','--emit-native',src,decoded],env=env,check=True,timeout=120);assert decoded.read_bytes()==got
 rows.append({'target':k[0],'tool':k[1],'generation':k[2],'compiler_sha256':h(compiler.read_bytes()),'source_sha256':h(src.read_bytes()),'sha256':h(got),'bytes':len(got),'chunks':len(chunks),'official_target_decoder_equal':True})
(a.output/'receipt.json').write_text(json.dumps({'schema':'cao-core-cross-target-product-v1','compiler_host':'Linux x86-64','emitter_runtime':'matching QEMU-user','chunk_limit':a.chunk,'path_empty':True,'rows':rows},indent=2)+'\n');print('all',len(rows),'products exact')
