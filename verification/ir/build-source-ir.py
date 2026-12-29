#!/usr/bin/env python3
"""Experimental pure Cao source-to-canonical-IR fusion. No runtime foreign code.
Developer generator takes the released opcode table as input.
"""
import sys,re
from collections import deque
from functools import lru_cache
from pathlib import Path
table=Path(sys.argv[1])
plan="--plan" in sys.argv[3:]
assert sys.argv[3:] in ([],["--plan"])
out=[];p=0
weights=sorted(set(len(row.split("\t")[-1]) for row in table.read_text().splitlines()[1:])|{1})
stride=4 if plan else 3
# Source-plan tape allocation. Each logical four-cell block has an accumulator,
# two temporary cells for copy/compare, and a reserved adjacent constant cell.
# Place frequently adjacent generator operations closer in Cao's 16/8/1 move
# encoding. This changes layout only, not the protocol or runtime state count.
# The diagnostic (non-plan) layout remains unchanged.
# In the plan path flag, pending and mflag no longer occupy tape blocks.
# They survive only in the independent diagnostic generator.
layout=(0,4,None,None,20,10,14,18,16,None,22,9,7,6,2,3,
        11,5,1,17,13,8,15,29,31,19,23,27,21,12,26,24,30,28,25) if plan else tuple(range(16+len(weights)+6))
active=[v for v in layout if v is not None]
assert len(layout)==16+len(weights)+6 and sorted(active)==list(range(len(active)))
if plan:assert len(active)==len(layout)-3 and layout[0]==0
def slot(i):return None if layout[i] is None else stride*layout[i]
buckets={n:slot(16+i) for i,n in enumerate(weights)}
base=16+len(weights)
depth,remain_lo,remain_hi,slot_lo,slot_hi,guard=map(slot,range(base,base+6))
run,x,flag,pending,byte,clear,delta,plus,minus,mflag,count,mode,length,c0,c1,c2=map(slot,range(16))
if plan:
 # Copy touches +1,+2. Left constants are disjoint from every accumulator
 # and scratch; the minus sign extension must not overlap a left constant.
 used={j+k for j in map(slot,range(len(layout))) if j is not None for k in (0,1,2)}
 constants=(clear-1,delta-1,plus-1,minus-1,minus+3)
 assert min(constants)>=0 and len(set(constants))==len(constants)
 assert not used.intersection(constants)
 # A checked-mode bucket uses two countdown digits (radix 16).
 # Keep the second digit in a spare fourth cell. Three bucket blocks
 # have fixed output constants there, so use three otherwise free cells.
 free_high=iter(j+3 for j in (run,x,byte) if j+3 not in constants)
 high_digits={n:(b+3 if b+3 not in constants else next(free_high)) for n,b in buckets.items()}
 assert len(set(high_digits.values()))==len(weights)
 assert not set(high_digits.values()).intersection(used|set(constants))
steps={"草·":1,"草艹":-1,"曹·":10,"操·":-10,"曹草":16,"操草":-16}
deltas={0:[]};q=deque([0])
while q:
 v=q.popleft()
 for k,n in steps.items():
  w=(v+n)%256
  if w not in deltas:deltas[w]=deltas[v]+[k];q.append(w)
