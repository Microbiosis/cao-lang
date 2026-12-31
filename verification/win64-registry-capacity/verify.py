#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Wide native Win64 registry with exact ordering, managed builds and rejection."""
import argparse, hashlib, json, os, random, struct, subprocess, tempfile, time
from pathlib import Path
root=Path(__file__).resolve().parents[2]
here=root/'verification/fixtures/win64-coff-provider'
p=argparse.ArgumentParser()
p.add_argument('--sdk',type=Path,default=root)
p.add_argument('--prior',type=Path)
p.add_argument('--receipt',type=Path,required=True)
p.add_argument('--candidates',type=int,default=4096)
a=p.parse_args();assert __debug__ and a.candidates>=1024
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
with tempfile.TemporaryDirectory(prefix='cao-win-registry-') as td:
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

 def app_package(v,folder):
  loc=new_package('app',v,folder)
  mp=manifest('app',v,[file(loc,'fragment','main',src),file(loc,'object-source','entry',emitter(rawapp))])
  dp=deps(['require\tprovider\t1.0.0\n','effect\tfragment\tmain\twrite\n','effect\tobject-source\tentry\tpure\n'])
  save(loc,'app',v,mp,dp)
  return loc
 app=app_package('1.0.0','app-old')
 pr=new_package('provider','1.0.0')
 pm=manifest('provider','1.0.0',[file(pr,'object','helper',helper),file(pr,'object-source','state',emitter(state))])
 pd=deps(['effect\tobject\thelper\tpure\n','effect\tobject-source\tstate\tpure\n'])
 save(pr,'provider','1.0.0',pm,pd)
 registry=reg/'cao.registry';ws=d/'ws'
 w=b'CAO-WORKSPACE\t2\nallow\twrite\nrequire\tapp\t^1.0.0\nuse\tapp\tfragment\tmain\n'
 ws.write_bytes(w)
 def write_registry(rows):
  raw=('CAO-REGISTRY\t1\n'+''.join(rows)).encode();registry.write_bytes(raw);return raw
 def expected(v):
  return ('CAO-DEPS-LOCK\t1\nworkspace\t'+sha(ws.read_bytes())+'\n'+pins['app',v]+pins['provider','1.0.0']+f'use\tapp\t{v}\tfragment\tmain\t{sha(src)}\n').encode()
 # At least 1,024 actual candidate package dirs, mostly versions of one
 # requested package, plus distinct unrelated names and long paths.
 for i in range(a.candidates-5):
  n='app' if i%2==0 else f'unrelated-{i:06d}'
  v=f'1.0.{i+1}' if n=='app' else '1.0.0'
  loc=new_package(n,v,f'p-{i:06d}-'+'x'*80)
  mr=manifest(n,v,[file(loc,'fragment','unused','草·\n'.encode())]);save(loc,n,v,mr)
 # Every lower app version lacks the requested main fragment; the highest
 # compatible valid candidate sits among a late invalid and a prerelease.
 winner=f'1.1.{a.candidates}';new=app_package(winner,'app-winner')
 tied=app_package(winner+'+z','app-tied')
 bad=app_package(f'1.2.{a.candidates}','app-invalid')
 (bad/'cao.package').write_bytes(b'bad\n')
 # prereleases must not qualify for ^1.0.0 (the valid tie must lose by text).
 pre=app_package(f'1.3.{a.candidates}-rc.1','app-pre')
 assert len(regrows)==a.candidates+1
 oldrows=regrows[:128];assert len(oldrows)==128
 # In this subset all incomplete compatible candidates fail until app-old.
 small=write_registry(oldrows)
 first=d/'old-approved';run(resolver,'--resolve',reg,ws,first);assert first.read_bytes()==expected('1.0.0')
 refusals=0;absent=d/'absent';badsrc=d/'bad-source';badexe=d/'bad.exe'
 def reject(tool,*args,extra=None):
  global refusals
  run(tool,*args,want=1,extra=extra)
  assert not absent.exists() and not badsrc.exists() and not badexe.exists()
  refusals+=1
 if a.prior:
  old=a.prior.resolve()/'cao-workspace-resolve.exe'
  oldlock=d/'prior';run(old,'--resolve',reg,ws,oldlock);assert oldlock.read_bytes()==first.read_bytes()
  write_registry(regrows[:129]);reject(old,'--resolve',reg,ws,absent)
  run(resolver,'--resolve',reg,ws,d/'129');assert (d/'129').read_bytes()==first.read_bytes()
 # Isolate the old byte cap at exactly 128 entries using deeply nested,
 # valid unselected paths. Keep both selected package paths unchanged.
 longrows=regrows[:2]+[f'package\tspare-{i:03d}\t1.0.0\t'+('/'.join(['p'+str(i)+'x'*90]*6))+'\n' for i in range(126)]
 wide128=write_registry(longrows);assert len(wide128)>65536
 run(resolver,'--resolve',reg,ws,d/'wide128');assert (d/'wide128').read_bytes()==first.read_bytes()
 if a.prior:reject(old,'--resolve',reg,ws,absent)
 # Randomized registry ordering, highest matching stable version, old
 # approved pin replay, native standalone source and full managed exactness.
 shuffled=regrows.copy();random.Random(2801).shuffle(shuffled)
 raw=write_registry(shuffled);assert len(raw)>65536
 lock=d/'lock';run(resolver,'--resolve',reg,ws,lock);assert lock.read_bytes()==expected(winner)
 run(resolver,'--check',reg,ws,lock);run(resolver,'--check',reg,ws,first)
 composed=d/'composed';run(resolver,'--compose',reg,ws,lock,composed);assert composed.read_bytes()==src
 mlock=d/'managed.lock';ml=d/'provider.lock';exe=d/'managed.exe'
 run(managed,'--fresh-managed',reg,ws,aa,mlock,ml,exe)
 assert mlock.read_bytes()==expected(winner) and ml.read_bytes()==provider and exe.read_bytes()==expected_app
 run(exe,want=29)
 for label,approved in [('new',lock),('old',first)]:
  reviewed=d/(label+'.exe');run(managed,'--reviewed-managed',reg,ws,aa,approved,ml,reviewed);assert reviewed.read_bytes()==expected_app;run(reviewed,want=29)
 replay=d/'replayed.exe';run(managed,'--replay',ml,replay);assert replay.read_bytes()==expected_app;run(replay,want=29)
 # The sorted range must still allow exact prerelease/build selections.
 for label,v in [('pre',f'1.3.{a.candidates}-rc.1'),('build',winner+'+z')]:
  ws.write_bytes(w.replace(b'^1.0.0',v.encode()));lk=d/(label+'.lock');run(resolver,'--resolve',reg,ws,lk);assert lk.read_bytes()==expected(v)
 ws.write_bytes(w)
 run(resolver,'--resolve',reg,ws,lock,want=1);assert lock.read_bytes()==expected(winner)
 # All rows validated even if irrelevant and late: exact identity/path,
 # malformed columns, unsafe paths, corrupt version, missing final LF.
 duplicate_id=shuffled[0].strip().split('\t');duplicate_id[-1]='unused-duplicate-identity'
 duplicate_path=['package','other-duplicate','1.0.0',shuffled[0].strip().split('\t')[-1]]
 for tail in ('\t'.join(duplicate_id)+'\n','\t'.join(duplicate_path)+'\n','package\tbad-name\t1.0.0\t../unsafe\n','package\tbad-name\t01.0.0\tother\n','package\tbad-name\t1.0.0+'+'z'*65+'\tother\n','package\tbad-name\t1.0.0\t'+'x'*129+'\n','package\tbad-name\t1.0.0\tbad\textra\n','\x00\n'):
  registry.write_bytes(raw+tail.encode());reject(resolver,'--resolve',reg,ws,absent);reject(managed,'--fresh-managed',reg,ws,aa,absent,badsrc,badexe)
 registry.write_bytes(raw[:-1]);reject(resolver,'--resolve',reg,ws,absent)
 registry.write_bytes(raw)
 if not native:
  registry.rename(reg/'safe-registry');registry.symlink_to(reg/'safe-registry')
  reject(resolver,'--resolve',reg,ws,absent);registry.unlink();(reg/'safe-registry').rename(registry)
  # Select a threshold just above State and below the wide snapshot cap.
  # Large registry with long paths forces >1MiB buffer even though only two
  # packages selected; 128-row fixture still fits under same threshold.
  longwide=write_registry(regrows[:2]+[f'package\tlong-{i:04d}\t1.0.0\t'+('/'.join(['p'+str(i)+'z'*100]*6))+'\n' for i in range(2048)])
  assert len(longwide)>1048576
  run(resolver,'--resolve',reg,ws,d/'large-registry');assert (d/'large-registry').read_bytes()==first.read_bytes()
  limit={'CAO_PE_ALLOC_FAIL_ABOVE':'900000'}
  reject(resolver,'--resolve',reg,ws,absent,extra=limit)
  reject(managed,'--fresh-managed',reg,ws,aa,absent,badsrc,badexe,extra=limit)
  write_registry(oldrows);run(resolver,'--resolve',reg,ws,d/'small-budget',extra=limit)
  registry.write_bytes(raw)
 result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'registry_candidates':len(shuffled),'actual_package_directories':len(regrows),'registry_bytes':len(raw),'wide_128_bytes':len(wide128),'selected_packages':2,'winner':winner,'lock_bytes':len(expected(winner)),'lock_sha256':sha(expected(winner)),'managed_executable_sha256':sha(exe.read_bytes()),'exit':29,'reviewed_replay_exact':True,'prior_boundary_checked':bool(a.prior),'refusals':refusals,'seconds':round(time.monotonic()-start,2)}
 a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(result,flush=True)
