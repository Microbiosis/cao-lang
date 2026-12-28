#!/usr/bin/env python3
"""Execute the actual source generator's local comparison helper in isolation."""
import argparse, hashlib, json, runpy, subprocess, sys, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();assert __debug__
root=Path(__file__).resolve().parents[2]
env={'PATH':'/nonexistent'}
with tempfile.TemporaryDirectory() as td:
 d=Path(td); saved=sys.argv
 try:
  sys.argv=[str(root/'verification/ir/build-source-ir.py'),str(root/'examples/vm/opcodes.tsv'),str(d/'normal.cao'),'--plan']
  state=runpy.run_path(sys.argv[0])
 finally:sys.argv=saved
 # Reuse the generated helper, with a separate program and no source parser.
 g=state['eq'].__globals__;g['out'].clear();g['p']=0
 mv,emit,eq,setv,add,zero=(g[k] for k in ('mv','emit','eq','setv','add','zero'))
 j,byte=g['depth'],g['byte']; assert j!=byte
 mv(j);emit('·曹')
 for n in range(256):
  # Dirty scratch is overwritten by the helper. Nested use of the same
  # block must not reactivate the outer callback or alter the accumulator.
  setv(j+1,255);setv(j+2,127);zero(byte)
  def matched(n=n):
   setv(byte,1);eq(j,n,lambda:add(byte,1))
  eq(j,n,matched)
  mv(byte);emit('·艹')
  mv(j+1);emit('·艹');mv(j+2);emit('·艹')
 mv(j);emit('·艹')
 out=g['out'];src=d/'compare.cao';src.write_text('\n'.join(' '.join(out[i:i+24]) for i in range(0,len(out),24))+'\n')
 exe=d/'compare';subprocess.run([root/'bootstrap/linux-x64/cao',src,exe],check=True,env=env,timeout=180)
 for x in range(256):
  got=subprocess.run([exe],input=bytes([x]),capture_output=True,env=env,check=True,timeout=15).stdout
  expected=b''.join(bytes([2 if x==n else 0,0,0]) for n in range(256))+bytes([x])
  assert got==expected,(x,len(got))
 receipt={'schema':'cao-plan-local-comparison-oracle-v1','execution':'native linux-x64','path_empty':True,'value_constant_pairs':256*256,'nested_same_slot_matches':256,'scratch_zero_checks':2*256*256,'accumulator_preservation_checks':256,'generator_source_sha256':hashlib.sha256((root/'verification/ir/build-source-ir.py').read_bytes()).hexdigest(),'test_program_source_sha256':hashlib.sha256(src.read_bytes()).hexdigest()}
 a.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
 print(json.dumps(receipt))
