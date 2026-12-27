#!/usr/bin/env python3
"""Interleaved raw CPU/wall/RSS measurements and exact source/IR/build comparison."""
import argparse,hashlib,json,os,struct,subprocess,tempfile,time,statistics
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('baseline',type=Path);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--pairs',type=int,default=7)
a=p.parse_args();assert a.pairs>=5
candidate=Path(__file__).resolve().parents[2];prior=a.baseline.resolve()
roots={'prior':prior,'fused':candidate};ENV={'PATH':'/nonexistent'}
def h(data):return hashlib.sha256(data).hexdigest()
def measured(cmd,src,tmp):
 with (tmp/'stdout').open('wb') as out, (tmp/'stderr').open('wb') as err:
  with src.open('rb') if src else open(os.devnull,'rb') as inp:
   t=time.monotonic_ns();proc=subprocess.Popen([str(x) for x in cmd],stdin=inp,stdout=out,stderr=err,env=ENV)
   _,status,usage=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(status)
   wall=(time.monotonic_ns()-t)/1e9
 assert proc.returncode==0,(cmd,proc.returncode,(tmp/'stderr').read_bytes()[:300])
 data=(tmp/'stdout').read_bytes()
 return {'wall_seconds':wall,'cpu_seconds':usage.ru_utime+usage.ru_stime,'maxrss_kib':usage.ru_maxrss,'output_bytes':len(data),'sha256':h(data)},data
def run(cmd,src=b''):
 return subprocess.run([str(x) for x in cmd],input=src,env=ENV,stdout=subprocess.PIPE,check=True,timeout=180).stdout
def count(ir):
 assert ir.endswith(b'\xa9');i=n=0
 while i<len(ir)-1:
  i+=2 if ir[i] in b'AM' else 1;n+=1
 assert i==len(ir)-1;return n
