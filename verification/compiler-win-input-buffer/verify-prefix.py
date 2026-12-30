#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent primitive interpreter for the prefix, across every selector.
Valid output matches actual prior ELF/PE images, full tape state matches the
prior program including invalid selectors; unchanged suffix is checked.
"""
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import argparse,hashlib,json
p=argparse.ArgumentParser();p.add_argument('prior',type=Path);p.add_argument('candidate',type=Path);p.add_argument('--win-runtime',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
r=Path(__file__).resolve().parents[2];ops={x.split('\t')[1]:x.split('\t')[2] for x in (r/'examples/vm/opcodes.tsv').read_text().splitlines()[1:]}
h=lambda b:hashlib.sha256(b).hexdigest()
old=(a.prior/'source/compiler.cao').read_text().split();new=a.candidate.read_text().split()
end_old=36005;end_new=len(new)-len(old)+end_old
assert old[end_old:]==new[end_new:]
assert old[end_old]=='漕·'
def machine(tokens):
 prim=''.join(ops[x] for x in tokens)
 stack=[];jump={}
 for i,c in enumerate(prim):
  if c=='[':stack.append(i)
  elif c==']':j=stack.pop();jump[i]=j;jump[j]=i
 assert not stack
 return prim,jump
def run(m,sel):
 prim,jump=m;tape=defaultdict(int);i=cursor=steps=inputs=0;out=bytearray()
 while i<len(prim):
  steps+=1;assert steps<10000000
  c=prim[i]
  if c=='+':tape[cursor]=(tape[cursor]+1)%256
  elif c=='-':tape[cursor]=(tape[cursor]-1)%256
  elif c=='>':cursor+=1
  elif c=='<':cursor-=1
  elif c=='Z':tape[cursor]=0
  elif c==',':assert inputs==0;inputs+=1;tape[cursor]=sel
  elif c=='.':out.append(tape[cursor])
  elif c=='[' and not tape[cursor]:i=jump[i]
  elif c==']' and tape[cursor]:i=jump[i]
  elif c=='N':raise AssertionError('unexpected decimal')
  i+=1
 return (bytes(out),cursor,{k:v for k,v in tape.items() if v},inputs,steps)
m0=machine(old[:end_old]);m1=machine(new[:end_new]);rows=[]
for s in range(256):
 x=run(m0,s);y=run(m1,s);assert x[1:4]==y[1:4],(s,x[1:4],y[1:4])
 if s==1:assert x[0][:1536]==y[0][:1536] and y[0][1536:]==a.win_runtime.read_bytes()
 else:assert x[0]==y[0],s
 expected=(a.prior/('bootstrap/'+('win64/cao.exe','linux-x64/cao','linux-arm64/cao','linux-riscv64/cao')[s-1])).read_bytes()[:5632] if 1<=s<=4 else b''
 assert x[0]==expected and y[1]==-4 and y[3]==1
 if s!=1:assert y[0]==expected
 rows.append({'selector':s,'prefix_bytes':len(y[0]),'prefix_sha256':h(y[0]),'cursor':y[1],'nonzero_tape':y[2],'prior_steps':x[-1],'candidate_steps':y[-1]})
a.receipt.write_text(json.dumps({'schema':'cao-win64-input-buffer-prefix-v1','prior_source_sha256':h((a.prior/'source/compiler.cao').read_bytes()),'candidate_source_sha256':h(a.candidate.read_bytes()),'prior_prefix_glyphs':end_old,'candidate_prefix_glyphs':end_new,'suffix_exact':True,'all_256_tape_exact':True,'only_win64_runtime_changed':True,'rows':rows},indent=2)+'\n')
print('256 selectors exact state and output except intended Win64 runtime')
