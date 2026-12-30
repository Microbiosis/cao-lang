#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Target-native dependency-lock capacity, exact replay and linked workspace checks."""
import argparse,hashlib,json,os,shutil,statistics,struct,subprocess as sp,sys,tempfile,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
root=Path(__file__).resolve().parents[2];fix=root/'verification/armrv-trio/fixtures'
sys.path.insert(0,str(root/'verification/armrv-wide-cmr1'))
from emit import source
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--clang',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--target',choices=('arm64','riscv64'));p.add_argument('--managed',action='store_true');p.add_argument('--boundary-only',action='store_true');p.add_argument('--wide-managed',action='store_true');p.add_argument('--wide-lock-managed',action='store_true');p.add_argument('--fixture-out',type=Path);a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'};abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';h=lambda x:hashlib.sha256(x).hexdigest()
def task(spec):
 t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);dist=root/f'native-toolchain/experimental/linux-{t}'
 def run(*cmd,data=b'',rc=0):
  r=sp.run([str(x) for x in cmd],input=data,capture_output=True,env=env,timeout=5400)
  assert r.returncode==rc,(t,cmd,r.returncode,rc,r.stderr[:300])
  if rc:assert not r.stdout
  return r.stdout
 def tree(d):return {str(x.relative_to(d)):x.read_bytes() for x in d.rglob('*') if x.is_file()}
 with tempfile.TemporaryDirectory(prefix='cao-role-vector-') as td:
  d=Path(td);sdk=d/'sdk';sdk.mkdir();old=d/'old-sdk';old.mkdir();lic=(root/'LICENSE').read_bytes()
  for s in (sdk,old):
   for name in ('cao-workspace-sdk','cao-workspace-build','cao-workspace-replay','cao-workspace-integrity','cao-workspace-range','cao-prel-link-trio'):shutil.copy2(dist/name,s/name)
   shutil.copy2(root/f'bootstrap/linux-{t}/cao',s/'compiler')
  for tool in ('replay','range','build'):shutil.copy2(a.baseline.resolve()/t/f'cao-workspace-{tool}',old/f'cao-workspace-{tool}')
  def entry(s):return (q,s/'cao-workspace-sdk','--runner',q)
  contract=d/'abi';contract.write_bytes(abi)
  app=(fix/f'{tag}-app-direct.o').read_bytes();std=(fix/f'{tag}-stdlib.o').read_bytes()
  def chain(n):
   objs=[]
   for i in range(n):
    dst=d/f'part{i}.o';args=[f'-DENTRY={("provider" if not i else "helper"+str(i))}',f'-DLEAF=3' if i==n-1 else f'-DCALLEE=helper{i+1}']
    sp.run([str(a.clang),f'--target={isa}-linux-gnu',*(['-march=rv64im','-mabi=lp64'] if isa=='riscv64' else []),*args,'-c',str(fix/'provider-bundle.S'),'-o',str(dst)],check=True,capture_output=True)
    objs.append(dst.read_bytes())
   return objs
  def fixture(n,real,explicit=False,long_fields=False):
   reg=d/f'reg-{n}-{real}-{explicit}';reg.mkdir();ws=d/f'ws-{n}-{real}-{explicit}'
   raw=chain(n-2) if real else fixed
   version=('18446744073709551615.18446744073709551615.18446744073709551615' if long_fields else '1.0.0')
   def name64(s):return s+'-'+'a'*(63-len(s)) if long_fields else s
   values={('app','emit'):app,('z-math','obj-stdlib'):std,('a-service','obj-provider'):raw[0]}
   for i in range(1,n-2):
    # Keep each package manifest below its separate 128 file-row limit.
    values[(f'helper-{(i-1)//80:02d}',f'obj-{i:03d}')]=raw[i] if real else raw[-1]
   if long_fields:values={(name64(k[0]),name64(k[1])):v for k,v in values.items()}
   names=sorted({k[0] for k in values});deps={name:[] for name in names}
   deps[name64('app')]=[name64('z-math'),name64('a-service')];deps[name64('a-service')]=[name for name in names if name.startswith('helper-')]
   src={}
   for name in names:
    loc=reg/name;(loc/'fragments').mkdir(parents=True);(loc/'LICENSE').write_bytes(lic)
    files=[]
    for k,obj in reversed(list(values.items())):
     if k[0]!=name:continue
     fragment=k[1];s=source(obj);src[k]=s;(loc/'fragments'/f'{fragment}.cao').write_bytes(s)
     files.append(f'file\tfragment\t{fragment}\t{h(s)}\n')
    (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\n'+''.join(files))
    if deps[name]:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t{version}\n' for x in deps[name]))
   (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{x}\t{version}\t{x}\n' for x in reversed(names)))
   roles=[(name64(x),name64(y)) for x,y in [('app','emit'),('z-math','obj-stdlib'),('a-service','obj-provider')]]
   link=roles+sorted(set(values)-set(roles));order=roles if explicit else roles[:1];order=order+sorted(set(values)-set(order))
   chosen=roles if explicit else roles[:1]
   ws.write_text(f"CAO-OBJECT-WORKSPACE\t1\nrequire\t{name64('app')}\t{version}\n"+''.join(f'use\t{x}\tfragment\t{y}\n' for x,y in chosen))
   return reg,ws,values,src,order,link
  def verify_plan(out,src,order):
   lock=(out/'cao.resolved').read_bytes();uses=[x.decode().split('\t') for x in lock.splitlines() if x.startswith(b'use\t')]
   assert [(x[1],x[4]) for x in uses]==order and [x[5] for x in uses]==[h(src[k]) for k in order]
   plan=out/'plan';assert (plan/'build.csp').read_bytes()==b'CSP1\n'+b''.join(h(src[k]).encode()+b'\n' for k in order)
   for i,k in enumerate(order):assert (plan/f'{i:03d}.cao').read_bytes()==src[k]
   assert len(list(plan.glob('*.cao')))==len(order)
   return lock
  fixed=chain(3);rows=[];samples={'prior':[],'candidate':[]}
  if a.boundary_only:
   results=[]
   for n,long_fields in ((600,False),(701,False),(999,False),(1000,True),(1001,False)):
    reg,ws,vals,src,order,link=fixture(n,False,long_fields=long_fields);out=d/f'boundary-{n}'
    names=sorted({k[0] for k in src})
    version=(reg/names[0]/'cao.package').read_text().splitlines()[1].split('\t')[2]
    expected=b'CAO-DEPS-LOCK\t1\nworkspace\t'+h(ws.read_bytes()).encode()+b'\n'
    for name in names:
     manifest=reg/name/'cao.package';dep=reg/name/'cao.deps'
     expected+=f'package\t{name}\t{version}\t{h(manifest.read_bytes())}\t{h(dep.read_bytes()) if dep.exists() else "-"}\n'.encode()
    expected+=b''.join(f'use\t{k[0]}\t{version}\tfragment\t{k[1]}\t{h(src[k])}\n'.encode() for k in order)
    rc=int(n>1000)
    run(*entry(sdk),'--resolve',sdk,reg,ws,out,rc=rc)
    old_out=d/f'old-boundary-{n}';old_rc=int(len(expected)>65536 or rc)
    run(*entry(old),'--resolve',old,reg,ws,old_out,rc=old_rc)
    if rc:
     assert not out.exists() and not old_out.exists()
     continue
    assert verify_plan(out,src,order)==expected
    if not old_rc:assert tree(old_out)==tree(out)
    else:assert not old_out.exists()
    # Reconstruct the reviewed plan directly from the byte-exact fresh lock.
    replay=d/f'reviewed-{n}'
    direct=(q,sdk/'cao-workspace-replay','--runner',q,'--locked',sdk/'cao-workspace-integrity',reg,ws)
    run(*direct,out/'cao.resolved',replay)
    assert tree(replay)==tree(out/'plan')
    if n in (701,1000):
     bad=d/'bad-lock';dest=d/'bad-plan'
     for kind,body in [('truncated',expected[:-1]),('control',expected[:-1]+b'\x00\n'),('appended',expected+b'bad\n'),('oversize',b'a'*500000+b'\n')]:
      bad.write_bytes(body);run(*direct,bad,dest,rc=1);assert not dest.exists()
     # Public --build-locked must reject malformed locks without publication.
     forged=d/'forged';forged.mkdir(exist_ok=True)
     (forged/'cao.resolved').write_bytes(expected[:-1])
     run(*entry(sdk),'--build-locked',sdk,reg,ws,forged,contract,dest,rc=1);assert not dest.exists()
    if n==1000 and a.fixture_out:
     fx=a.fixture_out.resolve()/t;fx.mkdir(parents=True,exist_ok=True)
     (fx/'lock').write_bytes(expected);(fx/'workspace').write_bytes(ws.read_bytes())
    results.append({'roles':n,'lock_bytes':len(expected),'plan_bytes':(out/'plan/build.csp').stat().st_size,'prior_refused':bool(old_rc),'long_fields':long_fields,'fresh_reviewed_exact':True})
    print(t,'boundary',results[-1],flush=True)
   assert not list(d.glob('*.cao-replay.*'))
   return {'target':t,'accepted':results,'1001_role_representation_refused':True,'malformed_locks_refused':True,'cleanup':True,'path_empty':True}
  for n in (() if (a.wide_managed or a.wide_lock_managed) else (16,17,33,129,257,401)):
   reg,ws,vals,src,order,link=fixture(n,n<=33)
   out=d/f'plan-{n}';run(*entry(sdk),'--resolve',sdk,reg,ws,out);lk=verify_plan(out,src,order)
   old_out=d/f'old-plan-{n}';run(*entry(old),'--resolve',old,reg,ws,old_out,rc=0)
   if n==16:
    assert tree(old_out)==tree(out)
    for i in range(5):
     for label,cur in ([('prior',old),('candidate',sdk)] if i%2==0 else [('candidate',sdk),('prior',old)]):
      bench=d/f'bench-{label}-{i}';proc=sp.Popen([str(x) for x in (*entry(cur),'--resolve',cur,reg,ws,bench)],stdout=sp.DEVNULL,stderr=sp.DEVNULL,env=env);_,st,u=os.wait4(proc.pid,0);proc.returncode=os.waitstatus_to_exitcode(st);assert proc.returncode==0 and tree(bench)==tree(out)
      samples[label].append({'cpu_seconds':u.ru_utime+u.ru_stime,'rss_kib':u.ru_maxrss})
   else:assert tree(old_out)==tree(out)
   rows.append({'roles':n,'lock_bytes':len(lk),'plan_bytes':(out/'plan/build.csp').stat().st_size,'old_accepted':True,'exact_canonical_plan':True,'metadata_only':True})
   print(t,'resolve',n,len(lk),flush=True)
  result={'target':t,'runtime':'matching QEMU-user','profiles':rows,'baseline_tools':{k:h((old/f'cao-workspace-{k}').read_bytes()) for k in ('range','replay','build')},'candidate_tools':{k:h((sdk/f'cao-workspace-{k}').read_bytes()) for k in ('range','replay','build')},'samples':samples,'medians':{k:{f:statistics.median(x[f] for x in v) for f in ('cpu_seconds','rss_kib')} for k,v in samples.items() if v},'path_empty':True}
  if a.managed or a.wide_managed or a.wide_lock_managed:
   profiles=[]
   # 17 automatic roles and 33 roles with explicit ABI owners, both real
   # independently authored Cao source fragments, not a synthetic CMR1.
   for n,explicit in (((243,True),) if a.wide_lock_managed else ((243,False),) if a.wide_managed else ((17,False),(33,True))):
    if explicit:reg,ws,vals,src,order,link=fixture(n,True,True,long_fields=a.wide_lock_managed)
    else:
     # Use new directory from explicit fixture, rewrite the header to one app.
     reg,ws,vals,src,_,link=fixture(n,True,True)
     order=[('app','emit')]+sorted(set(vals)-{('app','emit')})
     ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\temit\n')
    first=d/f'fresh-{n}';run(*entry(sdk),'--fresh',sdk,reg,ws,contract,first);lk=verify_plan(first,src,order)
    if a.wide_lock_managed:assert len(lk)>65536
    provider=b'CMR1'+struct.pack('<I',n-2)+b''.join(struct.pack('<I',len(vals[k]))+vals[k] for k in link[2:])
    cms=b'CMS1'+struct.pack('<I',n-2)+b''.join(struct.pack('<I',len(src[k]))+h(src[k]).encode() for k in link[2:])
    record=(first/'provider.cbl3').read_bytes();assert record==struct.pack('<4sIIIII',b'CBL3',m,3,len(cms),len(abi),len(provider))+b''.join(h(x).encode() for x in (cms,abi,provider))+cms+abi+provider
    expected=struct.pack('<H',n+19);assert run(q,first/'app',data=struct.pack('<HH',9,10))==expected
    run(q,first/'app',data=struct.pack('<HH',65535,1),rc=6)
    # Reviewed replay uses exact prior records, and never alters input.
    before=tree(first);replay=d/f'replay-{n}';run(*entry(sdk),'--replay',sdk,reg,ws,first,replay);assert tree(replay)=={k:v for k,v in before.items() if not k.endswith('.cbl3')}
    assert tree(first)==before
    bad=d/f'bad-{n}'
    for kind in ('omit','reorder','digest'):
     forged=d/f'forged-{n}-{kind}';forged.mkdir();lines=lk.splitlines(keepends=True);indices=[i for i,x in enumerate(lines) if x.startswith(b'use\t')]
     if kind=='omit':del lines[indices[-1]]
     elif kind=='reorder':lines[indices[-1]],lines[indices[-2]]=lines[indices[-2]],lines[indices[-1]]
     else:lines[indices[-1]]=lines[indices[-1]][:-65]+b'0'*64+b'\n'
     (forged/'cao.resolved').write_bytes(b''.join(lines));run(*entry(sdk),'--build-locked',sdk,reg,ws,forged,contract,bad,rc=1);assert not bad.exists()
    assert not list(d.glob('*.cao-replay.*'))
    profiles.append({'roles':n,'one_explicit_app':not explicit,'lock_bytes':len(lk),'cms1_bytes':len(cms),'cmr1_bytes':len(provider),'fresh':True,'reviewed':True,'exact_cms1_cmr1':True,'output_9_10':n+19,'negative_lock_cases':3,'private_cleanup':True})
    print(t,'managed',profiles[-1],flush=True)
   result['managed']=profiles
  return result
specs=[x for x in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)] if not a.target or x[0]==a.target]
with ThreadPoolExecutor(max_workers=len(specs)) as pool: rows=list(pool.map(task,specs))
a.receipt.write_text(json.dumps({'schema':'cao-dependency-lock-v1','targets':rows},indent=2)+'\n')
