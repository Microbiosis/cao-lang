#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent primitive replay of only the target header emission phase."""
import argparse,hashlib,json,re
from pathlib import Path
from collections import defaultdict
p=argparse.ArgumentParser();p.add_argument('old_source',type=Path);p.add_argument('old_runtime',type=Path);p.add_argument('new_runtime',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();assert __debug__
root=Path(__file__).resolve().parents[2];ops={r.split('\t')[1]:r.split('\t')[2] for r in (root/'examples/vm/opcodes.tsv').read_text().splitlines()[1:]}
old=a.old_source.read_text().split();new=(root/'source/compiler.cao').read_text().split()
start,end=2752,12524;ne=end+len(new)-len(old)
assert old[:start]==new[:start] and old[end:]==new[ne:]
def replay(tokens,selector,limit,end):
    prim=''.join(ops[t] for t in tokens);starts={};idx=0
    for k,t in enumerate(tokens):starts[idx]=k;idx+=len(ops[t])
    jumps={};stack=[]
    for i,c in enumerate(prim):
        if c=='[':stack.append(i)
        if c==']':j=stack.pop();jumps[i]=j;jumps[j]=i
    assert not stack
    tape=defaultdict(int);i=cell=steps=0;out=bytearray();bound={};inputs=0
    while len(out)<limit or (selector==1 and end not in bound):
        steps+=1;assert steps<10_000_000
        k=starts.get(i)
        if k in (start,end):
            bound[k]=(cell,len(out),{k:v for k,v in tape.items() if v})
            if k==end and len(out)==limit:break
        c=prim[i]
        if c=='+':tape[cell]=(tape[cell]+1)%256
        elif c=='-':tape[cell]=(tape[cell]-1)%256
        elif c=='>':cell+=1
        elif c=='<':cell-=1
        elif c=='Z':tape[cell]=0
        elif c==',':assert inputs==0;inputs+=1;tape[cell]=selector
        elif c=='.':out.append(tape[cell])
        elif c=='[' and not tape[cell]:i=jumps[i]
        elif c==']' and tape[cell]:i=jumps[i]
        elif c=='N':raise AssertionError('unexpected decimal')
        i+=1
    return bytes(out),bound
rows=[]
for sel in (1,2,3,4):
    x,xb=replay(old,sel,5632,end);y,yb=replay(new,sel,5632,ne)
    if sel==1:
        assert x[1536:]==a.old_runtime.read_bytes() and y[1536:]==a.new_runtime.read_bytes()
        assert x[:1536]==y[:1536]
        assert xb[start]==yb[start] and xb[end]==yb[ne]
        assert xb[start][0]==xb[end][0]==-5 and xb[start][1]==1536 and xb[end][1]==5632
    else:assert x==y
    rows.append({'selector':sel,'prior_sha256':hashlib.sha256(x).hexdigest(),'candidate_sha256':hashlib.sha256(y).hexdigest(),'only_win64_runtime_changed':sel==1,'entry_exit_state_exact':sel==1})
a.receipt.write_text(json.dumps({'schema':'cao-file-buffer-prefix-v1','old_tokens':len(old),'new_tokens':len(new),'old_region':[start,end],'new_region':[start,ne],'rows':rows},indent=2)+'\n')
