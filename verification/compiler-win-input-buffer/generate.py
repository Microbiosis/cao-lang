#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Regenerate the shared compiler prefix with updated Win64 runtime only.
Uses exact prior executable prefixes and the prior source. The output is
Cao, independent of any Python runtime during actual compilation.
"""
from pathlib import Path
import argparse,importlib.util,hashlib,itertools,re
from functools import lru_cache
p=argparse.ArgumentParser();p.add_argument('prior',type=Path);p.add_argument('source',type=Path);p.add_argument('output',type=Path);p.add_argument('--win-runtime',type=Path,required=True);a=p.parse_args()
repo=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('opt',repo/'verification/compiler-core/optimize.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);delta=m.delta_paths()
raw=a.source.read_bytes();assert hashlib.sha256(raw).hexdigest()=='ce4ea9fc70472383effecc00664b477add07074734e9224ef441445a6674c949'
prefix=[(a.prior/n).read_bytes()[:5632] for n in ('bootstrap/win64/cao.exe','bootstrap/linux-x64/cao','bootstrap/linux-arm64/cao','bootstrap/linux-riscv64/cao')]
assert all(len(b)==5632 for b in prefix)
win_runtime=a.win_runtime.read_bytes();assert len(win_runtime)==4096
prefix[0]=prefix[0][:1536]+win_runtime
assert prefix[1][:18]==prefix[2][:18]==prefix[3][:18] and prefix[1][19:256]==prefix[2][19:256]==prefix[3][19:256]
assert [x[18] for x in prefix[1:]]==[62,183,243]
assert all(x[2379:4352]==bytes(1973) and x[4624:]==bytes(1008) for x in prefix[1:])
# Pick run encoding by lowered straight-line slot cost and exact count.
# Literal run n costs n slots; single counted loop costs 8 slots;
# nested loop costs 14 slots. Ties prefer fewer executed loop iterations.
# The chosen counts satisfy product + residue == n.
@lru_cache(None)
def runplan(n):
 if n==0:return (0,())
 best=(n,(('literal',n,0),))
 def update(cost,items):
  nonlocal best
  if cost<best[0]:best=(cost,items)
 if n<=255:update(8,(('loop',n,0),))
 else:
  k=min(255,n);c,rest=runplan(n-k);update(8+c,(('loop',k,0),)+rest)
  # A product can cover the whole run or a large prefix, leaving an exact
  # count. Never increase initial representation or counter past 255.
  for q in range(2,min(255,n//2)+1):
   k=min(255,n//q)
   if k<2:continue
   r=n-q*k
   if r>=n:continue
   # remainder from literal/loop plan, not recursive large nested search
   if r>255:continue
   c,rest=runplan(r);update(14+c,(('nested',q,k),)+rest)
 return best
ops=[];at=0
def mov(dest):
 global at
 n=dest-at
 for d,k in [(16,'漕·' if n>=0 else '曺·'),(8,'曹曹' if n>=0 else '操操'),(1,'艹草' if n>=0 else '艹艹')]:
  q,r=divmod(abs(n),d);ops.extend([k]*q);n=r if n>=0 else -r
 at=dest
def emit(*xs):ops.extend(xs)
def setzero_cell(c,v):
 mov(c);emit(*delta[v])
def inc(c):mov(c);emit('草·')
def clear(c):mov(c);emit('··')
def begin(c):mov(c);emit('？草')
def end(c):mov(c);emit('？？')
def dec(c):mov(c);emit('草艹')
# A branch callback consumes an exactly 0/1 flag.
def branch(c,fn):begin(c);dec(c);fn();end(c)
VAL=10;CTR=8;OUTER=7
def data(b):
 # Every block begins and ends with VAL, CTR, OUTER zero.
 cur=0
 for v,g in itertools.groupby(b):
  n=len(list(g));mov(VAL);emit(*min((delta[(v-cur)%256],('··',)+delta[v],('曹？',)+delta[(v+1)%256],('操？',)+delta[(v-1)%256]),key=lambda x:m.cost(x,m.ARITH)));cur=v
  _,plan=runplan(n)
  for kind,q,k in plan:
   if kind=='literal':mov(VAL);emit(*(['·艹']*q))
   elif kind=='loop':
    setzero_cell(CTR,q);begin(CTR);dec(CTR);mov(VAL);emit('·艹');end(CTR)
   else:
    setzero_cell(OUTER,q);begin(OUTER);dec(OUTER)
    setzero_cell(CTR,k);begin(CTR);dec(CTR);mov(VAL);emit('·艹');end(CTR);end(OUTER)
 clear(VAL)
# Read exactly one selector at the same location; preserve it through one
# copy, then bounded nested classification. 0 and 5..255 emit no prefix.
mov(49);emit('·曹');begin(49);dec(49);inc(48);inc(47);end(49)
begin(47);dec(47);inc(49);end(47)
Q=48;F=[0,1,2,3];TAIL=[-8,-9,-10];LINUX=4;MACHINE=13
# Nested decrement path; all loops exit with Q=0. Exactly one F flag or none.
begin(Q);dec(Q);inc(F[0]);begin(Q);dec(Q);clear(F[0]);inc(F[1]);begin(Q);dec(Q);clear(F[1]);inc(F[2]);begin(Q);dec(Q);clear(F[2]);inc(F[3]);begin(Q);clear(Q);clear(F[3]);end(Q);end(Q);end(Q);end(Q);end(Q)
# Keep Linux first and tail flags independently. Transfer the first flag
# temporarily via one scratch cell, restore it, and set independent tail.
for i in range(1,4):
 f=F[i];tmp=6
 def configure(i=i,f=f):
  inc(tmp);inc(LINUX);inc(TAIL[i-1]);setzero_cell(MACHINE,prefix[i][18])
  if i==3:dec(49);inc(-1)
 branch(f,configure);branch(tmp,lambda f=f:inc(f))
# Win full header + runtime, then Linux common header and large zero spans.
def win():
 inc(12);data(prefix[0])
branch(F[0],win)
def linux():
 inc(12)
 data(prefix[1][:18]);mov(MACHINE);emit('·艹');clear(MACHINE);data(prefix[1][19:256])
 for i in range(1,4):branch(F[i],lambda i=i:data(prefix[i][256:2379]))
 data(bytes(1973))
 for i in range(1,4):branch(TAIL[i-1],lambda i=i:data(prefix[i][4352:4624]))
 data(bytes(1008))
branch(LINUX,linux)
mov(-4)
# Original post-prefix starts at 36005 and requires pointer -4, selectors
# and marker cells exact. Exhaustive independent primitive replay proves it.
source=raw.decode();matches=list(re.finditer(r'\S+',source));assert matches[36005].group()=='漕·'
new='\n'.join(' '.join(ops[i:i+14]) for i in range(0,len(ops),14))+'\n'+source[matches[36005].start():]
a.output.write_text(new)
print('prior prefix glyphs',36005,'candidate',len(ops),'remaining unchanged',len(matches)-36005,'source bytes',len(new.encode()))
