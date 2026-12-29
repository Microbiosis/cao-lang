#!/usr/bin/env python3
"""Exercise new source framing, actual output bounds, and snapshot ingress."""
import argparse,hashlib,json,os,resource,struct,subprocess,tempfile,time
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();root=Path(__file__).resolve().parents[2];base=a.baseline.resolve()
env={'PATH':'/nonexistent'};tool=root/'native-toolchain/linux-x64';cli=root/'native-toolchain/experimental/linux-x64'
def sha(b):return hashlib.sha256(b).hexdigest()
def run(cmd,data=None,limit=None):
 def restrict():resource.setrlimit(resource.RLIMIT_FSIZE,(limit,limit))
 t=time.monotonic()
 r=subprocess.run([str(x) for x in cmd],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,timeout=1200,preexec_fn=restrict if limit else None)
 return r,time.monotonic()-t
report={'schema':'cao-streaming-lower-v3','parent':subprocess.check_output(['git','rev-parse','HEAD'],cwd=base,text=True).strip(),'cases':{}}
with tempfile.TemporaryDirectory() as td:
 d=Path(td);src=d/'source.cao';count=d/'count';count.write_bytes(b'\0\0\xa3')
 def lower(name,raw,bind=0,ok=True,old_ok=None,limit=None,err=None):
  src.write_bytes(raw);count.write_bytes(struct.pack('<H',bind)+b'\xa3')
  q,t=run([cli/'cao-lower-x64',tool,src,count],limit=limit)
  assert (q.returncode==0)==ok,(name,q.returncode,q.stderr[:200])
  if ok:assert q.stdout.endswith(b'\xa8')
  else:assert not q.stdout,(name,len(q.stdout))
  if err:assert err in q.stderr,(name,q.stderr)
  row={'source_bytes':len(raw),'binding_count':bind,'accepted':ok,'frame_bytes':len(q.stdout),'output_sha256':sha(q.stdout),'seconds':t,'diagnostic':q.stderr.decode(errors='replace').strip()}
  if old_ok is not None:
   old,_=run([base/'native-toolchain/experimental/linux-x64/cao-lower-x64',base/'native-toolchain/linux-x64',src,count])
   assert (old.returncode==0)==old_ok,(name,old.returncode,old.stderr)
   if old_ok:assert old.stdout==q.stdout
   row['old_accepted']=old_ok
  report['cases'][name]=row
  print(name,row,flush=True);a.receipt.write_text(json.dumps(report,indent=2)+'\n')
  return q.stdout
 # Every group of sixteen increments by 16 cancels modulo 256.
 exact='曹草'*262144;over='曹草'*262160
 zero_frame=lower('historical_exact',exact.encode(),old_ok=True)
 assert lower('historical_over',over.encode(),old_ok=False)==zero_frame
 # Eight times the historical limit; not merely a larger hard-coded limit.
 assert lower('eight_times_old_expansion',('曹草'*2097152).encode(),old_ok=False)==zero_frame
 # Mixed weights with actual loop structure and two bound calls.
 literals='草曹 草操 艹曹 艹操 屮· 槽· 䒑· 糙· 襙· 艚· 螬·'
 small=('？草 '+literals+' 曹操 ？？ 曹操').encode()
 assert lower('mixed_bound_over',(over+' ').encode()+small,2,old_ok=False)==lower('mixed_bound_reference',small,2,old_ok=True)
 # A >4 MiB raw file and valid UTF-8 split across 64 KiB read boundaries.
 raw=b' '*(4194304+65535)+'草· ·艹'.encode()
 assert lower('large_source_file',raw,old_ok=False)==lower('small_source','草· ·艹'.encode(),old_ok=True)
 src.write_bytes(raw)
 q,_=run([cli/'cao-front-data','s',src]);assert q.returncode==0 and q.stdout==raw
 report['source_snapshot']={'source_bytes':len(raw),'sha256':sha(raw),'copy_exact':True}
 # In the public route the SHA frame uses a 24-bit input length. Reject
 # 2^24 bytes before reading; a sparse test does not allocate source data.
 with src.open('wb') as f:f.truncate(1<<24)
 q,_=run([cli/'cao-front-data','s',src]);assert q.returncode!=0 and not q.stdout and b'u24 SHA' in q.stderr
 report['source_snapshot']['u24_one_over_refused']=True
 with src.open('wb') as f:f.truncate((1<<24)-1)
 q,_=run([cli/'cao-front-data','s',src]);assert q.returncode==0 and len(q.stdout)==(1<<24)-1 and q.stdout.count(0)==len(q.stdout)
 report['source_snapshot']['u24_exact_accepted']=True
 # Output is measured by actual emitted records/code, not source bytes.
 frame=lower('large_code',('·艹'*40000).encode(),old_ok=True)
 assert len(frame)==1000014
 edge=(1048576-32-13)//25
 assert len(lower('machine_edge',('·艹'*edge).encode()))==14+25*edge
 lower('machine_one_over',('·艹'*(edge+1)).encode(),ok=False,err=b'actual IR or machine frame')
 lower('machine_capacity',('·艹'*42000).encode(),ok=False,err=b'actual IR or machine frame')
 lower('plan_capacity',('·艹'*210000).encode(),ok=False,err=b'actual IR or machine frame')
 lower('raw_sentinel',b' '*(65535)+b'\xff',ok=False)
 lower('incomplete_utf8',b' '*(65535)+'草'.encode()+b'\xe8',ok=False)
 lower('call_mismatch','曹操'.encode(),ok=False)
 lower('loop_depth',('？草'*121+'？？'*121).encode(),ok=False)
 lower('loop_unbalanced','？草'.encode(),ok=False)
 # A small source fits the inherited file limit but its expanded plan
 # does not. No successful machine frame may escape on OS refusal.
 lower('inherited_resource_limit',('草曹'*300).encode(),ok=False,limit=4096)
 src.write_bytes('草·'.encode());count.write_bytes(b'\0\0\xa3')
 mismatches=[(cli/'cao-lower-x64',base/'native-toolchain/linux-x64'),(base/'native-toolchain/experimental/linux-x64/cao-lower-x64',tool)]
 for driver,tools in mismatches:
  q,_=run([driver,tools,src,count]);assert q.returncode!=0 and not q.stdout
 report['mixed_protocol_refused']=True
 a.receipt.write_text(json.dumps(report,indent=2)+'\n')