def emit(*a):out.extend(a)
# The formal plan generator uses a bounded shortest-path move encoder.
# Pure pointer moves touch no cell values. Both endpoints and all transient
# positions are inside the allocated tape, even at the first/last block.
# Keep the old monotone route whenever it is already optimal.
move_ops=((16,"漕·"),(8,"曹曹"),(1,"艹草"),(-16,"曺·"),(-8,"操操"),(-1,"艹艹"))
def monotone_move(start,end):
 d=end-start;result=[]
 for n,k in [(16,"漕·" if d>0 else "曺·"),(8,"曹曹" if d>0 else "操操"),(1,"艹草" if d>0 else "艹艹")]:
  result.extend([k]*(abs(d)//n));d=(1 if d>=0 else -1)*(abs(d)%n)
 return tuple(result)
def shortest_moves(size):
 paths=[]
 for start in range(size):
  row={start:()};queue=deque([start])
  while queue:
   pos=queue.popleft()
   for step,op in move_ops:
    nxt=pos+step
    if 0<=nxt<size and nxt not in row:
     row[nxt]=row[pos]+(op,);queue.append(nxt)
  assert len(row)==size
  paths.append(tuple(monotone_move(start,end) if len(monotone_move(start,end))==len(row[end]) else row[end] for end in range(size)))
 return tuple(paths)
move_paths=shortest_moves(stride*len(active)) if plan else None
def mv(j):
 global p
 if plan:assert 0<=p<len(move_paths) and 0<=j<len(move_paths)
 emit(*(move_paths[p][j] if plan else monotone_move(p,j)))
 p=j
def add(j,n):mv(j);emit(*deltas[n%256])
def zero(j):mv(j);emit("··")
def setv(j,n):zero(j);add(j,n)
def loop(j,cb):mv(j);emit("？草");cb();mv(j);emit("？？")
def once(j,cb):loop(j,lambda:(zero(j),cb()))
def write(n):setv(byte,n);emit("·艹")
def repeated(n,count):setv(byte,n);emit(*["·艹"]*count)
def record(op,arg=0):
 write(op)
 if arg:write(arg);repeated(0,3)
 else:repeated(0,4)
def copyout(j):mv(j);emit("草曹");mv(j+1);emit("嘈·")
def literal(op,internal=False):
 if not plan:write(op);return
 if op==ord("["):
  if not internal:eq(depth,120,lambda:zero(run));add(depth,1)
  record(9)
 elif op==ord("]"):
  if not internal:eq(depth,0,lambda:zero(run));add(depth,-1)
  record(10)
 elif op==ord("C"):
  # Test the 16-bit remainder before consuming a binding. A borrow
  # from a zero high byte rejects an excess call, with no success frame.
  def borrow():
   eq(remain_hi,0,lambda:zero(run));add(remain_hi,-1)
  eq(remain_lo,0,borrow);add(remain_lo,-1)
  write(7);copyout(slot_lo);copyout(slot_hi);repeated(0,2)
  add(slot_lo,1);eq(slot_lo,0,lambda:add(slot_hi,1))
 elif op==ord("Z"):record(4)
 elif op==ord(","):record(5)
 elif op==ord("."):record(6)
 elif op==ord("N"):record(6,1)
 else:raise ValueError(op)
def finish_plan():
 # The exact number of calls and all nesting must be resolved.
 for j in (depth,remain_lo,remain_hi):
  mv(j);emit("草曹");once(j+1,lambda:zero(run))
 once(run,lambda:write(0xA7))
# Compile-time may-be-nonzero set, scoped to a single decoder leaf.
# A generated unconditional flush proves a cell zero; a conditional
# threshold flush does not. The set is never materialized on the tape.
dirty=set()
def flushed(j):
 if plan and j not in dirty:return
 if plan:dirty.discard(j)
 def body():
  if plan:
   mv(j-1);emit("·艹")
  else:write(ord("M") if j in (plus,minus) else ord("A"))
  if j==minus:mv(j);emit("糙·")
  mv(j);emit("嘈·")
  if plan:
   # The adjacent constant/scratch cells stay invariant. Emit zero
   # extension from the cleared accumulator, sign extension from FF.
   if j==minus:mv(j+3)
   emit("·艹","·艹","·艹")
 loop(j,body)
def scalar():
 def clear_record():
  if plan:mv(clear-1);emit("·艹");mv(clear);emit(*["·艹"]*4)
  else:literal(ord("Z"))
 if not plan or clear in dirty:
  once(clear,clear_record)
  if plan:dirty.discard(clear)
 flushed(delta)
def moves():flushed(plus);flushed(minus)
def flush():scalar();moves()
def eq(j,n,cb):
 # A plan compare needs no shared flag: 草曹 copies the accumulator
 # into +1 and clears +2, so +2 is private to this comparison.
 # once() consumes the flag before entering cb; nested comparisons
 # finish with their own local flags cleared. Accumulator blocks are
 # disjoint; no ABI-visible state or skeleton field changes.
 f=j+2 if plan else mflag
 if plan:assert j in set(map(slot,range(len(layout))))
 mv(j);emit("草曹");add(j+1,-n)
 if plan:add(f,1) # 草曹 already proved the local flag is zero.
 else:setv(f,1)
 once(j+1,lambda:zero(f));once(f,cb)
def move_run(j,opp,n):
 scalar();flushed(opp)
 if plan and n==16:
  # The pending count is in 0..15. Adding exactly sixteen
  # emits one canonical displacement and leaves its residue unchanged.
  if j==plus:record(1,16)
  else:write(1);write(240);repeated(255,3)
  return
 def step():
  add(j,1);eq(j,16,lambda:flushed(j))
 if plan and j not in dirty:
  # Prior generated code in the same leaf has proved this accumulator zero.
  add(j,n);dirty.add(j);return
 if plan:dirty.add(j)
 if n==1:step()
 else:
  setv(count,n);loop(count,lambda:(step(),add(count,-1)))
 if plan:dirty.add(j) # Runtime conditional flushing does not prove zero.
def fold_known(data):
 # Every trie leaf starts with arbitrary incoming accumulator state.
 # Track only facts established within the emitted body of this leaf.
 if plan:dirty.clear();dirty.update((clear,delta,plus,minus))
 if data==b"\xa8":
  mv(mode);emit("草曹");once(mode+1,finalize_budget)
  if plan:
   # Even if source budget rejected, no complete frame is emitted.
   mv(run);emit("草曹");once(run+1,lambda:(flush(),finish_plan()))
  else:once(run,lambda:(flush(),write(0xA9)))
  return
 if data:
  n=len(data);mv(mode);emit("草曹");once(mode+1,lambda:account_bucket(n))
 internal=False
 if plan and len(data)>1 and b"[" in data:
  d=peak=0
  for c in data:
   d+=(c==ord("["))-(c==ord("]"));assert d>=0
   peak=max(d,peak)
  assert d==0 and peak>0
  for d in range(121-peak,121):eq(depth,d,lambda:zero(run))
  internal=True
 for grp in re.findall(rb"[+\-Z]+|>+|<+|.",data):
  if grp[0] in b"+-Z":
   moves()
   if b"Z" in grp:
    zero(delta);setv(clear,1);grp=grp.rsplit(b"Z",1)[1]
    if plan:dirty.discard(delta);dirty.add(clear)
   v=grp.count(b"+")-grp.count(b"-")
   add(delta,v)
   if plan and v%256:dirty.add(delta)
  elif grp[0]==ord(">"):move_run(plus,minus,len(grp))
  elif grp[0]==ord("<"):move_run(minus,plus,len(grp))
  else:flush();literal(grp[0],internal)
trie={}
def insert(key,data):
 node=trie
 for n in key:node=node.setdefault(n,{})
 assert not node
 node["leaf"]=data
for row in table.read_text().splitlines()[1:]:
 _,pair,lowering=row.split("\t");insert(pair.encode(),lowering.encode())
insert("曹操".encode(),b"C")
for ws in b" \t\n\r":insert(bytes([ws]),b"")
insert(b"\xff",b"\xa8")
# Compare residuals modulo 256. The copy primitive has work proportional
# to the residual, so sorting byte values numerically can be very expensive
# (e.g. a common UTF-8 lead byte compared against ASCII tab first).
# Use a deterministic minimum-cost sibling ordering based only on legal
# leaf counts and an explicit ordinary-whitespace prior. No runtime profiling
# or data-dependent acceptance rule is introduced.
def leaf_weight(node):
 if "leaf" in node:return 1
 return sum(leaf_weight(child) for child in node.values())
def dispatch_order(node):
 pairs=sorted(node.items());values=tuple(v for v,_ in pairs)
 weights=tuple(({32:37,10:4,9:1,13:1}.get(v,1) if node is trie and "leaf" in child else leaf_weight(child)) for v,child in pairs)
 size=len(values)
 @lru_cache(None)
 def best(mask,prev):
  if not mask:return 0,()
  options=[]
  for i,n in enumerate(values):
   if not mask>>i&1:continue
   # One copy and its restoration traverse the unsigned residue twice.
   # Include a small base comparison cost and the adjustment instructions.
   cost=sum(weights[j]*(2*((v-n)%256)+4+len(deltas[(prev-n)%256])) for j,v in enumerate(values) if mask>>j&1)
   tail,order=best(mask^(1<<i),n)
   options.append((cost+tail,(i,)+order))
  return min(options)
 _,order=best((1<<size)-1,0)
 return [pairs[i] for i in order]
def traverse(node):
 if "leaf" in node:fold_known(node["leaf"]);return
 mv(x);emit("·曹");cases=dispatch_order(node) if plan else sorted(node.items())
 def dispatch(i,prev=0):
  if i==len(cases):zero(run);return
  n,child=cases[i];add(x,prev-n);mv(x);emit("草曹")
  if plan:
   # 草曹 clears x+2 while copying the byte into x+1.
   # Use that local flag instead of the remote flag block. The miss
   # branch consumes it before recursively trying the next sibling;
   # the match branch consumes it before reading the next UTF-8 byte.
   # Every recursive branch returns with both scratch cells zero.
   local=x+2
   add(local,1)
   def miss():zero(local);dispatch(i+1,n)
   once(x+1,miss);once(local,lambda:traverse(child))
  else:
   setv(flag,1);once(x+1,lambda:zero(flag));setv(pending,1)
   def yes():zero(pending);traverse(child)
   once(flag,yes);once(pending,lambda:dispatch(i+1,n))
 dispatch(0)
# Driver-proven small inputs skip accounting; checked inputs maintain
# one modulo-256 bucket per primitive expansion weight. Bucket wrap
# adds weight to the upper (256-byte) accumulator. Exact residues are
# folded into the total once at the end, not once per primitive.
assert sum(weights)*255<65536
def check_cap():
 def at_limit():
  mv(c0);emit("草曹");once(c0+1,lambda:zero(run))
  mv(c1);emit("草曹");once(c1+1,lambda:zero(run))
 eq(c2,64,at_limit)
def upper_add(n):
 setv(length,n)
 def step():
  add(c1,1);eq(c1,0,lambda:add(c2,1));add(length,-1)
 loop(length,step);check_cap()
def reverse_eq_zero(h,cb):
 # h is a fourth cell; the two preceding cells are that block's
 # private temporaries. Reverse copy retains h without touching the
 # neighbouring block or the accumulator at h-3.
 zero(h-1);zero(h-2)
 loop(h,lambda:(add(h,-1),add(h-1,1),add(h-2,1)))
 loop(h-2,lambda:(add(h-2,-1),add(h,1)))
 add(h-2,1)
 once(h-1,lambda:zero(h-2));once(h-2,cb)
def account_bucket(n):
 b=buckets[n]
 if not plan:
  add(b,1);eq(b,0,lambda:upper_add(n));return
 h=high_digits[n]
 add(b,-1)
 def carry():
  setv(b,16);add(h,-1)
  def wrap():setv(h,16);upper_add(n)
  reverse_eq_zero(h,wrap)
 eq(b,0,carry)
def finalize_budget():
 for n,b in buckets.items():
  if plan:
   # Convert countdown digits to the old unsigned residue:
   # (16 - low) + 16*(16 - high), modulo 256.
   mv(b);emit("糙·");add(b,16)
   h=high_digits[n]
   loop(h,lambda:(add(h,-1),add(b,-16)))
  def one(n=n,b=b):
   setv(length,n)
   def step():
    add(c0,1)
    def carry():
     add(c1,1);eq(c1,0,lambda:add(c2,1))
    eq(c0,0,carry);add(length,-1)
   loop(length,step);add(b,-1)
  loop(b,one)
 check_cap()
def iteration():traverse(trie)
mv(x);emit("·曹");eq(x,1,lambda:setv(run,1))
def checked():
 setv(run,1);setv(mode,1)
 if plan:
  for n,b in buckets.items():setv(b,16);setv(high_digits[n],16)
eq(x,2,checked)
if plan:
 # Read and validate declared call count (0..512). Mode is already checked.
 def header():
  mv(remain_lo);emit("·曹");mv(remain_hi);emit("·曹")
  setv(guard,1)
  eq(remain_hi,0,lambda:zero(guard));eq(remain_hi,1,lambda:zero(guard))
  def high_two():
   mv(remain_lo);emit("草曹");once(remain_lo+1,lambda:zero(run));zero(guard)
  eq(remain_hi,2,high_two)
  once(guard,lambda:zero(run))
  # Constant neighbours of accumulators are never modified by
  # comparisons (which use +1); the minus extension uses +3.
  for j,n in ((clear-1,4),(delta-1,2),(plus-1,1),(minus-1,1),(minus+3,255)):setv(j,n)
  write(0xA4)
 mv(run);emit("草曹");once(run+1,header)
loop(run,iteration)
Path(sys.argv[2]).write_text("\n".join(" ".join(out[i:i+24]) for i in range(0,len(out),24))+"\n")
print(len(out),"Cao instructions")
