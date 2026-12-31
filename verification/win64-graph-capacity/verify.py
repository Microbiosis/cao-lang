#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Wide native Win64 dependency graph and lock, managed builds and rejection."""
import argparse, hashlib, json, os, random, struct, subprocess, tempfile, time
from pathlib import Path
root=Path(__file__).resolve().parents[2]
here=root/'verification/fixtures/win64-coff-provider'
p=argparse.ArgumentParser()
p.add_argument('--sdk',type=Path,default=root)
p.add_argument('--prior',type=Path)
p.add_argument('--receipt',type=Path,required=True)
p.add_argument('--packages',type=int,default=4096)
a=p.parse_args();assert __debug__ and a.packages>=1024
dist=a.sdk.resolve()/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
 for k in ('SystemRoot','WINDIR','TEMP','TMP'):
  if k in os.environ:env[k]=os.environ[k]
def sha(b):return hashlib.sha256(b).hexdigest()
def emitter(raw):
 current=0;lines=[]
 for b in raw:
  d=(b-current+128)%256-128;q,r=divmod(abs(d),16);t,u=divmod(r,10)
  ops=('曹草','曹·','草·') if d>=0 else ('操草','操·','草艹')
  lines.append(ops[0]*q+ops[1]*t+ops[2]*u+'·艹');current=b
 return ('\n'.join(lines)+'\n').encode()
