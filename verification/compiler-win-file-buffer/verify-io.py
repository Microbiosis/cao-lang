#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise real Win64 compiler file writes through Linux MS-ABI fixture.
Instrument only the fixture's WriteFile stub, never the compiled runtime.
"""
import argparse, hashlib, json, os, re, select, subprocess as sp, tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('prior',type=Path);p.add_argument('candidate',type=Path);p.add_argument('runtime',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
prior,candidate=a.prior.resolve(),a.candidate.resolve();runtime=a.runtime.read_bytes()
repo=Path(__file__).resolve().parents[2];env={'PATH':'/nonexistent'}
h=lambda b:hashlib.sha256(b).hexdigest();rows=[]
with tempfile.TemporaryDirectory(prefix='cao-win-output-') as td:
 d=Path(td);runner=d/'runner';s=(repo/'verification/fixtures/win64-coff-provider/pe-abi-harness.c').read_text()
 src='static MS int wr(intptr_t fd,void *p,uint32_t n,uint32_t *out,void *ov){(void)ov;ssize_t k=write((int)fd,p,n);*out=k<0?0:(uint32_t)k;return k>=0;}'
 dst='''static unsigned file_writes;
 static MS int wr(intptr_t fd,void *p,uint32_t n,uint32_t *out,void *ov){
 (void)ov;if(fd>2){++file_writes;const char*fail=getenv("CAO_PE_TEST_FAIL_WRITE");
 const char*short_at=getenv("CAO_PE_TEST_SHORT_WRITE");
 if(fail&&file_writes==strtoul(fail,0,10)){*out=0;return 0;}
 if(short_at&&file_writes==strtoul(short_at,0,10)&&n)n--;}
 ssize_t k=write((int)fd,p,n);*out=k<0?0:(uint32_t)k;return k>=0;}'''
 assert s.count(src)==1;s=s.replace(src,dst)
 assert 'static MS void done(unsigned code){_exit(code);}' in s
 s=s.replace('static MS void done(unsigned code){_exit(code);}','static MS void done(unsigned code){dprintf(2,"FILE_WRITES=%u\\n",file_writes);_exit(code);}')
 # Allow the three documented compiler target selectors in this test-only runner.
 assert s.count('!strcmp(argv[2],"win64")')==1
 s=s.replace('!strcmp(argv[2],"win64")','(!strcmp(argv[2],"win64")||!strcmp(argv[2],"linux-x64")||!strcmp(argv[2],"linux-arm64")||!strcmp(argv[2],"linux-riscv64"))')
 f=d/'runner.c';f.write_text(s);sp.run(['cc','-O2','-fPIE','-pie',f,'-o',runner],check=True)
 def comp(exe,raw,label,ok,extra=None,target='win64'):
  source=d/(label+'.cao');source.write_bytes(raw);out=d/(label+'.out')
  r=sp.run([runner,exe,target,source,out],env={**env,**(extra or {})},capture_output=True,timeout=200)
  assert (r.returncode==0)==ok,(label,r.returncode,r.stderr)
  assert out.exists()==ok,(label,out.exists())
  matches=re.findall(rb'FILE_WRITES=(\d+)',r.stderr);assert len(matches)==1,(label,r.stderr)
  return (out.read_bytes() if ok else None),int(matches[0]),out
 for target in ('win64','linux-x64','linux-arm64','linux-riscv64'):
  for pad in (0,4095,4096,4097,8192):
   raw=b' '*pad+'操？·艹'.encode()
   x,n,_=comp(prior,raw,f'{target}-{pad}-old',True,target=target)
   y,m,out=comp(candidate,raw,f'{target}-{pad}-new',True,target=target)
   assert n==529920 and m==130,(target,pad,n,m)
   if target=='win64':
    assert x[:1536]==y[:1536] and x[5632:]==y[5632:] and y[1536:5632]==runtime
    assert sp.check_output([runner,out],env=env,timeout=10)==b'\x01'
   else:assert x==y
   rows.append({'target':target,'padding':pad,'prior_write_calls':n,'candidate_write_calls':m,'source_bytes':len(raw),'sha256':h(y)})
 for k in (1,65,130):
  for key in ('CAO_PE_TEST_FAIL_WRITE','CAO_PE_TEST_SHORT_WRITE'):
   _,calls,_=comp(candidate,'操？·艹'.encode(),f'{key}-{k}',False,{key:str(k)})
   assert calls==k
 for i,raw in enumerate((b'\0','草'.encode(),'草 ·'.encode(),b'\xff')):
  comp(candidate,raw,f'bad-{i}',False)
 src=d/'collision.cao';src.write_text('草·');out=d/'collision.out';out.write_bytes(b'KEEP')
 r=sp.run([runner,candidate,'win64',src,out],env=env,capture_output=True);assert r.returncode and out.read_bytes()==b'KEEP'
 r=sp.run([runner,candidate,'win64',d/'missing',d/'absent'],env=env,capture_output=True);assert r.returncode and not (d/'absent').exists()
 _,_,out=comp(candidate,'·草·艹·草？艹'.encode(),'raw-interactive',True)
 q=sp.Popen([runner,out],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL,env=env)
 try:
  q.stdin.write(b'A');q.stdin.flush();assert select.select([q.stdout],[],[],3)[0];assert os.read(q.stdout.fileno(),1)==b'A'
  q.stdin.write(b'B');q.stdin.flush();q.stdin.close();assert q.stdout.read()==b'66\n';assert q.wait(timeout=3)==0
 finally:
  if q.poll() is None:q.kill();q.wait()
a.receipt.write_text(json.dumps({'schema':'cao-win64-output-buffer-v1','harness':'Linux x86-64 MS ABI WriteFile stub','rows':rows,'short_or_failed_write_rejected':6,'invalid_source_rejected':4,'collision_preserved':True,'missing_source_rejected':True,'raw_immediate':True,'path_empty':True},indent=2)+'\n')
