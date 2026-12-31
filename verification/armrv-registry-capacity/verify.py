#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native ARM/RV resolver/replayer capacity with actual installed packages."""
import argparse, hashlib, json, os, shutil, struct, subprocess as sp, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
root=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('baseline',type=Path);p.add_argument('receipt',type=Path);p.add_argument('--target',choices=('arm64','riscv64'));a=p.parse_args()
assert __debug__
h=lambda b:hashlib.sha256(b).hexdigest()
env={'PATH':'/nonexistent'}
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
def task(spec):
 t,isa,tag=spec;q=a.qemu.resolve()/('qemu-'+isa);dist=root/f'native-toolchain/experimental/linux-{t}'
 def run(*cmd,data=b'',rc=0):
  r=sp.run([str(x) for x in cmd],input=data,capture_output=True,env=env,timeout=600)
  assert r.returncode==rc,(cmd,r.returncode,r.stderr[:200])
  if rc:assert not r.stdout
  return r.stdout
 def tree(d):return {str(x.relative_to(d)):x.read_bytes() for x in d.rglob('*') if x.is_file()}
 with tempfile.TemporaryDirectory(prefix='cao-registry-vector-') as td:
  d=Path(td);reg=d/'registry';reg.mkdir();lic=(root/'LICENSE').read_bytes();ws=d/'workspace';contract=d/'abi';contract.write_bytes(abi)
  sdk=d/'sdk';old=d/'old';sdk.mkdir();old.mkdir()
  for s in (sdk,old):
   for k in ('workspace-sdk','workspace-build','workspace-replay','workspace-integrity','workspace-range','prel-link-trio'):shutil.copy2(dist/('cao-'+k),s/('cao-'+k))
   shutil.copy2(root/f'bootstrap/linux-{t}/cao',s/'compiler')
  for k in ('range','replay'):shutil.copy2(a.baseline.resolve()/t/('cao-workspace-'+k),old/('cao-workspace-'+k))
  fix=root/'verification/armrv-trio/fixtures'
  src={role:(fix/f'{tag}-{name}-object.cao').read_bytes() for role,name in (('app','app-direct'),('stdlib','stdlib'),('provider','provider-stdlib'))}
  def package(name,version,rel,fragment,dependencies=()):
   loc=reg/rel;(loc/'fragments').mkdir(parents=True);(loc/'LICENSE').write_bytes(lic);(loc/'fragments/emit.cao').write_bytes(fragment)
   (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\nfile\tfragment\temit\t{h(fragment)}\n')
   if dependencies:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t{y}\n' for x,y in dependencies))
   return f'package\t{name}\t{version}\t{rel}\n'
  base=package('app','1.0.0','app',src['app'],(('stdlib','1.0.0'),('provider','^1.0.0')))
  base+=package('stdlib','1.0.0','stdlib',src['stdlib'])
  # A real provider version is installed for each candidate, with legal unique paths.
  rows=[package('provider',f'1.0.{i}',f'version-{i:04d}-'+'x'*45,src['provider'],(('stdlib','1.0.0'),)) for i in range(1,1023)]
  ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\n'+''.join(f'use\t{k}\tfragment\temit\n' for k in ('app','stdlib','provider')))
  path=reg/'cao.registry'
  def setrows(n):
   # Highest compatible version at final row: cannot pass by only reading a prefix.
   body=('CAO-REGISTRY\t1\n'+base+''.join(rows[:n-2])).encode();path.write_bytes(body);return body
  def entry(s,*args):return(q,s/'cao-workspace-sdk','--runner',q,*args)
  results=[]
  for n in (128,129,1024):
   body=setrows(n);out=d/f'resolved-{n}';run(*entry(sdk,'--resolve',sdk,reg,ws,out))
   lock=(out/'cao.resolved').read_bytes();assert f'package\tprovider\t1.0.{n-2}\t'.encode() in lock
   replay=d/f'reviewed-{n}';run(q,sdk/'cao-workspace-replay','--runner',q,'--locked',sdk/'cao-workspace-integrity',reg,ws,out/'cao.resolved',replay)
   assert tree(replay)==tree(out/'plan')
   prior=d/f'prior-{n}';run(*entry(old,'--resolve',old,reg,ws,prior),rc=int(n>128))
   if n==128:assert tree(prior)==tree(out)
   else:assert not prior.exists()
   results.append({'rows':n,'registry_bytes':len(body),'selected_provider':f'1.0.{n-2}','prior_refused':n>128,'fresh_reviewed_exact':True})
   print(t,results[-1],flush=True)
  assert len(body)>65536
  out=d/'fresh';run(*entry(sdk,'--fresh',sdk,reg,ws,contract,out))
  assert (out/'cao.resolved').read_bytes()==lock
  image=run(q,out/'app',data=struct.pack('<HH',9,10));assert image==struct.pack('<H',42)
  run(q,out/'app',data=struct.pack('<HH',65535,1),rc=6)
  replay=d/'replay';run(*entry(sdk,'--replay',sdk,reg,ws,out,replay))
  assert tree(replay)=={k:v for k,v in tree(out).items() if not k.endswith('.cbl3')}
  bad=d/'bad'
  for k,b in [('duplicate-key',body+rows[0].encode().replace(b'version-0001-',b'other-0001-')),('duplicate-path',body+rows[0].encode().replace(b'1.0.1\t',b'2.0.1\t')),('truncated',body[:-1]),('nul',body+b'\0\n'),('invalid-version',body+rows[0].encode().replace(b'1.0.1\t',b'1.00.1\t').replace(b'version-0001-',b'other-0001-'))]:
   path.write_bytes(b);run(*entry(sdk,'--resolve',sdk,reg,ws,bad),rc=1);assert not bad.exists()
  # Reviewed lock must reject a registry with a duplicate selected path.
  path.write_bytes(body+rows[1021].encode())
  run(*entry(sdk,'--replay',sdk,reg,ws,out,bad),rc=1);assert not bad.exists()
  path.unlink();path.symlink_to(ws);run(*entry(sdk,'--resolve',sdk,reg,ws,bad),rc=1);assert not bad.exists()
  assert not list(d.glob('*.cao-replay.*'))
  return {'target':t,'profiles':results,'native_fresh_replay':True,'output_9_10':42,'app_sha256':h((out/'app').read_bytes()),'negative_cases':7,'cleanup':True,'empty_path':True}
specs=[x for x in [('arm64','aarch64','arm'),('riscv64','riscv64','rv')] if not a.target or x[0]==a.target]
with ThreadPoolExecutor(max_workers=len(specs)) as ex: rows=list(ex.map(task,specs))
a.receipt.write_text(json.dumps({'schema':'cao-native-registry-capacity-v1','targets':rows},indent=2)+'\n')