start=time.monotonic()
with tempfile.TemporaryDirectory(prefix='cao-win-graph-') as td:
 d=Path(td);runner=[]
 if not native:
  h=d/'harness';subprocess.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
 def run(exe,*args,data=b'',want=0,extra=None):
  cmd=[*runner,exe,*args];e=env if extra is None else {**env,**extra}
  if native:
   with tempfile.TemporaryFile() as stream:
    stream.write(data);stream.seek(0)
    q=subprocess.run(cmd,stdin=stream,env=e,capture_output=True,timeout=180)
  else:q=subprocess.run(cmd,input=data,env=e,capture_output=True,timeout=180)
  assert q.returncode==want,(cmd[:8],q.returncode,q.stderr[:1000])
  return q.stdout
 resolver=dist/'cao-workspace-resolve.exe';managed=dist/'cao-workspace-build.exe'
 reg=d/'registry';reg.mkdir();lic=b'fixture license\n';src=(here/'stdlib-small.cao').read_bytes().replace(b'\r\n',b'\n')
 abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
 aa=d/'abi';aa.write_bytes(abi)
 rawapp,helper,state=[(here/'addrsig-objects'/(k+'.obj')).read_bytes() for k in ('app','helper','state')]
 pack=lambda *x:b'CMX1'+struct.pack('<I',len(x))+b''.join(struct.pack('<I',len(y))+y for y in x)
 request=b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+pack(rawapp,helper,state)
 provider=run(dist/'cao-coff-lock-author.exe',data=request)
 expected_app=run(dist/'cao-coff-build-stdlib.exe',data=provider)
 reference=d/'reference.exe';reference.write_bytes(expected_app);run(reference,want=29)
 pins={};regrows=[]
 def new_package(n,v,folder=None):
  folder=folder or n;loc=reg/folder;loc.mkdir(parents=True)
  (loc/'LICENSE').write_bytes(lic)
  for sub in ('fragments','tools','examples','objects'):(loc/sub).mkdir()
  regrows.append(f'package\t{n}\t{v}\t{folder}\n')
  return loc
 def manifest(n,v,rows):return (f'CAO-PACKAGE\t1\npackage\t{n}\t{v}\nlicense\t{sha(lic)}\n'+''.join(rows)).encode()
 def deps(rows):return ('CAO-DEPS\t2\n'+''.join(rows)).encode()
 def save(loc,n,v,mp,dp=None):
  (loc/'cao.package').write_bytes(mp)
  if dp is not None:(loc/'cao.deps').write_bytes(dp)
  pins[n,v]=f'package\t{n}\t{v}\t{sha(mp)}\t{sha(dp) if dp is not None else "-"}\n'
 def file(loc,kind,name,raw):
  folder,ext={'fragment':('fragments','.cao'),'tool':('tools','.cao'),'example':('examples','.cao'),'object':('objects','.obj'),'object-source':('objects','.cao')}[kind]
  (loc/folder/(name+ext)).write_bytes(raw)
  return f'file\t{kind}\t{name}\t{sha(raw)}\n'


 def app_package(v,folder,req):
  loc=new_package('app',v,folder)
  mp=manifest('app',v,[file(loc,'fragment','main',src),file(loc,'object-source','entry',emitter(rawapp))])
  dp=deps(req+['effect\tfragment\tmain\twrite\n','effect\tobject-source\tentry\tpure\n'])
  save(loc,'app',v,mp,dp)
  return loc,mp,dp
 pr=new_package('provider','1.0.0')
 pm=manifest('provider','1.0.0',[file(pr,'object','helper',helper),file(pr,'object-source','state',emitter(state))])
 pd=deps(['effect\tobject\thelper\tpure\n','effect\tobject-source\tstate\tpure\n'])
 save(pr,'provider','1.0.0',pm,pd)
 names=[f'dep-{i:06d}' for i in range(a.packages-2)];locs=[];mps=[];dps=[]
 for i,n in enumerate(names):
  loc=new_package(n,'1.0.0');mp=manifest(n,'1.0.0',[file(loc,'fragment','unused','草·\n'.encode())])
  dp=deps([f'require\t{names[i+1]}\t1.0.0\n']*3) if i+1<len(names) else None
  save(loc,n,'1.0.0',mp,dp);locs.append(loc);mps.append(mp);dps.append(dp)
 rootreq=[f'require\t{names[0]}\t1.0.0\n','require\tprovider\t1.0.0\n']
 app,amp,adp=app_package('1.0.0','app-old',rootreq)
 newer,nmp,ndp=app_package('1.1.0','app-high',rootreq+['require\tz-conflict\t1.0.0\n'])
 conflict=new_package('z-conflict','1.0.0');cm=manifest('z-conflict','1.0.0',[file(conflict,'fragment','unused','草·\n'.encode())])
 save(conflict,'z-conflict','1.0.0',cm,deps(['require\tapp\t1.0.0\n']))
 registry=reg/'cao.registry';random.Random(1901).shuffle(regrows);registry.write_bytes(('CAO-REGISTRY\t1\n'+''.join(regrows)).encode())
 ws=d/'ws';w=b'CAO-WORKSPACE\t2\nallow\twrite\nrequire\tapp\t^1.0.0\nuse\tapp\tfragment\tmain\n'
 ws.write_bytes(w)
 def expected(subset):
  return ('CAO-DEPS-LOCK\t1\nworkspace\t'+sha(ws.read_bytes())+'\n'+''.join(pins[n,'1.0.0'] for n in sorted(subset))+f'use\tapp\t1.0.0\tfragment\tmain\t{sha(src)}\n').encode()
 def set_deps(loc,n,mp,dp):
  if dp is None:
   (loc/'cao.deps').unlink(missing_ok=True)
  save(loc,n,'1.0.0',mp,dp)
 refusals=0;absent=d/'absent';badsrc=d/'bad-source';badexe=d/'bad.exe'
 def reject(tool,*args,extra=None):
  global refusals
  run(tool,*args,want=1,extra=extra)
  assert not absent.exists() and not badsrc.exists() and not badexe.exists()
  refusals+=1
 # Separate selected graph boundary and requirement-count boundary on the
 # old resolver, even with its now-dynamic registry.
 exact=w.replace(b'^1.0.0',b'1.0.0');ws.write_bytes(exact)
 for n in (46,47):
  i=n-1;set_deps(locs[i],names[i],mps[i],None)
  lk=d/f'boundary-{n}';run(resolver,'--resolve',reg,ws,lk)
  assert lk.read_bytes()==expected(['app','provider']+names[:n])
  if a.prior:
   old=a.prior.resolve()/'cao-workspace-resolve.exe'
   if n==46:
    oldlock=d/'old48';run(old,'--resolve',reg,ws,oldlock);assert oldlock.read_bytes()==lk.read_bytes()
   else:reject(old,'--resolve',reg,ws,absent)
  set_deps(locs[i],names[i],mps[i],dps[i])
 for n in (2047,2048):
  rdp=deps(['require\tprovider\t1.0.0\n']*n+['effect\tfragment\tmain\twrite\n','effect\tobject-source\tentry\tpure\n'])
  set_deps(app,'app',amp,rdp)
  lk=d/f'requirements-{n+1}';run(resolver,'--resolve',reg,ws,lk);assert lk.read_bytes()==expected(['app','provider'])
  if a.prior:
   if n==2047:
    oldlock=d/'old2048';run(old,'--resolve',reg,ws,oldlock);assert oldlock.read_bytes()==lk.read_bytes()
   else:reject(old,'--resolve',reg,ws,absent)
 set_deps(app,'app',amp,adp)
 # Full deep chain with parallel edges, conflict at last lexical node of
 # higher version, rollback across >512 successful selections, then old
 # stable version resolves with exact complete graph.
 ws.write_bytes(w);exp=expected(['app','provider']+names);assert len(exp)>65536
 lock=d/'lock';run(resolver,'--resolve',reg,ws,lock);assert lock.read_bytes()==exp
 run(resolver,'--check',reg,ws,lock)
 composed=d/'composed';run(resolver,'--compose',reg,ws,lock,composed);assert composed.read_bytes()==src
 mlock=d/'managed.lock';ml=d/'provider.lock';exe=d/'managed.exe'
 run(managed,'--fresh-managed',reg,ws,aa,mlock,ml,exe)
 assert mlock.read_bytes()==exp and ml.read_bytes()==provider and exe.read_bytes()==expected_app;run(exe,want=29)
 reviewed=d/'reviewed.exe';run(managed,'--reviewed-managed',reg,ws,aa,lock,ml,reviewed);assert reviewed.read_bytes()==expected_app;run(reviewed,want=29)
 replay=d/'replayed.exe';run(managed,'--replay',ml,replay);assert replay.read_bytes()==expected_app;run(replay,want=29)
 # Both approved and fresh paths reject cycles, missing late dependencies,
 # altered package metadata and malformed approval bytes. No partial output.
 tail=locs[-1];tailm=mps[-1]
 for bad in (deps([f'require\t{names[0]}\t1.0.0\n']),deps(['require\tmissing-late\t1.0.0\n']),deps(['require\tprovider\t2.0.0\n'])):
  (tail/'cao.deps').write_bytes(bad)
  reject(resolver,'--resolve',reg,ws,absent);reject(resolver,'--check',reg,ws,lock)
  reject(managed,'--fresh-managed',reg,ws,aa,absent,badsrc,badexe)
  reject(managed,'--reviewed-managed',reg,ws,aa,lock,ml,badexe)
 (tail/'cao.deps').unlink()
 lines=exp.splitlines(keepends=True);badlock=d/'bad-lock'
 for bad in (exp[:-1],exp+lines[-2],b''.join(lines[:2]+[lines[2]]+lines[2:]),b''.join(lines[:-2]+lines[-1:]+lines[-2:-1]),exp.replace(b'use\tapp',b'use\tbad')):
  badlock.write_bytes(bad);reject(resolver,'--check',reg,ws,badlock);reject(managed,'--reviewed-managed',reg,ws,aa,badlock,ml,badexe)
 reject(resolver,'--resolve',reg,ws,lock)
 reject(managed,'--fresh-managed',reg,ws,aa,mlock,badsrc,badexe)
 assert lock.read_bytes()==mlock.read_bytes()==exp and ml.read_bytes()==provider
 if not native:
  # Force actual graph-vector allocation to fail, while independently
  # keeping an ordinary 48-package graph viable at the same threshold.
  limit={'CAO_PE_ALLOC_FAIL_ABOVE':'300000'}
  reject(resolver,'--resolve',reg,ws,absent,extra=limit)
  reject(managed,'--fresh-managed',reg,ws,aa,absent,badsrc,badexe,extra=limit)
  ws.write_bytes(exact);i=45;set_deps(locs[i],names[i],mps[i],None)
  run(resolver,'--resolve',reg,ws,d/'small-budget',extra=limit)
  set_deps(locs[i],names[i],mps[i],dps[i]);ws.write_bytes(w)
 # Failure-work budget is independent from a successful graph's size.
 # 512 invalid candidates can be bypassed; the 513th fails closed.
 prior_registry=registry.read_bytes()
 base_rows=[r for r in regrows if r.startswith('package\tapp\t1.0.0\t') or r.startswith('package\tprovider\t1.0.0\t')]
 set_deps(app,'app',amp,deps(['require\tprovider\t1.0.0\n','effect\tfragment\tmain\twrite\n','effect\tobject-source\tentry\tpure\n']))
 for failures in (512,513):
  rows=base_rows+[f'package\tapp\t1.2.{i}\tmissing-{i}\n' for i in range(failures)]
  registry.write_bytes(('CAO-REGISTRY\t1\n'+''.join(rows)).encode())
  if failures==512:
   budgetlock=d/'512-failures';run(resolver,'--resolve',reg,ws,budgetlock);assert budgetlock.read_bytes()==expected(['app','provider'])
  else:reject(resolver,'--resolve',reg,ws,absent)
 set_deps(app,'app',amp,adp);registry.write_bytes(prior_registry)
 if not native:
  symlink=d/'approval-link';symlink.symlink_to(lock)
  reject(resolver,'--check',reg,ws,symlink)
  reject(managed,'--reviewed-managed',reg,ws,aa,symlink,ml,badexe)
 result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'selected_packages':a.packages,'active_requirements':1+len(rootreq)+3*(len(names)-1),'lock_bytes':len(exp),'lock_sha256':sha(exp),'managed_executable_sha256':sha(exe.read_bytes()),'exit':29,'reviewed_replay_exact':True,'deep_conflict_backtrack':True,'failed_branch_budget_checked':True,'prior_boundary_checked':bool(a.prior),'refusals':refusals,'seconds':round(time.monotonic()-start,2)}
 a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(result,flush=True)
