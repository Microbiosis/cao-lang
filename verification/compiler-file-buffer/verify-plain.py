#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the ordinary compiler, not a Python evaluator or alternate frontend."""
import argparse, hashlib, json, os, random, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('prior',type=Path);p.add_argument('candidate',type=Path)
p.add_argument('--receipt',type=Path,required=True);p.add_argument('--jobs',type=int,default=3)
a=p.parse_args();root=Path(__file__).resolve().parents[2];env={'PATH':'/nonexistent'}
old,new=[x.resolve() for x in (a.prior,a.candidate)]
ops={line.split('\t')[1]:line.split('\t')[2] for line in (root/'examples/vm/opcodes.tsv').read_text().splitlines()[1:]}
alphabet=sorted(set(''.join(ops)));assert len(alphabet)==16 and len(ops)==36
cases=[]
# Every glyph pair at top level: disallow unpaired loops; use explicit valid
# paired examples for the loop glyphs. No ABI calls in ordinary compilation.
for x in alphabet:
 for y in alphabet:
  pair=x+y
  ok=pair in ops and pair not in ('？草','？？')
  cases.append((f'pair-{ord(x):04x}-{ord(y):04x}',pair.encode(),ok))
for name,s,ok in [
 ('empty','',True),('space',' \t\r\n',True),('gap','草·\t？艹\r\n',True),('split','草 ·',False),
 ('loop','··？草草·？？？艹',True),('unmatched','？？？草',False),('depth120','？草'*120+'？？'*120,True),
 ('depth121','？草'*121+'？？'*121,True),('fullwidth','草·\u3000',False),('bom','\ufeff草·',False),('truncated','草',False)]:cases.append((name,s.encode(),ok))
for i,b in enumerate([b'\xff',b'\x80',b'\xc0\xaf',b'\xed\xa0\x80',b'\0',b'\xe8\x89']):cases.append((f'utf8-{i}',b,False))
# Deterministic real mixed source, balanced internal loops and I/O present.
rng=random.Random(20261230);prims=[k for k in ops if k not in ('？草','？？')]
for i in range(8):
 code=''.join(rng.choice(prims) for _ in range(500))
 cases.append((f'mixed-{i}',code.encode(),True))
# Exhaustive pair tests for x64; entire positive corpus cross-emitted on 3
# other targets too. Explicit invalid edge cases on all targets.
tasks=[]
for target in ('linux-x64','linux-arm64','linux-riscv64','win64'):
 for name,s,ok in cases:
  if target=='linux-x64' or ok or not name.startswith('pair-'):tasks.append((target,name,s,ok))
with tempfile.TemporaryDirectory(prefix='cao-core-plain-') as td:
 base=Path(td)
 def one(job):
  target,name,s,ok=job;d=base/f'{target}-{name}';d.mkdir();src=d/'source.cao';src.write_bytes(s);out=[]
  for label,exe in [('prior',old),('candidate',new)]:
   dst=d/label;r=subprocess.run([exe,target,src,dst],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120)
   assert (r.returncode==0)==ok,(target,name,label,r.returncode,r.stderr[:100]);assert dst.exists()==ok,(target,name,label)
   if ok:out.append(dst.read_bytes())
  if ok:
   if target=="linux-x64":assert out[0][:256]==out[1][:256] and out[0][5632:]==out[1][5632:] and out[0][256:5632]==old.read_bytes()[256:5632] and out[1][256:5632]==new.read_bytes()[256:5632],(target,name)
   else:assert out[0]==out[1],(target,name)
  return {'target':target,'case':name,'accepted':ok,'bytes':len(out[0]) if ok else 0,'prior_sha256':hashlib.sha256(out[0]).hexdigest() if ok else None,'candidate_sha256':hashlib.sha256(out[1]).hexdigest() if ok else None}
 with ThreadPoolExecutor(max_workers=a.jobs) as pool:
  rows=list(pool.map(one,tasks))
 # Explicit output collision retains sentinel, missing source preserves absence.
 for exe in (old,new):
  src=base/'present';src.write_text('草·');dst=base/'occupied';dst.write_bytes(b'KEEP')
  r=subprocess.run([exe,src,dst],env=env,capture_output=True);assert r.returncode and dst.read_bytes()==b'KEEP'
  dst=base/'absent';r=subprocess.run([exe,base/'missing',dst],env=env,capture_output=True);assert r.returncode and not dst.exists()
report={'schema':'cao-plain-core-differential-v1','prior_sha256':hashlib.sha256(old.read_bytes()).hexdigest(),'candidate_sha256':hashlib.sha256(new.read_bytes()).hexdigest(),'ordinary_x64_host_cross_emit':True,'rows':rows,'collision_and_missing_refusals':4}
a.receipt.write_text(json.dumps(report,indent=2)+'\n');print(len(rows),'exact differential cases')
