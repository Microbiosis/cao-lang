#!/usr/bin/env python3
"""Exercise emitted trie dispatch in isolation: every node, every byte, zero-state canaries."""
import argparse, hashlib, json, runpy, subprocess, sys, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();assert __debug__;root=Path(__file__).resolve().parents[2]
gen=root/'verification/ir/build-source-ir.py';table=root/'examples/vm/opcodes.tsv'
env={'PATH':'/nonexistent'}
with tempfile.TemporaryDirectory(prefix='cao-destructive-dispatch-') as td:
 d=Path(td);argv=sys.argv
 try:
  sys.argv=[str(gen),str(table),str(d/'canonical.cao'),'--plan'];state=runpy.run_path(str(gen))
 finally:sys.argv=argv
 assert (d/'canonical.cao').read_bytes()==(root/'source/tools/native-source-plan.cao').read_bytes()
 g=state['traverse'].__globals__;nodes=[]
 def collect(node,path):
  if 'leaf' in node:
   return
  nodes.append((node,path))
  for b,child in node.items():collect(child,path+bytes([b]))
 collect(g['trie'],b'')
 # The trie may have equivalent primitive lowerings. Label emitted leaves
 # by their lowering (not source spelling) and verify against the trie map.
 labels={}
 def label_leaves(n):
  if 'leaf' in n:labels.setdefault(n['leaf'],len(labels)+1)
  else:
   for c in n.values():label_leaves(c)
 label_leaves(g['trie'])
 def complete(node):
  suffix=bytearray()
  while 'leaf' not in node:
   b=min(node);suffix.append(b);node=node[b]
  return bytes(suffix),labels[node['leaf']]
 g['fold_known']=lambda data:g['write'](labels[data])
 checks=0;valid=0
 for ni,(node,prefix) in enumerate(nodes):
  # For each possible incoming byte, feed a legal completion if its edge
  # exists, otherwise only that byte. After each invocation all three
  # decoder cells must be zero; repeat to test cross-iteration reuse.
  payload=bytearray();expected=bytearray()
  for b in range(256):
   payload.append(b)
   if b in node:
    suffix,label=complete(node[b]);payload.extend(suffix);expected.append(label);expected.extend((0,0,0,1));valid+=1
   else:expected.extend((0,0,0,0))
   checks+=1
  g['out'].clear();g['p']=0
  def one():
   g['setv'](g['run'],1);g['traverse'](node)
   for j in (g['x'],g['x']+1,g['x']+2,g['run']):g['mv'](j);g['emit']('·艹')
  one();g['setv'](g['count'],255)
  g['loop'](g['count'],lambda:(one(),g['add'](g['count'],-1)))
  # The loop body also ends at the same count cell. No decoder state is
  # reset between cases except the formal run flag and normal byte read.
  src=d/f'node-{ni}.cao';exe=d/f'node-{ni}'
  src.write_text('\n'.join(' '.join(g['out'][i:i+24]) for i in range(0,len(g['out']),24))+'\n')
  subprocess.run([root/'bootstrap/linux-x64/cao',src,exe],env=env,check=True,timeout=30)
  out=subprocess.run([exe],input=payload,env=env,capture_output=True,check=True,timeout=30).stdout
  assert out==expected,(ni,prefix.hex(),len(out),len(expected),next((i for i,(x,y) in enumerate(zip(out,expected)) if x!=y),None))
 receipt={'schema':'cao-destructive-dispatch-invariant-v1','nodes':len(nodes),'byte_transitions':checks,'valid_edges':valid,'invalid_edges':checks-valid,'zero_canary_checks':checks*3,'labels':len(labels),'source_sha256':hashlib.sha256((d/'canonical.cao').read_bytes()).hexdigest(),'runtime':'native Linux x64','path_empty':True}
 a.receipt.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt),flush=True)
