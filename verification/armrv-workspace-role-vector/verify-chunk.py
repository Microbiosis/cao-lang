#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Boundary test of real transfer_source compiled in a target component fixture."""
import argparse,json,hashlib,subprocess as sp,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('components',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();assert __debug__
rows=[]
for t,isa in [('arm64','aarch64'),('riscv64','riscv64')]:
 q=a.qemu.resolve()/f'qemu-{isa}';exe=a.components.resolve()/f'{t}-chunk'
 def run(n,path,rc,expected):
  r=sp.run([q,exe,str(n),str(path)],capture_output=True,env={'PATH':'/nonexistent'},timeout=30);assert r.returncode==rc and r.stdout==expected,(t,n,path,r.returncode,len(r.stdout))
 with tempfile.TemporaryDirectory() as td:
  path=Path(td)/'frame';profiles=[]
  for n in (14,240,241,481,482,600):
   size=8+68*n;raw=bytes((i*37+i//19)&255 for i in range(size));path.write_bytes(raw)
   run(n,'--author',0,raw);run(n,path,0,raw)
   for off in (0,16384 if size>16384 else size-1,size-1):
    bad=bytearray(raw);bad[off]^=1;path.write_bytes(bad)
    run(n,path,1,raw[:(off//16384)*16384])
   path.write_bytes(raw[:-1]);run(n,path,1,raw[:((size-1)//16384)*16384])
   path.write_bytes(raw+b'X');run(n,path,1,raw)
   profiles.append({'provider_roles':n,'descriptor_bytes':size,'exact_author_and_reviewed':True,'mismatch_truncation_trailing_refused':True})
  rows.append({'target':t,'component_sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),'profiles':profiles,'runtime':'matching QEMU-user; production helper component only','path_empty':True})
a.receipt.write_text(json.dumps({'schema':'cao-role-vector-chunk-component-v1','targets':rows},indent=2)+'\n')
