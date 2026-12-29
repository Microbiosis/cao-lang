#!/usr/bin/env python3
"""Paired mode-03 planner, lowerer and public bound-build measurements."""
import argparse,hashlib,json,os,struct,subprocess,tempfile,time,statistics
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('baseline',type=Path)
p.add_argument('--receipt',type=Path,required=True);p.add_argument('--pairs',type=int,default=5);p.add_argument('--compound-heavy',action='store_true');p.add_argument('--skip-budget-edge',action='store_true',help='bound behavior is checked independently by verify-source-plan.py')
p.add_argument('--schema',default='cao-plan-v3-output-layout-benchmark')
a=p.parse_args();assert a.pairs>=5
candidate=Path(__file__).resolve().parents[2];prior=a.baseline.resolve();roots={'prior':prior,'plan':candidate}
ENV={'PATH':'/nonexistent'}
def h(data):return hashlib.sha256(data).hexdigest()
def measured(cmd,source,tmp):
 inp=tmp/'input';inp.write_bytes(source)
 with inp.open('rb') as f,(tmp/'stdout').open('wb') as out,(tmp/'stderr').open('wb') as err:
  t=time.monotonic_ns();pr=subprocess.Popen([str(x) for x in cmd],stdin=f,stdout=out,stderr=err,env=ENV)
  _,status,u=os.wait4(pr.pid,0);pr.returncode=os.waitstatus_to_exitcode(status);wall=(time.monotonic_ns()-t)/1e9
 assert pr.returncode==0,(cmd,pr.returncode,(tmp/'stderr').read_bytes()[:200])
 data=(tmp/'stdout').read_bytes();return {'wall_seconds':wall,'cpu_seconds':u.ru_utime+u.ru_stime,'maxrss_kib':u.ru_maxrss,'output_bytes':len(data),'sha256':h(data)},data
