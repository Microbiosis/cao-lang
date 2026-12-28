#!/usr/bin/env python3
"""Compare fused source→skeleton with independent IR/structure oracle and old stages."""
from pathlib import Path
from itertools import product
import random,subprocess,hashlib,json,importlib.util,argparse,struct
root=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--qemu-dir',type=Path,required=True);p.add_argument('--pe-runner',type=Path,required=True)
p.add_argument('--baseline',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True)
p.add_argument('--budget-edge',action='store_true')
p.add_argument('--leaf-liveness',action='store_true',help='exhaust incoming accumulator classes around compound leaves')
a=p.parse_args();q=a.qemu_dir.resolve();old=a.baseline.resolve()/'native-toolchain/linux-x64';t=root/'native-toolchain'
spec=importlib.util.spec_from_file_location('fold',root/'verification/ir/verify-fold.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);oracle=mod.oracle
TABLE={row.split('\t')[1]:row.split('\t')[2].encode() for row in (root/'examples/vm/opcodes.tsv').read_text().splitlines()[1:]}
TABLE['曹操']=b'C';ops=list(TABLE);glyphs=sorted(set(''.join(ops)));assert len(ops)==37
ENV={'PATH':'/nonexistent'}
def run(cmd,x):
 r=subprocess.run([str(v) for v in cmd],input=x,capture_output=True,env=ENV,timeout=900)
 assert r.returncode==0,(cmd,r.returncode,r.stderr[:100]);return r.stdout
def balance(seq):
 data=b''.join(TABLE[i] for i in seq);d=minimum=0
 for x in data:
  d+=(x==91)-(x==93);minimum=min(d,minimum)
 return ['？草']*(-minimum)+list(seq)+['？？']*(d-minimum)
def skeleton(ir,bind):
 out=bytearray(b'\xa4');d=c=i=0
 while i<len(ir)-1:
  op=ir[i];i+=1;value=0
  if op in b'AM':
   value=ir[i];i+=1
   assert value
   if op==77:
    value=value-256 if value>=128 else value
    assert -16<=value<=16
   kind=2 if op==65 else 1
  else:
   kind={90:4,44:5,46:6,78:6,67:7,91:9,93:10}[op]
   if op==78:value=1
   if op==67:value=c;c+=1
   d+=(op==91)-(op==93);assert 0<=d<=120
  out.extend(struct.pack('<Bi',kind,value))
 assert d==0 and c==bind and c<=512 and ir[-1]==0xa9
 return bytes(out)+b'\xa7'
def source(items):return ' \n'.join(items).encode()
def pack(mode,count,src):return bytes([mode])+struct.pack('<H',count)+src+b'\xff'
cases=[balance([i]) for i in ops]+[balance([i,j]) for i,j in product(ops,repeat=2)]
rng=random.Random(481);choices=[x for x in ops if x not in ('？草','？？')]
cases += [balance(rng.choices(choices,k=32)) for _ in range(312)]
cases += [['？草']*n+['草曹']+['？？']*n for n in (0,1,118,119)]
cases += [['？草']*120+['草·']+['？？']*120]
cases += [['曹操']*n for n in (0,1,255,256,511,512)]
# Exhaust all low remainders, directions, opposite-direction switches,
# and terminal flushing around the full 16-unit movement.
for unit,full,opposite in [('艹草','漕·','艹艹'),('艹艹','曺·','艹草')]:
 for n in range(16):
  for tail in ([],[unit],[opposite],['··'],[full]):
   cases.append([unit]*n+[full]+tail)
cases += [['曹草']*257+['曹曹']*33+['操操']*35+['草·']*257+['草艹']*258]
# Enter each multi-primitive leaf with arbitrary pending scalar/move classes.
# Following operation forces the final pending state to be observed.
leaf_cases=0
if a.leaf_liveness:
 compounds=[k for k,v in TABLE.items() if len(v)>1]
 prefixes=[[],['··'],['草·'],['··','草艹'],['曹草']*15+['曹·']+['草·']*5]
 for operation in ('艹草','艹艹'):
  prefixes.extend([[operation]*i for i in range(1,16)])
 for k,prefix,suffix in product(compounds,prefixes,(['？艹'],['艹草'],['艹艹'],['草·'],['··'])):
  cases.append(balance(prefix+[k]+suffix));leaf_cases+=1
# Bound each aggregate to <=512 declared calls. N separates each case.
batch=[];batches=[];count=0
for items in cases:
 c=items.count('曹操')
 if batch and (count+c>512 or len(batch)+len(items)>2400):
  batches.append(batch);batch=[];count=0
 batch+=items+['？艹'];count+=c
if batch:batches.append(batch)
valid=[]
for batch in batches:
 src=source(batch);bind=batch.count('曹操');ir=oracle(b''.join(TABLE[i] for i in batch))
 expected=skeleton(ir,bind)
 prev=run([old/'native-source-ir'],b'\x01'+src+b'\xff')
 assert prev==ir
 assert run([old/'native-structure'],struct.pack('<H',bind)+b'\xa3'+ir)==expected
 for mode in (1,2):assert run([old/'native-source-plan'],pack(mode,bind,src))==expected
 valid.append((src,bind,expected))
invalid=[((x+y).encode(),0) for x,y in product(glyphs,repeat=2) if x+y not in TABLE]
for pair in TABLE:
 v=pair.encode()
 for i in range(1,len(v)):invalid.extend([(v[:i],0),(v[:i]+b' '+v[i:],0)])
invalid.extend([(b'\xef\xbb\xbf',0),(b'\x80',0),(b'\xc0\xaf',0),('　'.encode(),0)])
invalid += [(source(['？草']*121+['？？']*121),0),(source(['？草']*120+['草曹']+['？？']*120),0),(source(['？？']),0),(source(['？草']),0),(source(['曹操']*513),512),(source(['曹操']*512),511),(source(['曹操']*255),256),(b'',513),(b'',65535),(b'',1)]
cmds={'linux-x64':[t/'linux-x64/native-source-plan'],'linux-arm64':[q/'qemu-aarch64',t/'linux-arm64/native-source-plan'],'linux-riscv64':[q/'qemu-riscv64',t/'linux-riscv64/native-source-plan'],'win64-abi':[a.pe_runner.resolve(),t/'win64/native-source-plan.exe']}
report={'baseline':subprocess.check_output(['git','rev-parse','HEAD'],cwd=a.baseline,text=True).strip(),'case_count':len(cases),'valid_batches':len(valid),'input_cases':{'single_pairs':37,'adjacent_pairs':1369,'random_atomic_pairs':9984,'max_nesting':120,'max_calls':512,'full_move_residue_cases':160,'leaf_liveness_cases':leaf_cases},'targets':{}}
for name,cmd in cmds.items():
 for mode in (1,2):
  for src,c,expected in valid:
   got=run(cmd,pack(mode,c,src));assert got==expected,(name,mode,c,len(got),len(expected))
  for src,c in invalid:
   assert not run(cmd,pack(mode,c,src)).endswith(b'\xa7'),(name,mode,c,src[:80])
 for data in (b'\xff',b'\x00\0\0\xff',b'\x03\0\0\xff'):
  assert not run(cmd,data).endswith(b'\xa7'),(name,data)
 report['targets'][name]={'both_modes':True,'valid_skeleton_records':sum((len(z)-2)//5 for _,_,z in valid),'plan_bytes':sum(len(z) for _,_,z in valid),'sha256':hashlib.sha256(b''.join(z for _,_,z in valid)).hexdigest(),'invalid_per_mode':len(invalid),'binary_sha256':hashlib.sha256(cmd[-1].read_bytes()).hexdigest()}
 print(name,report['targets'][name],flush=True)
if a.budget_edge:
 x=('曹草'*262144).encode()
 for src,ok in ((x,True),(x+'草·'.encode(),False)):
  y=run(cmds['linux-x64'],pack(2,0,src));assert y.endswith(b'\xa7')==ok
  if ok:assert y==b'\xa4\xa7'
 report['budget_edge_linux_x64']={'limit':4194304,'accepted':True,'one_over_refused':True}
a.receipt.write_text(json.dumps(report,indent=2)+'\n')
