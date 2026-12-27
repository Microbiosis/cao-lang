#!/usr/bin/env python3
"""Experimental pure Cao source-to-canonical-IR fusion. No runtime foreign code.
Developer generator takes the released opcode table as input.
"""
import sys,re
from collections import deque
from pathlib import Path
table=Path(sys.argv[1])
out=[];p=0
weights=sorted(set(len(row.split("\t")[-1]) for row in table.read_text().splitlines()[1:])|{1})
buckets={n:48+3*i for i,n in enumerate(weights)}
run,x,flag,pending,byte,clear,delta,plus,minus,mflag,count,mode,length,c0,c1,c2=range(0,48,3)
steps={"草·":1,"草艹":-1,"曹·":10,"操·":-10,"曹草":16,"操草":-16}
deltas={0:[]};q=deque([0])
while q:
 v=q.popleft()
 for k,n in steps.items():
  w=(v+n)%256
  if w not in deltas:deltas[w]=deltas[v]+[k];q.append(w)
def emit(*a):out.extend(a)
def mv(j):
 global p
 d=j-p
 for n,k in [(16,"漕·" if d>0 else "曺·"),(8,"曹曹" if d>0 else "操操"),(1,"艹草" if d>0 else "艹艹")]:
  emit(*([k]*(abs(d)//n)));d=(1 if d>=0 else -1)*(abs(d)%n)
 p=j
def add(j,n):mv(j);emit(*deltas[n%256])
def zero(j):mv(j);emit("··")
def setv(j,n):zero(j);add(j,n)
def loop(j,cb):mv(j);emit("？草");cb();mv(j);emit("？？")
def once(j,cb):loop(j,lambda:(zero(j),cb()))
def write(n):setv(byte,n);emit("·艹")
def flushed(j):
 def body():
  write(ord("M") if j in (plus,minus) else ord("A"))
  if j==minus:mv(j);emit("糙·")
  mv(j);emit("嘈·")
 loop(j,body)
def scalar():
 once(clear,lambda:write(ord("Z")));flushed(delta)
def moves():flushed(plus);flushed(minus)
def flush():scalar();moves()
def eq(j,n,cb):
 mv(j);emit("草曹");add(j+1,-n);setv(mflag,1)
 once(j+1,lambda:zero(mflag));once(mflag,cb)
def move_run(j,opp,n):
 scalar();flushed(opp)
 def step():
  add(j,1);eq(j,16,lambda:flushed(j))
 if n==1:step()
 else:
  setv(count,n);loop(count,lambda:(step(),add(count,-1)))
def fold_known(data):
 if data==b"\xa8":
  mv(mode);emit("草曹");once(mode+1,finalize_budget)
  once(run,lambda:(flush(),write(0xA9)));return
 if data:
  n=len(data);mv(mode);emit("草曹");once(mode+1,lambda:account_bucket(n))
 for grp in re.findall(rb"[+\-Z]+|>+|<+|.",data):
  if grp[0] in b"+-Z":
   moves()
   if b"Z" in grp:zero(delta);setv(clear,1);grp=grp.rsplit(b"Z",1)[1]
   add(delta,grp.count(b"+")-grp.count(b"-"))
  elif grp[0]==ord(">"):move_run(plus,minus,len(grp))
  elif grp[0]==ord("<"):move_run(minus,plus,len(grp))
  else:flush();write(grp[0])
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
def traverse(node):
 if "leaf" in node:fold_known(node["leaf"]);return
 mv(x);emit("·曹");cases=sorted(node.items())
 def dispatch(i,prev=0):
  if i==len(cases):zero(run);return
  n,child=cases[i];add(x,prev-n);mv(x);emit("草曹")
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
def account_bucket(n):
 b=buckets[n];add(b,1);eq(b,0,lambda:upper_add(n))
def finalize_budget():
 for n,b in buckets.items():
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
eq(x,2,checked)
loop(run,iteration)
Path(sys.argv[2]).write_text("\n".join(" ".join(out[i:i+24]) for i in range(0,len(out),24))+"\n")
print(len(out),"Cao instructions")
