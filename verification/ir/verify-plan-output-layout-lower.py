#!/usr/bin/env python3
"""End-to-end lowerer boundary comparison against the previous release."""
from pathlib import Path
import argparse,subprocess,struct,tempfile,json,hashlib,resource
p=argparse.ArgumentParser(description=__doc__);p.add_argument('baseline',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
r=Path(__file__).resolve().parents[2];b=a.baseline.resolve();env={'PATH':'/nonexistent'}
def lower(repo,s,c,limit=None):
 def restrict():resource.setrlimit(resource.RLIMIT_FSIZE,(limit,limit))
 return subprocess.run([repo/'native-toolchain/experimental/linux-x64/cao-lower-x64',repo/'native-toolchain/linux-x64',s,c],capture_output=True,env=env,timeout=900,preexec_fn=restrict if limit else None)
cases=[('depth120','？草'*120+'草·'+'？？'*120,0,True),('depth121','？草'*121+'？？'*121,0,False),('composite120','？草'*120+'草曹'+'？？'*120,0,False),('composite119','？草'*119+'草曹'+'？？'*119,0,True),('calls512','曹操'*512,512,True),('calls513','曹操'*513,512,False),('wrong_calls','曹操',0,False),('bad_utf8',b'\x80',0,False),('literal_ff',b'\xff',0,False),('budget_exact','曹草'*262144,0,True),('budget_over','曹草'*262144+'草·',0,True),('large_source',b' '*(4194304+65535)+'草· ·艹'.encode(),0,True),('large_machine','·艹'*42000,0,True),('positive_negative','漕· 曺· 曹曹 操操 ·· ·艹 ？艹 曹操 '*512,512,True),('signed_moves','曺· 艹艹 漕· 艹草 曺· ·艹 '*1024,0,True)]
rows=[]
with tempfile.TemporaryDirectory() as td:
 t=Path(td);s=t/'source';c=t/'count'
 for name,src,n,ok in cases:
  s.write_bytes(src if isinstance(src,bytes) else src.encode());c.write_bytes(struct.pack('<H',n)+b'\xa3')
  old,new=[lower(x,s,c) for x in (b,r)]
  assert (old.returncode==0)==(new.returncode==0)==ok,(name,old.returncode,new.returncode)
  if ok:assert old.stdout==new.stdout
  else:assert new.stdout==b''
  rows.append({'case':name,'accepted':ok,'machine_sha256':hashlib.sha256(new.stdout).hexdigest() if ok else None,'bytes':len(new.stdout),'candidate_equals_prior':True if ok else None})
 s.write_bytes(('草曹'*300).encode());c.write_bytes(b'\0\0\xa3')
 for repo in (b,r):
  restricted=lower(repo,s,c,4096);assert restricted.returncode!=0 and not restricted.stdout
 rows.append({'case':'inherited_resource_limit','accepted':False,'candidate_equals_prior':True,'bytes':0})
a.receipt.write_text(json.dumps({'runtime':'Linux x64 actual lowerer, empty PATH','cases':rows},indent=2)+'\n')
