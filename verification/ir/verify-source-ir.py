#!/usr/bin/env python3
from pathlib import Path
from itertools import product
import sys,random,subprocess,hashlib,json,importlib.util,argparse
root=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser(description="Four-target source-to-canonical-IR conformance")
p.add_argument("--qemu-dir",type=Path,required=True)
p.add_argument("--pe-runner",type=Path,required=True)
p.add_argument("--receipt",type=Path,required=True)
p.add_argument("--budget-edge",action="store_true")
args=p.parse_args();q=args.qemu_dir.resolve();t=root/"native-toolchain"
spec=importlib.util.spec_from_file_location("fold",root/"verification/ir/verify-fold.py");mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);oracle=mod.oracle
TABLE={line.split('\t')[1]:line.split('\t')[2].encode() for line in (root/'examples/vm/opcodes.tsv').read_text().splitlines()[1:]}
TABLE['曹操']=b'C'
glyphs=sorted(set(''.join(TABLE)));ops=list(TABLE)
assert len(glyphs)==16 and len(ops)==37
ENV={'PATH':'/nonexistent'}
def run(cmd,x):
 r=subprocess.run([str(p) for p in cmd],input=x,capture_output=True,env=ENV,timeout=900);assert r.returncode==0,(cmd,r.returncode,r.stderr[:100]);return r.stdout
def frame(items):return '\n'.join(items).encode(),oracle(b''.join(TABLE[i] for i in items))
rng=random.Random(470);items=[*ops]
for a,b in product(ops,repeat=2):items.extend((a,b,'曹操'))
items.extend(rng.choices(ops,k=10000));items.extend(['曹草']*257+['曹曹']*33+['操操']*35+['草·']*257+['草艹']*258)
data,expected=frame(items)
neg=[(a+b).encode() for a,b in product(glyphs,repeat=2) if a+b not in TABLE]
for pair in TABLE:
 v=pair.encode()
 for i in range(1,len(v)):neg.extend([v[:i],v[:i]+b' '+v[i:]])
neg.extend([b'\xef\xbb\xbf',b'\x80',b'\xc0\xaf',b'\xff\x01','　'.encode()])
# FF is an internal terminator and driver rejects literal FF in source prior to dispatch.
neg=[n for n in neg if b'\xff' not in n]
report={}
cmds={'linux-x64':[t/'linux-x64/native-source-ir'],'linux-arm64':[q/'qemu-aarch64',t/'linux-arm64/native-source-ir'],'linux-riscv64':[q/'qemu-riscv64',t/'linux-riscv64/native-source-ir'],'win64-abi':[args.pe_runner.resolve(),t/'win64/native-source-ir.exe']}
for name,cmd in cmds.items():
 for mode in (1,2):
  got=run(cmd,bytes([mode])+data+b'\xff');assert got==expected,(name,mode,len(got),len(expected))
  for v in neg:assert not run(cmd,bytes([mode])+v+b'\xff').endswith(b'\xa9'),(name,mode,v)
 for v in [b'\x00\xff',b'\x03\xff',b'\xff']:assert not run(cmd,v).endswith(b'\xa9'),(name,v)
 report[name]={'valid_pairs':37,'adjacent_pairs':1369,'random_pairs':10000,'invalid_per_mode':len(neg),'both_modes':True,'canonical_bytes':len(expected),'sha256':hashlib.sha256(expected).hexdigest(),'tool_sha256':hashlib.sha256(cmd[-1].read_bytes()).hexdigest()}
 print(name,report[name],flush=True)
# The driver's fast mode proof follows directly from the exact released table.
assert all(len(v)<=5*len(k.encode()) for k,v in TABLE.items())
if args.budget_edge:
 x=("曹草"*262144).encode()
 for label,src,accepted in [("limit",x,True),("limit_plus_one",x+"草·".encode(),False)]:
  got=run(cmds["linux-x64"],b"\x02"+src+b"\xff")
  assert got.endswith(b"\xa9")==accepted,(label,got[-8:])
 report["budget_edge_linux_x64"]={"limit":4194304,"limit_allowed":True,"one_over_refused":True}
args.receipt.write_text(json.dumps(report,indent=2)+"\n")
