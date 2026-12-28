#!/usr/bin/env python3
"""Independent additive cost check over the legal UTF-8 prefix tree."""
import argparse, hashlib, json, runpy, sys, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();root=Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory() as td:
 old=sys.argv;sys.argv=[str(root/'verification/ir/build-source-ir.py'),str(root/'examples/vm/opcodes.tsv'),str(Path(td)/'generated.cao'),'--plan']
 try:g=runpy.run_path(sys.argv[0])
 finally:sys.argv=old
 assert (Path(td)/'generated.cao').read_bytes()==(root/'source/tools/native-source-plan.cao').read_bytes()
 tokens=[r.split('\t')[1].encode() for r in (root/'examples/vm/opcodes.tsv').read_text().splitlines()[1:]]+[b'\xff','曹操'.encode()]
 leaf={x:1 for x in tokens};leaf.update({b' ':37,b'\n':4,b'\t':1,b'\r':1})
 prefixes={x[:i] for x in leaf for i in range(len(x))}
 # Separate BFS for cheapest modular cell adjustment.
 distances={0:0};queue=[0]
 for prev in queue:
  for step in (1,-1,10,-10,16,-16):
   nxt=(prev+step)%256
   if nxt not in distances:distances[nxt]=distances[prev]+1;queue.append(nxt)
 def weight(prefix):return sum(w for v,w in leaf.items() if v.startswith(prefix))
 def score(order,freq):
  total=0;prev=0;remaining=set(freq)
  for n in order:
   total+=sum(freq[v]*(2*((v-n)%256)+4+distances[(prev-n)%256]) for v in remaining)
   remaining.remove(n);prev=n
  assert not remaining
  return total
 old_cost=new_cost=states=0;details=[]
 for prefix in sorted(prefixes):
  node=g['trie']
  for byte in prefix:node=node[byte]
  values=sorted({v[len(prefix)] for v in leaf if v.startswith(prefix)})
  assert set(values)==set(node)
  freq={v:weight(prefix+bytes([v])) for v in values}
  order=[v for v,_ in g['dispatch_order'](node)]
  assert sorted(order)==values
  # Forward subset DP, independent from the generator's backwards recursion.
  k=len(values);dp=[{} for _ in range(1<<k)];dp[0][0]=0
  for mask in range(1<<k):
   remain=[v for i,v in enumerate(values) if not mask&(1<<i)]
   for prev,cost in dp[mask].items():
    states+=1
    for i,n in enumerate(values):
     if mask&(1<<i):continue
     new=cost+sum(freq[v]*(2*((v-n)%256)+4+distances[(prev-n)%256]) for v in remain)
     target=dp[mask|(1<<i)];target[n]=min(new,target.get(n,new))
  before=score(values,freq);after=score(order,freq)
  assert after==min(dp[-1].values())<=before
  old_cost+=before;new_cost+=after
  details.append({'prefix_hex':prefix.hex(),'prior':values,'candidate':order,'prior_cost':before,'candidate_cost':after})
 result={'schema':'cao-plan-dispatch-cost-v1','prefixes':len(prefixes),'legal_leaves':len(leaf),'states':states,'prior_weighted_cost':old_cost,'candidate_weighted_cost':new_cost,'cost_is_not_wall_time':True,'generator_sha256':hashlib.sha256((root/'verification/ir/build-source-ir.py').read_bytes()).hexdigest(),'nodes':details}
 a.receipt.write_text(json.dumps(result,indent=2)+'\n');print({k:v for k,v in result.items() if k!='nodes'})
