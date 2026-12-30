#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Real public native/caolib builds of a provider with resolved and late imports."""
import argparse,contextlib,hashlib,importlib.util,json,re,shutil,struct,subprocess as sp,sys,tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'verification/armrv-dynamic-tables'))
from fixtures import assemble,fix
spec=importlib.util.spec_from_file_location('ar_fixtures',root/'verification/armrv-wide-object/fixtures.py');ar=importlib.util.module_from_spec(spec);spec.loader.exec_module(ar)
sys.path.insert(0,str(root/'verification/armrv-wide-cmr1'))
from emit import source
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--clang',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--target',choices=('arm64','riscv64'));p.add_argument('--resume',type=Path);a=p.parse_args();assert __debug__
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';env={'PATH':'/nonexistent'};h=lambda b:hashlib.sha256(b).hexdigest()
def task(spec):
 t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);old=a.baseline.resolve()/f'{t}-trio';tool=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio'
 with (contextlib.nullcontext(str(a.resume.resolve())) if a.resume else tempfile.TemporaryDirectory(prefix='cao-archive-demand-managed-')) as td:
  d=Path(td);app=(fix/f'{tag}-app-direct.o').read_bytes();flags=[] if isa=='aarch64' else ['-march=rv64im','-mabi=lp64']
  n=64;std=assemble(a.clang,d,isa,'stdlib-wide',n)
  def asm(name,txt):
   s=d/(name+'.S');o=d/(name+'.o');s.write_text(txt);sp.run([a.clang,f'--target={isa}-linux-gnu',*flags,'-c',s,'-o',o],check=True,capture_output=True);return o.read_bytes()
  def leaf(name,k):
   start='' if isa=='aarch64' else '.option norvc\n.option norelax\n'
   ins=f'add w0,w0,#{k}' if isa=='aarch64' else f'addi a0,a0,{k}'
   return asm(name,start+f'.text\n.p2align 2\n.globl {name}\n.type {name},%function\n{name}:\n{ins}\nret\n.size {name},.-{name}\n')
  text=(fix/'provider-wide.S').read_text();text=re.sub(r'^\.irp n,.*$','.irp n,'+','.join(map(str,range(n))),text,flags=re.M)
  text=text.replace('#define CAO_WIDE_COUNT 48','#define CAO_WIDE_COUNT '+str(n)).replace('.endr\n','.endr\n'+('bl ' if isa=='aarch64' else 'jal ra,')+'wanted1\n')
  provider=asm('provider-demand',text);dead=leaf('unused1',9);wanted=leaf('wanted1',3)
  head=ar.archive([dead]);record=head[8:];tail=ar.archive([wanted])[8:];raw=head+record*63+tail
  # One actual Cao loop emits the 63 remaining byte-identical members.
  body=source(record).decode().strip()
  src=(source(head).decode().strip()+'··'+'曹草'*3+'草·'*15+'？草艹草··'+body+'艹艹草艹？？'+'··'+source(tail).decode().strip()+'\n').encode()
  assert raw.startswith(b"!<arch>\n")
  bundle=ar.pack([provider,raw]);composite=(source(bundle[:-len(raw)]).decode().strip()+'··'+src.decode()).encode()
  def run(exe,*args,data=b'',rc=0):
   x=sp.run([q,exe,*args],input=data,capture_output=True,env=env,timeout=2400)
   assert x.returncode==rc,(t,exe,args,x.returncode,rc,x.stderr[:250])
   if rc:assert not x.stdout
   return x.stdout
  def author(exe,role,obj,sc):
   parts=(sc,abi,obj);req=struct.pack('<4sIII',b'CBI3',*map(len,parts))+b''.join(parts)
   got=run(exe,'--author-'+('app','stdlib','provider')[role-1],data=req)
   assert got==struct.pack('<4sIIIII',b'CBL3',m,role,*map(len,parts))+b''.join(h(x).encode() for x in parts)+b''.join(parts)
   return got
  sources=[source(app),source(std),composite];objs=[app,std,bundle]
  frames=[author(tool,i+1,o,s) for i,(o,s) in enumerate(zip(objs,sources))]
  assert frames==[author(old,i+1,o,s) for i,(o,s) in enumerate(zip(objs,sources))]
  ref=run(old,data=b''.join(frames));assert run(tool,data=b''.join(frames))==ref
  dist=tool.parent;sdk=d/'sdk';sdk.mkdir(exist_ok=True);reg=d/'registry';reg.mkdir(exist_ok=True)
  for name in ('cao-workspace-sdk','cao-workspace-build','cao-workspace-replay','cao-workspace-integrity','cao-workspace-range','cao-prel-link-trio'):
   shutil.copy2(dist/name,sdk/name)
  shutil.copy2(root/f'bootstrap/linux-{t}/cao',sdk/'compiler')
  def pkg(name,raw,dep=(),fragment='obj-emit'):
   loc=reg/name;(loc/'fragments').mkdir(parents=True,exist_ok=True);lic=(root/'LICENSE').read_bytes();(loc/'LICENSE').write_bytes(lic)
   (loc/'fragments'/f'{fragment}.cao').write_bytes(raw)
   (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\t{fragment}\t{h(raw)}\n')
   if dep:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t1.0.0\n' for x in dep))
  pkg('app',sources[0],('stdlib','provider'),'app');pkg('stdlib',sources[1]);pkg('provider',source(provider),('archive',));pkg('archive',src)
  (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{x}\t1.0.0\t{x}\n' for x in ('app','stdlib','provider','archive')))
  ws=d/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tapp\n');contract=d/'abi';contract.write_bytes(abi)
  entry=sdk/'cao-workspace-sdk';out=d/'fresh'
  if not out.exists():run(entry,'--runner',q,'--fresh',sdk,reg,ws,contract,out)
  assert (out/'app').read_bytes()==ref;assert run(out/'app',data=struct.pack('<HH',9,10))==struct.pack('<H',86)
  rec=(out/'provider.cbl3').read_bytes();sl,al,ol=struct.unpack_from('<III',rec,12);assert rec[216+sl+al:]==bundle and rec[216:220]==b'CMS1'
  replay=d/'replay'
  if not replay.exists():run(entry,'--runner',q,'--replay',sdk,reg,ws,out,replay)
  assert (replay/'app').read_bytes()==ref and (out/'provider.cbl3').read_bytes()==rec
  (reg/'archive/fragments/obj-emit.cao').write_bytes(src+b'\n');reject=d/'reject';run(entry,'--runner',q,'--replay',sdk,reg,ws,out,reject,rc=1);assert not reject.exists()
  (reg/'archive/fragments/obj-emit.cao').write_bytes(src)
  print(t,'native auto fresh and reviewed exact',flush=True)
  provider_dir=reg/'provider';(provider_dir/'fragments/bundle.cao').write_bytes(composite);manifest=provider_dir/'cao.package';contents=manifest.read_text();at=contents.index('file\tfragment');manifest.write_text(contents[:at]+f'file\tfragment\tbundle\t{h(composite)}\n'+contents[at:])
  explicit=d/'explicit';explicit.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tapp\nuse\tstdlib\tfragment\tobj-emit\nuse\tprovider\tfragment\tbundle\n')
  mgr=root/'linux-x64/caolib';dep=d/'dep'
  def host(*args,rc=0):
   x=sp.run([mgr,*args],capture_output=True,env=env,timeout=2400);assert x.returncode==rc,(t,args,x.returncode,x.stderr[:300])
  host('deps-lock',reg,explicit,dep);dest=d/'mgr';host('deps-exe',reg,explicit,dep,root,dest,'--armrv-author',f'linux-{t}',contract,'--runner',q);assert dest.read_bytes()==ref
  records=[]
  for i,frame in enumerate(frames):
   recfile=d/f'record-{i}';recfile.write_bytes(frame);records.append(recfile)
  reviewed=d/'mgr-reviewed';host('deps-exe',reg,explicit,dep,root,reviewed,'--armrv-objects',f'linux-{t}',*records,'--runner',q);assert reviewed.read_bytes()==ref
  row={'target':t,'resolved_imports':64,'late_archive_imports':1,'archive_candidates':65,'image_sha256':h(ref),'result_9_10':86,'exact_archive_and_cms1':True,'native_fresh':True,'native_reviewed':True,'manager_author':True,'manager_reviewed':True,'tamper_refused':True,'path_empty':True}
  print(row,flush=True);return row
specs=[s for s in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)] if not a.target or s[0]==a.target]
assert not a.resume or len(specs)==1
with ThreadPoolExecutor(max_workers=len(specs)) as x:rows=list(x.map(task,specs))
a.receipt.write_text(json.dumps({'schema':'cao-armrv-archive-demand-managed-v1','targets':rows},indent=2)+'\n')
