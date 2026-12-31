#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Wide native Win64 package manifests/effects with real managed COFF builds."""
import argparse, hashlib, json, os, struct, subprocess, tempfile, time
from pathlib import Path
root=Path(__file__).resolve().parents[2]
here=root/'verification/fixtures/win64-coff-provider'
p=argparse.ArgumentParser()
p.add_argument('--sdk',type=Path,default=root)
p.add_argument('--prior',type=Path)
p.add_argument('--receipt',type=Path,required=True)
p.add_argument('--entries',type=int,default=4096)
a=p.parse_args();assert __debug__ and a.entries>=1024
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
with tempfile.TemporaryDirectory(prefix='cao-win-metadata-') as td:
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
  folder=folder or n;loc=reg/folder;loc.mkdir()
  (loc/'LICENSE').write_bytes(lic)
  for sub in ('fragments','tools','examples','objects'):(loc/sub).mkdir()
  regrows.append(f'package\t{n}\t{v}\t{folder}\n')
  return loc
 def manifest(n,v,rows):return (f'CAO-PACKAGE\t1\npackage\t{n}\t{v}\nlicense\t{sha(lic)}\n'+''.join(rows)).encode()
 def deps(rows):return ('CAO-DEPS\t2\n'+''.join(rows)).encode()
 def save(loc,n,v,mp,dp=None):
  (loc/'cao.package').write_bytes(mp)
  if dp is not None:(loc/'cao.deps').write_bytes(dp)
  pins[n]=f'package\t{n}\t{v}\t{sha(mp)}\t{sha(dp) if dp is not None else "-"}\n'
 def file(loc,kind,name,raw):
  folder,ext={'fragment':('fragments','.cao'),'tool':('tools','.cao'),'example':('examples','.cao'),'object':('objects','.obj'),'object-source':('objects','.cao')}[kind]
  (loc/folder/(name+ext)).write_bytes(raw)
  return f'file\t{kind}\t{name}\t{sha(raw)}\n'
 app=new_package('app','1.0.0');pr=new_package('provider','1.0.0')
 srcrow=file(app,'fragment','main',src)
 providerrows=[file(pr,'object','helper',helper),file(pr,'object-source','state',emitter(state))]
 appobj=file(app,'object-source','entry',emitter(rawapp))
 data='草·\n'.encode();rows=[];effects=[]
 names=[f'f{i:06d}-'+'x'*54 for i in range(a.entries)]
 for i,n in enumerate(names):
  k=('fragment','tool','example')[i%3]
  rows.append(file(app,k,n,data));effects.append(f'effect\t{k}\t{n}\tpure\n')
 # Same names for different file kinds remain distinct.
 rows.append(file(app,'tool',names[0],data));effects.append(f'effect\ttool\t{names[0]}\tpure\n')
 # Distinct actual dependency packages, 129 requirements spread over them;
 # total selected graph is inside its independently retained 48-package cap.
 dn=[f'dep-{i:03d}' for i in range(32)]
 for n in dn:
  loc=new_package(n,'1.0.0');mr=manifest(n,'1.0.0',[file(loc,'fragment','unused',data)])
  save(loc,n,'1.0.0',mr)
 requirements=[f'require\t{dn[i%32]}\t1.0.0\n' for i in range(128)]+['require\tprovider\t1.0.0\n']
 pmanifest=manifest('provider','1.0.0',providerrows);pdeps=deps(['effect\tobject\thelper\tpure\n','effect\tobject-source\tstate\tpure\n'])
 save(pr,'provider','1.0.0',pmanifest,pdeps)
 mp=manifest('app','1.0.0',rows+[srcrow,appobj])
 dp=deps(requirements+effects+['effect\tfragment\tmain\twrite\n','effect\tobject-source\tentry\tpure\n'])
 save(app,'app','1.0.0',mp,dp)
 registry=reg/'cao.registry';registry.write_bytes(('CAO-REGISTRY\t1\n'+''.join(regrows)).encode())
 ws=d/'ws';w=b'CAO-WORKSPACE\t2\nallow\twrite\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n';ws.write_bytes(w)
 expected=('CAO-DEPS-LOCK\t1\nworkspace\t'+sha(w)+'\n'+''.join(pins[n] for n in sorted(pins))+f'use\tapp\t1.0.0\tfragment\tmain\t{sha(src)}\n').encode()
 assert len(mp)>65536 and len(dp)>65536
 lock=d/'lock';run(resolver,'--resolve',reg,ws,lock);assert lock.read_bytes()==expected
 run(resolver,'--check',reg,ws,lock)
 composed=d/'composed.cao';run(resolver,'--compose',reg,ws,lock,composed);assert composed.read_bytes()==src
 mlock=d/'managed.lock';ml=d/'provider.lock';exe=d/'managed.exe'
 run(managed,'--fresh-managed',reg,ws,aa,mlock,ml,exe)
 assert mlock.read_bytes()==expected and ml.read_bytes()==provider and exe.read_bytes()==expected_app
 run(exe,want=29)
 reviewed=d/'reviewed.exe';run(managed,'--reviewed-managed',reg,ws,aa,lock,ml,reviewed);assert reviewed.read_bytes()==expected_app;run(reviewed,want=29)
 replay=d/'replayed.exe';run(managed,'--replay',ml,replay);assert replay.read_bytes()==expected_app;run(replay,want=29)
 print('wide managed',len(rows)+2,len(requirements),len(mp),len(dp),'output 29',flush=True)
 refusals=0;absent=d/'absent';badsrc=d/'bad-source';badexe=d/'bad.exe'
 def reject(tool,*args,extra=None):
  global refusals
  run(tool,*args,want=1,extra=extra)
  assert not absent.exists() and not badsrc.exists() and not badexe.exists()
  refusals+=1
 def corrupt(m,dep):
  (app/'cao.package').write_bytes(m);(app/'cao.deps').write_bytes(dep)
  reject(resolver,'--resolve',reg,ws,absent)
  reject(managed,'--fresh-managed',reg,ws,aa,absent,badsrc,badexe)
 # Late duplicate, malformed/truncated, unknown effect, cross-kind object
 # namespace duplicate and missing/forbidden object effects.
 duplicate_obj=file(app,'object','entry',rawapp)
 for m,dep in ((mp+rows[-1].encode(),dp),(mp+duplicate_obj.encode(),dp),(mp+b'\x00\n',dp),(mp[:-1],dp),
               (mp,dp+effects[-1].encode()),(mp,dp+b'effect\tfragment\tunknown\tpure\n'),(mp,dp[:-1]),
               (mp,dp.replace(b'effect\tobject-source\tentry\tpure\n',b'effect\tobject\tentry\tpure\n')),
               (mp,dp.replace(b'effect\tobject-source\tentry\tpure\n',b'')),
               (mp,dp.replace(b'effect\tobject-source\tentry\tpure\n',b'effect\tobject-source\tentry\tspawn\n'))):corrupt(m,dep)
 (app/'cao.package').write_bytes(mp);(app/'cao.deps').write_bytes(dp)
 late=app/'tools'/(names[0]+'.cao');late.write_bytes(data+b' ')
 reject(resolver,'--check',reg,ws,lock);reject(managed,'--reviewed-managed',reg,ws,aa,lock,ml,badexe)
 late.write_bytes(data)
 reject(resolver,'--resolve',reg,ws,lock)
 reject(managed,'--fresh-managed',reg,ws,aa,mlock,badsrc,badexe)
 assert lock.read_bytes()==mlock.read_bytes()==expected and ml.read_bytes()==provider
 if not native:
  # Existing harness supports failing an allocation above a threshold.
  # The threshold is chosen above fixed State size but below the wide entry
  # index/snapshot allocation, and must not publish a subset.
  if len(mp)>524287:
   reject(resolver,'--resolve',reg,ws,absent,extra={'CAO_PE_ALLOC_FAIL_ABOVE':str(900000)})
   reject(managed,'--fresh-managed',reg,ws,aa,absent,badsrc,badexe,extra={'CAO_PE_ALLOC_FAIL_ABOVE':str(900000)})
  # Symlink cannot be treated as an optional missing dependency.
  depfile=app/'cao.deps';depfile.rename(app/'real.deps');depfile.symlink_to(app/'real.deps')
  reject(resolver,'--resolve',reg,ws,absent);depfile.unlink();(app/'real.deps').rename(depfile)
 if a.prior:
  old=a.prior.resolve()/'cao-workspace-resolve.exe'
  reject(old,'--resolve',reg,ws,absent)
  # 128 exactly (including selected main and object). Prior and new output
  # equivalent bytes at the old limit, without unsupported large deps.
  smallm=manifest('app','1.0.0',rows[:126]+[srcrow,appobj])
  smalld=deps(['require\tprovider\t1.0.0\n','effect\tfragment\tmain\twrite\n','effect\tobject-source\tentry\tpure\n'])
  (app/'cao.package').write_bytes(smallm);(app/'cao.deps').write_bytes(smalld)
  oldlock=d/'old';newlock=d/'new';run(old,'--resolve',reg,ws,oldlock);run(resolver,'--resolve',reg,ws,newlock);assert oldlock.read_bytes()==newlock.read_bytes()
  if not native:run(resolver,'--resolve',reg,ws,d/'small-budget',extra={'CAO_PE_ALLOC_FAIL_ABOVE':str(900000)})
  (app/'cao.package').write_bytes(manifest('app','1.0.0',rows[:127]+[srcrow,appobj]))
  reject(old,'--resolve',reg,ws,absent)
  run(resolver,'--resolve',reg,ws,d/'above-old')
  (app/'cao.package').write_bytes(mp);(app/'cao.deps').write_bytes(dp)
 # New highest candidate with invalid late metadata must roll back to wide
 # older candidate, preserving exact original use and dependency hashes.
 newer=new_package('app','1.1.0','app-new');newmp=manifest('app','1.1.0',[file(newer,'fragment','main',b'bad')])
 (newer/'cao.package').write_bytes(newmp+b'bad\n')
 registry.write_bytes(('CAO-REGISTRY\t1\n'+''.join(regrows)).encode())
 changed=w.replace(b'require\tapp\t1.0.0',b'require\tapp\t^1.0.0');ws.write_bytes(changed)
 fallback=d/'fallback';run(resolver,'--resolve',reg,ws,fallback)
 assert fallback.read_bytes()==expected.replace(sha(w).encode(),sha(changed).encode())
 result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'file_entries':len(rows)+2,'effect_entries':len(effects)+2,'requirements':len(requirements),'actual_packages':len(pins),'manifest_bytes':len(mp),'deps_bytes':len(dp),'lock_bytes':len(expected),'lock_sha256':sha(expected),'managed_executable_sha256':sha(exe.read_bytes()),'exit':29,'reviewed_replay_exact':True,'backtrack_exact':True,'prior_boundary_checked':bool(a.prior),'refusals':refusals,'seconds':round(time.monotonic()-start,2)}
 a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(result,flush=True)
