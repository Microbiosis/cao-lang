#!/usr/bin/env python3
"""Independent finite UTF-8 prefix transition audit of the native plan tool."""
import argparse, hashlib, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--receipt',type=Path,required=True)
p.add_argument('--workers',type=int,default=4)
p.add_argument('--legacy-frame',action='store_true')
a=p.parse_args()
assert __debug__ and a.workers>0
root=Path(__file__).resolve().parents[2]
tool=root/'native-toolchain/linux-x64/native-source-plan'
tokens={row.split('\t')[1].encode() for row in (root/'examples/vm/opcodes.tsv').read_text().splitlines()[1:]}|{'曹操'.encode()}
assert len(tokens)==37
leaves=tokens|{bytes([v]) for v in b' \t\n\r\xff'}
prefixes={s[:i] for s in leaves for i in range(len(s))}
valid_edges=sum(s+bytes([b]) in leaves|prefixes for s in prefixes for b in range(256))
invalid=[(s,b) for s in sorted(prefixes) for b in range(256) if s+bytes([b]) not in leaves|prefixes]
assert len(prefixes)*256==valid_edges+len(invalid)
env={'PATH':'/nonexistent'}
def run(mode,src,count=0):
 q=subprocess.run([tool],input=bytes([mode,count&255,count>>8])+src+b'\xff',capture_output=True,env=env,timeout=10)
 assert q.returncode==0,(mode,src.hex(),q.returncode)
 return q.stdout
modes=(1,2) if a.legacy_frame else (3,)
def check(item):
 prefix,b=item
 for mode in modes:
  out=run(mode,prefix+bytes([b]))
  assert not out.endswith(b'\xa7'),(mode,prefix.hex(),b,out.hex())
 return len(modes)
# All complete token paths are observed in a valid frame. The two
# standalone loop delimiters are paired; ABI calls declare one binding.
for token in sorted(tokens):
 s=token
 if token=='？草'.encode():s+= '？？'.encode()
 if token=='？？'.encode():s='？草'.encode()+s
 count=int(token=='曹操'.encode())
 outs=[run(m,s,count) for m in modes]
 assert len(set(outs))==1 and outs[0][:1]==b'\xa4' and outs[0][-1:]==b'\xa7',(token.hex(),outs)
for token in leaves-tokens:
 for mode in modes:assert run(mode,token)==b'\xa4\xa7'
checked=0
with ThreadPoolExecutor(a.workers) as pool:
 for n in pool.map(check,invalid):
  checked+=n
  if checked%4096==0:print('invalid transition checks',checked,flush=True)
assert checked==len(invalid)*len(modes)
for m in range(256):
 if m not in modes:assert not run(m,b'').endswith(b'\xa7')
receipt={'schema':'cao-plan-local-dispatch-prefix-oracle-v1','runtime':'linux-x64 native','path_empty':True,'prefix_states':len(prefixes),'valid_edges':valid_edges,'invalid_transitions':len(invalid),'invalid_checks':checked,'frame_versions':list(modes),'old_or_invalid_version_refusals':256-len(modes),'accepted_leaf_paths':len(leaves),'valid_leaf_checks':len(modes)*len(leaves),'tool_sha256':hashlib.sha256(tool.read_bytes()).hexdigest()}
a.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt),flush=True)