report={'baseline':subprocess.check_output(['git','rev-parse','HEAD'],cwd=prior,text=True).strip(),'pairs':a.pairs,'profiles':{}}
with tempfile.TemporaryDirectory(prefix='cao-source-ir-') as td:
 tmp=Path(td);e=candidate/'examples/native'
 ops=[r.split('\t')[1] for r in (candidate/'examples/vm/opcodes.tsv').read_text().splitlines()[1:]]+['曹操']
 mixed=tmp/'mixed.cao';mixed.write_bytes((' '.join(ops)+'\n').encode()*512)
 stress=tmp/'stress.cao';stress.write_bytes(('草· ·· 曹草 ·· ··\n'*2048).encode()+(e/'static-provider.cao').read_bytes())
 bind=tmp/'stress.caobind';lines=(e/'ember-provider.caobind').read_text().splitlines();lines[0]='CAO-SOURCE-BIND 1 '+h(stress.read_bytes());bind.write_text('\n'.join(lines)+'\n')
 large=tmp/'large.cao';large.write_bytes(('曹草'*262144).encode())
 pt=prior/'native-toolchain/linux-x64';ct=candidate/'native-toolchain/linux-x64'
 for name,source in [('mixed',mixed),('stress',stress),('tensor',e/'tensor-geometry.cao'),('provider',e/'static-provider.cao'),('budget_edge',large)]:
  src=source.read_bytes(); primitive=run([pt/'native-source-decode'],src+b'\xff')
  want=run([pt/'native-primitive-fold'],primitive)
  first=b'\x01' if len(src)<=838860 else b'\x02'
  got=run([ct/'native-source-ir'],first+src+b'\xff')
  assert want==got
  priorin=tmp/'prior.in';priorin.write_bytes(src+b'\xff')
  newin=tmp/'fused.in';newin.write_bytes(first+src+b'\xff')
  primfile=tmp/'primitive';primfile.write_bytes(primitive)
  record={'source_bytes':len(src),'primitive_bytes':len(primitive)-1,'ir_bytes':len(want),'ir_records':count(want),'ir_sha256':h(want),'stage':{'prior':[],'fused':[]},'lower':{'prior':[],'fused':[]}}
  report['profiles'][name]=record
  cnt=tmp/'count';cnt.write_bytes(struct.pack('<H',source.read_text().count('曹操'))+b'\xa3')
  # mixed is a lexical/IR-only benchmark with many calls and arbitrary loop nesting.
  lower_allowed=name!='mixed'
  for i in range(a.pairs):
   for label in (('prior','fused') if i%2==0 else ('fused','prior')):
    if label=='prior':
     r1,prim=measured([pt/'native-source-decode'],priorin,tmp);assert prim==primitive
     primfile.write_bytes(prim)
     r2,ir=measured([pt/'native-primitive-fold'],primfile,tmp);assert ir==want
     r={'wall_seconds':r1['wall_seconds']+r2['wall_seconds'],'cpu_seconds':r1['cpu_seconds']+r2['cpu_seconds'],'maxrss_kib':max(r1['maxrss_kib'],r2['maxrss_kib']),'output_bytes':len(ir),'sha256':h(ir)}
    else:
     r,ir=measured([ct/'native-source-ir'],newin,tmp);assert ir==want
    record['stage'][label].append(r)
    if lower_allowed:
     rr=roots[label];r,data=measured([rr/'native-toolchain/experimental/linux-x64/cao-lower-x64',rr/'native-toolchain/linux-x64',source,cnt],None,tmp)
     record['lower'][label].append(r)
   if lower_allowed:
    v=[q['sha256'] for rows in record['lower'].values() for q in rows];assert len(set(v))==1,(name,v)
   a.receipt.write_text(json.dumps(report,indent=2)+'\n')
  print(name,'stage medians', {k:statistics.median(q['wall_seconds'] for q in rows) for k,rows in record['stage'].items()},flush=True)
 for profile,source,binding,external,payload in [
  ('tensor',e/'tensor-geometry.cao',e/'tensor-geometry.caobind',False,(e/'tensor-geometry.bin').read_bytes()),
  ('provider',e/'static-provider.cao',e/'ember-provider.caobind',True,b'\x01'),
  ('stress',stress,bind,True,b'\x01')]:
  record=report['profiles'][profile];record['full_bound']={'prior':[],'fused':[]}
  for i in range(a.pairs):
   for label in (('prior','fused') if i%2==0 else ('fused','prior')):
    rr=roots[label];out=tmp/f'{profile}-{label}-{i}';cmd=[rr/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound']
    if external:cmd+=['--provider-object']
    cmd.extend([rr,out,source,binding])
    if external:cmd.extend(e/'provider'/v for v in ('ember.tsv','ember.lock','ember.o','ember-object.lock'))
    r,_=measured(cmd,None,tmp);r['elf_bytes']=out.stat().st_size;r['elf_sha256']=h(out.read_bytes());z=run([out],payload)
    if external:assert z==bytes.fromhex('4406ffff')
    r['program_output_sha256']=h(z);record['full_bound'][label].append(r)
    out.unlink()
   allrows=[q for v in record['full_bound'].values() for q in v]
   assert len({q['elf_sha256'] for q in allrows})==1 and len({q['program_output_sha256'] for q in allrows})==1
   a.receipt.write_text(json.dumps(report,indent=2)+'\n')
  print(profile,'full build medians', {k:statistics.median(q['wall_seconds'] for q in rows) for k,rows in record['full_bound'].items()},flush=True)
for record in report['profiles'].values():
 for key in ('stage','lower','full_bound'):
  if key not in record or not record[key]['prior']:continue
  record[key+'_medians']={label:{metric:statistics.median(v[metric] for v in rows) for metric in ('wall_seconds','cpu_seconds','maxrss_kib')} for label,rows in record[key].items()}
a.receipt.write_text(json.dumps(report,indent=2)+'\n')