def run(cmd,data=b''):return subprocess.run([str(x) for x in cmd],input=data,env=ENV,stdout=subprocess.PIPE,check=True,timeout=180).stdout
def med(rows):return {m:statistics.median(r[m] for r in rows) for m in ('wall_seconds','cpu_seconds','maxrss_kib')}
report={'schema':a.schema,'cpu_affinity':sorted(os.sched_getaffinity(0)),'baseline':subprocess.check_output(['git','rev-parse','HEAD'],cwd=prior,text=True).strip(),'pairs':a.pairs,'profiles':{}}
with tempfile.TemporaryDirectory(prefix='cao-source-plan-') as td:
 tmp=Path(td);e=candidate/'examples/native'
 ops=[r.split('\t')[1] for r in (candidate/'examples/vm/opcodes.tsv').read_text().splitlines()[1:] if r.split('\t')[2] not in ('[',']')]
 mixed=tmp/'mixed.cao';mixed.write_bytes((' '.join(ops)+'\n').encode()*32)
 stress=tmp/'stress.cao';stress.write_bytes(('草· ·· 曹草 ·· ··\n'*2048).encode()+(e/'static-provider.cao').read_bytes())
 bind=tmp/'stress.caobind';lines=(e/'ember-provider.caobind').read_text().splitlines();lines[0]='CAO-SOURCE-BIND 1 '+h(stress.read_bytes());bind.write_text('\n'.join(lines)+'\n')
 moves=tmp/'moves.cao';moves.write_bytes(('艹草 漕· 曺· 艹艹 曹曹 操操\n'*128).encode())
 large=tmp/'large.cao';large.write_bytes(('曹草'*262144).encode())
 compound=tmp/'compound.cao';compound.write_bytes(('草曹 草操 艹曹 艹操 屮· 槽· 䒑· 糙· 襙· 艚· 螬·\n'*64).encode())
 output=tmp/'records.cao';output.write_bytes(('草· ·艹 ？艹 ·· ·艹 ？草 草艹 ？？ 漕· 曺·\n'*2048).encode())
 for name,src in [('records',output),('mixed',mixed),('stress',stress),('tensor',e/'tensor-geometry.cao'),('provider',e/'static-provider.cao'),('movement',moves)]+([] if a.skip_budget_edge else [('budget_edge',large)])+([('compound',compound)] if a.compound_heavy else []):
  raw=src.read_bytes();tokens=''.join(raw.decode().split());assert len(tokens)%2==0
  count=sum(tokens[i:i+2]=='曹操' for i in range(0,len(tokens),2));mode=1 if len(raw)<=838860 else 2
  # The source is already an immutable known-valid benchmark snapshot.
  ir_input=bytes([mode])+raw+b'\xff';plan_input=b'\x03'+struct.pack('<H',count)+raw+b'\xff'
  countfile=tmp/'count';countfile.write_bytes(struct.pack('<H',count)+b'\xa3')
  want_ir=run([prior/'native-toolchain/linux-x64/native-source-ir'],ir_input)
  want=run([prior/'native-toolchain/linux-x64/native-source-plan'],plan_input)
  assert want.startswith(b'\xa4') and want.endswith(b'\xa7')
  old_machine=run([prior/'native-toolchain/experimental/linux-x64/cao-lower-x64',prior/'native-toolchain/linux-x64',src,countfile])
  record={'source_bytes':len(raw),'binding_count':count,'canonical_ir_bytes':len(want_ir),'skeleton_records':(len(want)-2)//5,'skeleton_bytes':len(want),'skeleton_sha256':h(want),'machine_bytes':len(old_machine),'machine_sha256':h(old_machine),'stage':{'prior':[],'plan':[]},'lower':{'prior':[],'plan':[]}}
  report['profiles'][name]=record
  for i in range(a.pairs):
   for label in ('prior','plan') if i%2==0 else ('plan','prior'):
    tool=roots[label]/'native-toolchain/linux-x64'
    r,out=measured([tool/'native-source-plan'],plan_input,tmp)
    assert out==want;record['stage'][label].append(r)
    r,m=measured([roots[label]/'native-toolchain/experimental/linux-x64/cao-lower-x64',tool,src,countfile],b'',tmp)
    assert m==old_machine;record['lower'][label].append(r)
  for key in ('stage','lower'):record[key+'_medians']={k:med(v) for k,v in record[key].items()}
  print(name,'stage',record['stage_medians'],'lower',record['lower_medians'],flush=True)
  a.receipt.write_text(json.dumps(report,indent=2)+'\n')
 for profile,src,binding,external,payload in [
  ('tensor',e/'tensor-geometry.cao',e/'tensor-geometry.caobind',False,(e/'tensor-geometry.bin').read_bytes()),
  ('provider',e/'static-provider.cao',e/'ember-provider.caobind',True,b'\x01'),
  ('stress',stress,bind,True,b'\x01')]:
  rr=report['profiles'][profile];rr['full_bound']={'prior':[],'plan':[]}
  for i in range(a.pairs):
   for label in ('prior','plan') if i%2==0 else ('plan','prior'):
    base=roots[label];dest=tmp/f'{profile}-{label}-{i}'
    cmd=[base/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound']
    if external:cmd+=['--provider-object']
    cmd += [base,dest,src,binding]
    if external:cmd += [e/'provider'/v for v in ('ember.tsv','ember.lock','ember.o','ember-object.lock')]
    r,_=measured(cmd,b'',tmp);r['elf_bytes']=dest.stat().st_size;r['elf_sha256']=h(dest.read_bytes())
    output=run([dest],payload)
    if external:assert output==bytes.fromhex('4406ffff')
    r['program_output_sha256']=h(output);rr['full_bound'][label].append(r);dest.unlink()
   allrows=[v for vals in rr['full_bound'].values() for v in vals]
   assert len({x['elf_sha256'] for x in allrows})==len({x['program_output_sha256'] for x in allrows})==1
  rr['full_bound_medians']={k:med(v) for k,v in rr['full_bound'].items()}
  print(profile,'full',rr['full_bound_medians'],flush=True)
  a.receipt.write_text(json.dumps(report,indent=2)+'\n')
