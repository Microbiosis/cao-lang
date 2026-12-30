#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Component proof: actual approved-lock copy and ordered-role parser, not linking."""
import argparse, hashlib, json, struct, subprocess as sp, tempfile
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('qemu',type=Path);p.add_argument('components',type=Path)
p.add_argument('workspace',type=Path);p.add_argument('lock',type=Path)
p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
body=a.lock.read_bytes();assert len(body)>65536
count=sum(x.startswith(b'use\t') for x in body.splitlines());assert count==1000
rows=[]
with tempfile.TemporaryDirectory(prefix='cao-lock-component-') as td:
 d=Path(td);out=d/'copy';bad=d/'bad'
 for target,isa in [('arm64','aarch64'),('riscv64','riscv64')]:
  exe=a.components.resolve()/f'{target}-lock-component'
  base=[a.qemu.resolve()/f'qemu-{isa}',exe,a.workspace.resolve()]
  r=sp.run([*base,a.lock.resolve(),out],env={'PATH':'/nonexistent'},capture_output=True,check=True)
  assert r.stdout==struct.pack('<I',count) and out.read_bytes()==body
  out.unlink()
  for variant in [body[:-1],body[:-1]+b'\x00\n',b'a'*500001+b'\n']:
   bad.write_bytes(variant)
   r=sp.run([*base,bad,out],env={'PATH':'/nonexistent'},capture_output=True)
   assert r.returncode==1 and not out.exists() and not r.stdout
  rows.append({'target':target,'roles':count,'lock_bytes':len(body),'sha256':hashlib.sha256(body).hexdigest(),'byte_exact_copy_and_ordered_roles':True,'bad_inputs_refused':3,'path_empty':True})
a.receipt.write_text(json.dumps({'schema':'cao-dependency-lock-component-v1','targets':rows},indent=2)+'\n')
