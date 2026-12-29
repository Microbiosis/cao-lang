#!/usr/bin/env python3
"""Verify radix-16 budget accounting and unchanged structured output."""
import argparse, hashlib, json, os, random, struct, subprocess, time
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--baseline',type=Path,required=True)
p.add_argument('--qemu-dir',type=Path,required=True)
p.add_argument('--pe-runner',type=Path,required=True)
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();root=Path(__file__).resolve().parents[2]
table={row.split('\t')[1]:row.split('\t')[2] for row in (root/'examples/vm/opcodes.tsv').read_text().splitlines()[1:]}
table['曹操']='C'
representatives={}
for tok,expanded in table.items():
 if tok not in ('？草','？？','曹操'):representatives.setdefault(len(expanded),tok)
assert len(representatives)==13
# Independent exhaustive arithmetic proof: reconstructed residue and
# weighted complete blocks exactly equal the old 256-counter model.
transitions=0
for w in representatives:
 for counter in range(256):
  lo,hi=16-counter%16,16-counter//16
  lo-=1;carry=0
  if lo==0:
   lo=16;hi-=1
   if hi==0:hi=16;carry=w*256
  residue=(16-lo+16*(16-hi))%256
  assert residue==(counter+1)%256
  assert carry+residue*w==(counter+1)*w
  transitions+=1
def run(cmd,data):
 t=time.monotonic()
 r=subprocess.run([str(c) for c in cmd],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env={'PATH':'/nonexistent'},timeout=900)
 assert r.returncode==0,(cmd,r.returncode,r.stderr[:100])
 return r.stdout,time.monotonic()-t
base=[a.baseline.resolve()/'native-toolchain/linux-x64/native-source-plan']
tools=root/'native-toolchain'
cmds={'x64':[tools/'linux-x64/native-source-plan'],'arm64':[a.qemu_dir.resolve()/'qemu-aarch64',tools/'linux-arm64/native-source-plan'],'riscv64':[a.qemu_dir.resolve()/'qemu-riscv64',tools/'linux-riscv64/native-source-plan'],'win64-abi':[a.pe_runner.resolve(),tools/'win64/native-source-plan.exe']}
def pack(ts,mode=2):return bytes([mode])+struct.pack('<H',ts.count('曹操'))+' '.join(ts).encode()+b'\xff'
cases=[]
for w,tok in representatives.items():
 for n in (0,1,15,16,17,31,32,239,240,241,254,255,256,257,511,512,513):
  cases.append((f'{w}-{n}',pack([tok]*n)))
rng=random.Random(29)
for n in (256,1024,4096):
 ts=rng.choices(list(representatives.values()),k=n)
 cases.append((f'mixed-{n}',pack(ts)))
# Other state is in flight while accounting: paired calls, nested loops,
# whitespace and alternating compound instructions.
cases.append(('bindings',pack(['？草','曹操','草曹','？？','曹操']*256)))
want=[]
for name,data in cases:
 out,_=run(base,data);assert out.endswith(b'\xa7'),name
 want.append(out)
report={'arith_transitions':transitions,'cases':len(cases),'weights':sorted(representatives),'targets':{}}
for label,cmd in cmds.items():
 for (name,data),expected in zip(cases,want):
  out,_=run(cmd,data);assert out==expected,(label,name,len(out),len(expected))
 report['targets'][label]={'cases':len(cases),'bytes':sum(map(len,want)),'sha256':hashlib.sha256(b''.join(want)).hexdigest()}
 print(label,report['targets'][label],flush=True)
 a.receipt.write_text(json.dumps(report,indent=2)+'\n')

# Mixed-weight exact cap: every bucket crosses the high-digit wrap,
# then a long 16-weight run fills precisely to the primitive budget.
# The two source snapshots differ by one primitive only.
budget=4194304
mixed=[tok for w,tok in representatives.items() for _ in range(257)]
used=sum(len(table[t]) for t in mixed)
fill,rem=divmod(budget-used,16)
mixed+=['曹草']*fill+['草·']*rem
assert sum(len(table[t]) for t in mixed)==budget
tested={}
for label,ts,ok in [('exact',mixed,True),('one_over',mixed+['草·'],False)]:
 data=pack(ts);expected,_=run(base,data);got,_=run(cmds['x64'],data)
 assert got.endswith(b'\xa7')==expected.endswith(b'\xa7')==ok
 if ok:assert got==expected
 tested[label]={'accepted':ok,'source_bytes':len(data)-4,'output_sha256':hashlib.sha256(got).hexdigest(),'output_bytes':len(got)}
report['mixed_budget_edge']=tested
a.receipt.write_text(json.dumps(report,indent=2)+'\n')
print('mixed edge',tested,flush=True)
