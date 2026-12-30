#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual Win64 ABI compiler with instrumented fixture ReadFile/WriteFile.
No instrumentation in the emitted native runtime.
"""
import argparse,hashlib,json,os,re,select,subprocess as sp,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('prior',type=Path);p.add_argument('candidate',type=Path);p.add_argument('runtime',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
prior,candidate=a.prior.resolve(),a.candidate.resolve();runtime=a.runtime.read_bytes();repo=Path(__file__).resolve().parents[2];env={'PATH':'/nonexistent'};h=lambda b:hashlib.sha256(b).hexdigest();rows=[]
with tempfile.TemporaryDirectory(prefix='cao-win-input-') as td:
 d=Path(td);runner=d/'runner';s=(repo/'verification/fixtures/win64-coff-provider/pe-abi-harness.c').read_text()
 rd='static MS int rd(intptr_t fd,void *p,uint32_t n,uint32_t *out,void *ov){(void)ov;ssize_t k=read((int)fd,p,n);*out=k<0?0:(uint32_t)k;return k>=0;}'
 dst='''static unsigned file_reads,file_writes;
 static MS int rd(intptr_t fd,void *p,uint32_t n,uint32_t *out,void *ov){
 (void)ov;if(fd>2){++file_reads;
 const char*fail=getenv("CAO_PE_TEST_FAIL_READ"),*limit=getenv("CAO_PE_TEST_READ_LIMIT"),*bad=getenv("CAO_PE_TEST_BAD_COUNT");
 if(fail&&file_reads==strtoul(fail,0,10)){*out=0;return 0;}
 if(bad&&file_reads==strtoul(bad,0,10)){*out=n+1;return 1;}
 if(limit&&n>strtoul(limit,0,10))n=(uint32_t)strtoul(limit,0,10);}
 ssize_t k=read((int)fd,p,n);*out=k<0?0:(uint32_t)k;return k>=0;}'''
 assert s.count(rd)==1;s=s.replace(rd,dst)
 wr='static MS int wr(intptr_t fd,void *p,uint32_t n,uint32_t *out,void *ov){(void)ov;ssize_t k=write((int)fd,p,n);*out=k<0?0:(uint32_t)k;return k>=0;}'
 dst='''static MS int wr(intptr_t fd,void *p,uint32_t n,uint32_t *out,void *ov){
 (void)ov;if(fd>2){++file_writes;
 const char*fail=getenv("CAO_PE_TEST_FAIL_WRITE"),*short_at=getenv("CAO_PE_TEST_SHORT_WRITE");
 if(fail&&file_writes==strtoul(fail,0,10)){*out=0;return 0;}
 if(short_at&&file_writes==strtoul(short_at,0,10)&&n)n--;}
 ssize_t k=write((int)fd,p,n);*out=k<0?0:(uint32_t)k;return k>=0;}'''
 assert s.count(wr)==1;s=s.replace(wr,dst)
 assert 'static MS void done(unsigned code){_exit(code);}' in s
 s=s.replace('static MS void done(unsigned code){_exit(code);}','static MS void done(unsigned code){dprintf(2,"FILE_READS=%u FILE_WRITES=%u\\n",file_reads,file_writes);_exit(code);}')
 assert s.count('!strcmp(argv[2],"win64")')==1
 s=s.replace('!strcmp(argv[2],"win64")','(!strcmp(argv[2],"win64")||!strcmp(argv[2],"linux-x64")||!strcmp(argv[2],"linux-arm64")||!strcmp(argv[2],"linux-riscv64"))')
 f=d/'runner.c';f.write_text(s);sp.run(['cc','-O2','-fPIE','-pie',f,'-o',runner],check=True)
 def comp(exe,raw,label,ok,extra=None,target='win64'):
  source=d/(label+'.cao');source.write_bytes(raw);out=d/(label+'.out')
  r=sp.run([runner,exe,target,source,out],env={**env,**(extra or {})},capture_output=True,timeout=200)
  assert (r.returncode==0)==ok,(label,r.returncode,r.stderr)
  assert out.exists()==ok,(label,out.exists())
  matches=re.findall(rb'FILE_READS=(\d+) FILE_WRITES=(\d+)',r.stderr);assert len(matches)==1,(label,r.stderr)
  rd,wr=map(int,matches[0]);return (out.read_bytes() if ok else None),rd,wr,out
 def equal(target,x,y):
  if target=='win64':
   assert x[:1536]==y[:1536] and x[5632:]==y[5632:] and y[1536:5632]==runtime
  else:assert x==y
 for target in ('win64','linux-x64','linux-arm64','linux-riscv64'):
  for pad in (0,4094,4095,4096,4097,8190,8191,8192,8193,16384):
   raw=b' '*pad+'操？·艹'.encode()
   x,rd,wr,_=comp(prior,raw,f'{target}-{pad}-old',True,target=target)
   y,u,v,out=comp(candidate,raw,f'{target}-{pad}-new',True,target=target)
   equal(target,x,y);assert wr==v==130,(target,pad,rd,wr,u,v)
   eof=rd-len(raw);assert eof==2 and u==(len(raw)+4095)//4096+eof,(target,pad,rd,u,len(raw))
   if target=='win64':assert sp.check_output([runner,out],env=env,stderr=sp.DEVNULL,timeout=10)==b'\x01'
   rows.append({'target':target,'padding':pad,'source_bytes':len(raw),'prior_read_calls':rd,'candidate_read_calls':u,'write_calls':v,'sha256':h(y)})
 # Actual larger sources, including the complete current compiler source.
 large=[]
 for label,raw in [('whitespace-128k',b' '*131072+'操？·艹'.encode()),('compiler-source',(repo/'source/compiler.cao').read_bytes())]:
  x,rd,wr,_=comp(prior,raw,label+'-old',True)
  y,u,v,_=comp(candidate,raw,label+'-new',True)
  equal('win64',x,y);eof=rd-len(raw);assert eof==2 and u==(len(raw)+4095)//4096+eof and wr==v==130
  large.append({'profile':label,'source_bytes':len(raw),'prior_read_calls':rd,'candidate_read_calls':u,'write_calls':v,'sha256':h(y)})
 # No bytes is legal; EOF must leave the initialized cell unchanged.
 x,rd,_,_=comp(prior,b'','empty-old',True);y,u,_,_=comp(candidate,b'','empty-new',True);equal('win64',x,y);assert 1<=rd==u<=2
 for limit in (1,7,4095):
  raw=b' '*8191+'操？·艹'.encode();x,rd,_,_=comp(prior,raw,f'short-old-{limit}',True)
  y,n,w,_=comp(candidate,raw,f'short-new-{limit}',True,{'CAO_PE_TEST_READ_LIMIT':str(limit)})
  equal('win64',x,y);assert n==(len(raw)+limit-1)//limit+(rd-len(raw)) and w==130
 for k in (1,2,3):
  for key in ('CAO_PE_TEST_FAIL_READ','CAO_PE_TEST_BAD_COUNT'):
   _,n,_,_=comp(candidate,b' '*8193+'操？·艹'.encode(),f'{key}-{k}',False,{key:str(k)});assert n==k
 for k in (1,65,130):
  for key in ('CAO_PE_TEST_FAIL_WRITE','CAO_PE_TEST_SHORT_WRITE'):
   _,_,n,_=comp(candidate,'操？·艹'.encode(),f'{key}-{k}',False,{key:str(k)});assert n==k
 for pad in (0,4095,4096,8191,8192):
  for i,raw in enumerate((b'\0','草'.encode(),'草 ·'.encode(),b'\xff')):
   for lab,exe in [('old',prior),('new',candidate)]:
    comp(exe,b' '*pad+raw,f'bad-{pad}-{i}-{lab}',False)
 src=d/'collision.cao';src.write_text('草·');out=d/'collision.out';out.write_bytes(b'KEEP')
 r=sp.run([runner,candidate,'win64',src,out],env=env,capture_output=True);assert r.returncode and out.read_bytes()==b'KEEP'
 r=sp.run([runner,candidate,'win64',d/'missing',d/'absent'],env=env,capture_output=True);assert r.returncode and not (d/'absent').exists()
 for exe,label in [(prior,'old'),(candidate,'new')]:
  _,_,_,out=comp(exe,'·草·艹·草？艹'.encode(),'raw-interactive-'+label,True)
  q=sp.Popen([runner,out],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL,env=env)
  try:
   q.stdin.write(b'A');q.stdin.flush();assert select.select([q.stdout],[],[],3)[0];assert os.read(q.stdout.fileno(),1)==b'A'
   q.stdin.write(b'B');q.stdin.flush();q.stdin.close();assert q.stdout.read()==b'66\n';assert q.wait(timeout=3)==0
  finally:
   if q.poll() is None:q.kill();q.wait()
a.receipt.write_text(json.dumps({'schema':'cao-win64-input-buffer-v1','harness':'Linux x86-64 MS ABI ReadFile and WriteFile stubs','rows':rows,'large_sources':large,'empty_source_exact':True,'short_positive_reads_exact':3,'read_error_or_impossible_count_refused':6,'write_error_or_short_write_refused':6,'invalid_source_both_generations':40,'collision_preserved':True,'missing_refused':True,'raw_immediate_both_generations':True,'path_empty':True},indent=2)+'\n')
print('40 four-target input boundary cases and short read/error/write/raw tests passed')
