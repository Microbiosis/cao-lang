#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Wide native Win64 workspace and ordered use vector, managed builds and rejection."""
import argparse, hashlib, json, os, random, struct, subprocess, tempfile, time
from pathlib import Path
root=Path(__file__).resolve().parents[2]
here=root/'verification/fixtures/win64-coff-provider'
p=argparse.ArgumentParser()
p.add_argument('--sdk',type=Path,default=root)
p.add_argument('--prior',type=Path)
p.add_argument('--receipt',type=Path,required=True)
p.add_argument('--uses',type=int,default=4096)
a=p.parse_args();assert __debug__ and a.uses>=1024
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
with tempfile.TemporaryDirectory(prefix='cao-win-workspace-') as td:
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



 app=new_package('app','1.0.0');pr=new_package('provider','1.0.0')
 approws=[file(app,'fragment','main',src),file(app,'object-source','entry',emitter(rawapp))]
 prows=[file(pr,'object','helper',helper),file(pr,'object-source','state',emitter(state))]
 ae=['require\tprovider\t1.0.0\n','effect\tfragment\tmain\twrite\n','effect\tobject-source\tentry\tpure\n']
 pe=['effect\tobject\thelper\tpure\n','effect\tobject-source\tstate\tpure\n']
 fragments=[]
 for i in range(a.uses-1):
  n='app' if i%2==0 else 'provider';name=f'f-{i:06d}-'+'x'*54
  raw=('草·草艹\n' if i%3 else '曹·操·\n').encode()
  rows,eff,loc=(approws,ae,app) if n=='app' else (prows,pe,pr)
  rows.append(file(loc,'fragment',name,raw));eff.append(f'effect\tfragment\t{name}\tpure\n')
  fragments.append((n,name,raw))
 main=('app','main',src)
 amp=manifest('app','1.0.0',approws);adp=deps(ae);save(app,'app','1.0.0',amp,adp)
 pmp=manifest('provider','1.0.0',prows);pdp=deps(pe);save(pr,'provider','1.0.0',pmp,pdp)
 # Highest compatible candidate has a valid manifest but only one of the
 # requested fragments. Fallback must restore all per-use hashes.
 high=new_package('app','1.1.0','app-high')
 hmp=manifest('app','1.1.0',[file(high,'fragment','main',b'not-the-good-source'),file(high,'fragment',fragments[0][1],b'different')])
 hdp=deps(['require\tprovider\t1.0.0\n','effect\tfragment\tmain\twrite\n',f'effect\tfragment\t{fragments[0][1]}\tpure\n'])
 save(high,'app','1.1.0',hmp,hdp)
 unused=new_package('unused','1.0.0');ump=manifest('unused','1.0.0',[file(unused,'fragment','piece',b' ')])
 save(unused,'unused','1.0.0',ump)
 registry=reg/'cao.registry';registry.write_bytes(('CAO-REGISTRY\t1\n'+''.join(regrows)).encode())
 ws=d/'ws'
 def workspace(uses,require='^1.0.0',repeat_req=1,fmt2=True):
  w=(('CAO-WORKSPACE\t2\nallow\twrite\n' if fmt2 else 'CAO-WORKSPACE\t1\n')+f'require\tapp\t{require}\n'*repeat_req+''.join(f'use\t{n}\tfragment\t{entry}\n' for n,entry,_ in uses)).encode()
  ws.write_bytes(w);return w
 def expected(uses):
  return ('CAO-DEPS-LOCK\t1\nworkspace\t'+sha(ws.read_bytes())+'\n'+pins['app','1.0.0']+pins['provider','1.0.0']+''.join(f'use\t{n}\t1.0.0\tfragment\t{entry}\t{sha(raw)}\n' for n,entry,raw in uses)).encode()
 refusals=0;absent=d/'absent';badsrc=d/'bad-source';badexe=d/'bad.exe'
 def reject(tool,*args,extra=None):
  global refusals
  run(tool,*args,want=1,extra=extra)
  assert not absent.exists() and not badsrc.exists() and not badexe.exists()
  refusals+=1
 # Count boundary (one require plus use lines). Both versions must
 # agree exactly at 128 rows, and only the new one accepts 129.
 for n in (127,128):
  group=fragments[:n-1]+[main];workspace(group,'1.0.0')
  lk=d/f'boundary-{n+1}';run(resolver,'--resolve',reg,ws,lk);assert lk.read_bytes()==expected(group)
  if a.prior:
   old=a.prior.resolve()/'cao-workspace-resolve.exe'
   if n==127:
    oldlk=d/'old128';run(old,'--resolve',reg,ws,oldlk);assert oldlk.read_bytes()==lk.read_bytes()
   else:reject(old,'--resolve',reg,ws,absent)
 # Random order, alternating providers and intentional repeated uses.
 random.Random(100).shuffle(fragments)
 wide=fragments+[fragments[0],fragments[1],fragments[0],main]
 # Neutral fragments precede the terminal ABI call; exact composition
 # order and bytes are checked independently throughout.
 w=workspace(wide,repeat_req=1024);exp=expected(wide);composed_bytes=b''.join(x[2] for x in wide)
 assert len(w)>65536 and len(exp)>65536
 provider=run(dist/'cao-coff-lock-author.exe',data=b'CWA1'+struct.pack('<II',len(composed_bytes),len(abi))+composed_bytes+abi+pack(rawapp,helper,state))
 expected_app=run(dist/'cao-coff-build-stdlib.exe',data=provider)
 reference2=d/'reference2.exe';reference2.write_bytes(expected_app);run(reference2,want=29)
 lock=d/'lock';run(resolver,'--resolve',reg,ws,lock);assert lock.read_bytes()==exp
 run(resolver,'--check',reg,ws,lock)
 composed=d/'composed';run(resolver,'--compose',reg,ws,lock,composed);assert composed.read_bytes()==composed_bytes
 mlock=d/'managed.lock';ml=d/'provider.lock';exe=d/'managed.exe'
 run(managed,'--fresh-managed',reg,ws,aa,mlock,ml,exe)
 assert mlock.read_bytes()==exp and ml.read_bytes()==provider and exe.read_bytes()==expected_app;run(exe,want=29)
 reviewed=d/'reviewed.exe';run(managed,'--reviewed-managed',reg,ws,aa,lock,ml,reviewed);assert reviewed.read_bytes()==expected_app;run(reviewed,want=29)
 replay=d/'replayed.exe';run(managed,'--replay',ml,replay);assert replay.read_bytes()==expected_app;run(replay,want=29)
 if a.prior:reject(old,'--resolve',reg,ws,absent)
 # Workspace format 1, and >1 MiB actual use inputs. Same ordered duplicate
 # uses remain in locks, not a lossy set; compose exact actual bytes.
 many=([fragments[0],fragments[1],fragments[2],fragments[0]]*4096)+[main]
 huge=workspace(many,'1.0.0',fmt2=False);assert len(huge)>1048576
 big=d/'huge-lock';run(resolver,'--resolve',reg,ws,big);assert big.read_bytes()==expected(many);run(resolver,'--check',reg,ws,big)
 bigsrc=d/'huge-source';run(resolver,'--compose',reg,ws,big,bigsrc);assert bigsrc.read_bytes()==b''.join(x[2] for x in many)
 bigbytes=bigsrc.read_bytes()
 bigprov=run(dist/'cao-coff-lock-author.exe',data=b'CWA1'+struct.pack('<II',len(bigbytes),len(abi))+bigbytes+abi+pack(rawapp,helper,state))
 bigapp=run(dist/'cao-coff-build-stdlib.exe',data=bigprov)
 bigmanaged=d/'huge-managed.lock';bigobject=d/'huge-provider.lock';bigexe=d/'huge.exe'
 run(managed,'--fresh-managed',reg,ws,aa,bigmanaged,bigobject,bigexe)
 assert bigmanaged.read_bytes()==big.read_bytes() and bigobject.read_bytes()==bigprov and bigexe.read_bytes()==bigapp;run(bigexe,want=29)
 bigreview=d/'huge-reviewed.exe';run(managed,'--reviewed-managed',reg,ws,aa,big,bigobject,bigreview);assert bigreview.read_bytes()==bigapp;run(bigreview,want=29)
 bigreplay=d/'huge-replay.exe';run(managed,'--replay',bigobject,bigreplay);assert bigreplay.read_bytes()==bigapp;run(bigreplay,want=29)
 if not native:
  limit={'CAO_PE_ALLOC_FAIL_ABOVE':'1100000'}
  reject(resolver,'--resolve',reg,ws,absent,extra=limit)
  reject(managed,'--fresh-managed',reg,ws,aa,absent,badsrc,badexe,extra=limit)
  workspace(fragments[:126]+[main],'1.0.0');run(resolver,'--resolve',reg,ws,d/'small-budget',extra=limit)
 ws.write_bytes(w)
 # Malformed late rows, unknown/unrequired group, missing fragment,
 # altered approval or denied effect, stale workspace and payload.
 for bad in (w[:-1],w+b'\x00\n',w+b'use\tapp\ttool\tmain\n',w+b'use\tapp\tfragment\tmissing\n',w+b'use\tunknown\tfragment\tmain\n',w+b'use\tunused\tfragment\tpiece\n',w+b'require\tapp\t02.0.0\n'):
  ws.write_bytes(bad);reject(resolver,'--resolve',reg,ws,absent);reject(managed,'--fresh-managed',reg,ws,aa,absent,badsrc,badexe)
 ws.write_bytes(w)
 badlock=d/'bad-lock';badlock.write_bytes(exp[:-1]);reject(resolver,'--check',reg,ws,badlock);reject(managed,'--reviewed-managed',reg,ws,aa,badlock,ml,badexe)
 name=next(x[1] for x in reversed(wide) if x[0]=='provider')
 (pr/'cao.deps').write_bytes(pdp.replace(f'effect\tfragment\t{name}\tpure\n'.encode(),f'effect\tfragment\t{name}\tspawn\n'.encode()))
 reject(resolver,'--resolve',reg,ws,absent);reject(managed,'--fresh-managed',reg,ws,aa,absent,badsrc,badexe)
 (pr/'cao.deps').write_bytes(pdp)
 late=pr/'fragments'/(name+'.cao');raw=late.read_bytes();late.write_bytes(raw+b' ')
 reject(resolver,'--check',reg,ws,lock);reject(managed,'--reviewed-managed',reg,ws,aa,lock,ml,badexe)
 late.write_bytes(raw)
 workspace(wide[:-2]+[wide[-1],wide[-2]],repeat_req=1024)
 reject(resolver,'--check',reg,ws,lock);ws.write_bytes(w)
 if not native:
  symlink=d/'workspace-link';symlink.symlink_to(ws)
  reject(resolver,'--resolve',reg,symlink,absent);reject(managed,'--fresh-managed',reg,symlink,aa,absent,badsrc,badexe)
 reject(resolver,'--resolve',reg,ws,lock);reject(managed,'--fresh-managed',reg,ws,aa,mlock,badsrc,badexe)
 assert lock.read_bytes()==mlock.read_bytes()==exp and ml.read_bytes()==provider
 result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'workspace_bytes':len(w),'workspace_require_rows':1024,'use_rows':len(wide),'distinct_fragments':a.uses,'composed_bytes':len(composed_bytes),'lock_bytes':len(exp),'huge_workspace_bytes':len(huge),'huge_use_rows':len(many),'huge_lock_bytes':big.stat().st_size,'huge_composed_bytes':len(bigbytes),'huge_managed_exit':29,'huge_reviewed_replay_exact':True,'lock_sha256':sha(exp),'managed_executable_sha256':sha(exe.read_bytes()),'exit':29,'reviewed_replay_exact':True,'ordered_repeats_and_fallback':True,'prior_boundary_checked':bool(a.prior),'refusals':refusals,'seconds':round(time.monotonic()-start,2)}
 a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(result,flush=True)
