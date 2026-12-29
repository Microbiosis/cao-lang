#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Formal native and caolib CMR1 builds on matching QEMU targets."""
import argparse,hashlib,json,struct,subprocess as sp,tempfile,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from emit import source
root=Path(__file__).resolve().parents[2];fix=root/'verification/armrv-trio/fixtures'
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--target',choices=('arm64','riscv64'));a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'};abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';lic=(root/'LICENSE').read_bytes();limit=65536
def h(b):return hashlib.sha256(b).hexdigest()
def members(b):
 assert b[:4]==b'CMR1';at=8;out=[]
 for _ in range(struct.unpack_from('<I',b,4)[0]):
  n=struct.unpack_from('<I',b,at)[0];at+=4;out.append(b[at:at+n]);at+=n
 assert at==len(b);return out
def pack(objs):return b'CMR1'+struct.pack('<I',len(objs))+b''.join(struct.pack('<I',len(x))+x for x in objs)
def pad(objs,length):
 extra=length-len(pack(objs));out=[]
 for x in objs:
  k=min(extra,limit-len(x));out.append(x+bytes(k));extra-=k
 assert not extra and len(pack(out))==length;return out
def cbl(record):
 sl,al,ol=struct.unpack_from('<III',record,12);assert record[:4]==b'CBL3' and len(record)==216+sl+al+ol
 chunks=(record[216:216+sl],record[216+sl:216+sl+al],record[216+sl+al:]);assert b''.join(h(x).encode() for x in chunks)==record[24:216];return chunks
def verify(spec):
 t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);host=root/'linux-x64/caolib';dist=root/f'native-toolchain/experimental/linux-{t}'
 def run(*cmd,data=b'',rc=0):
  r=sp.run([str(x) for x in cmd],input=data,capture_output=True,env=env,timeout=1500);assert r.returncode==rc,(t,cmd,r.returncode,rc,r.stderr[:300]);return r.stdout
 with tempfile.TemporaryDirectory(prefix='cao-wide-managed-') as td:
  d=Path(td);sdk=d/'sdk';sdk.mkdir();reg=d/'registry';reg.mkdir();ws=d/'workspace';contract=d/'abi';contract.write_bytes(abi)
  for name in ('cao-workspace-sdk','cao-workspace-build','cao-workspace-replay','cao-workspace-integrity','cao-workspace-range','cao-prel-link-trio'):shutil.copy2(dist/name,sdk/name)
  shutil.copy2(root/f'bootstrap/linux-{t}/cao',sdk/'compiler')
  entry=[q,sdk/'cao-workspace-sdk','--runner',q];base=[(fix/f'{tag}-app-direct.o').read_bytes(),(fix/f'{tag}-stdlib.o').read_bytes()];objs=members((fix/f'{tag}-provider-bundle-3.cmr').read_bytes());wide=pad(objs,131073);bundle=pack(wide)
  def pkg(name,raw,deps=(),fragment='emit'):
   p=reg/name;(p/'fragments').mkdir(parents=True);(p/'LICENSE').write_bytes(lic);src=source(raw);(p/'fragments'/(fragment+'.cao')).write_bytes(src)
   (p/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\t{fragment}\t{h(src)}\n')
   if deps:(p/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t1.0.0\n' for x in deps))
   return src
  def registry(names): (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{x}\t1.0.0\t{x}\n' for x in names))
  def app(exe):assert run(q,exe,data=struct.pack('<HH',9,10))==struct.pack('<H',24)
  sources=[pkg('app',base[0],('stdlib','provider')),pkg('stdlib',base[1]),pkg('provider',bundle,('stdlib',))];registry(('app','stdlib','provider'));ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\temit\nuse\tstdlib\tfragment\temit\nuse\tprovider\tfragment\temit\n')
  first=d/'first';run(*entry,'--fresh',sdk,reg,ws,contract,first);app(first/'app');records=[first/(x+'.cbl3') for x in ('app','stdlib','provider')];assert cbl(records[2].read_bytes())==(sources[2],abi,bundle)
  # caolib explicit wide source and object: native author and reviewed replay.
  dep=d/'dep';run(host,'deps-lock',reg,ws,dep);assert dep.read_bytes()==(first/'cao.resolved').read_bytes()
  for author in (False,True):
   out=d/('manager-author' if author else 'manager-reviewed');tail=('--armrv-author',f'linux-{t}',contract) if author else ('--armrv-objects',f'linux-{t}',*records)
   run(host,'deps-exe',reg,ws,dep,root,out,*tail,'--runner',q);assert out.read_bytes()==(first/'app').read_bytes();app(out)
  approved=records[2].read_bytes();replay=d/'replay';run(*entry,'--replay',sdk,reg,ws,first,replay);assert (replay/'app').read_bytes()==(first/'app').read_bytes() and (replay/'cao.resolved').read_bytes()==(first/'cao.resolved').read_bytes() and records[2].read_bytes()==approved
  print(t,'wide explicit native author/replay and caolib parity',flush=True)
  tampered=d/'tampered.cbl3';bad=bytearray(records[2].read_bytes());bad[-1]^=1;tampered.write_bytes(bad);out=d/'refused';run(host,'deps-exe',reg,ws,dep,root,out,'--armrv-objects',f'linux-{t}',records[0],records[1],tampered,'--runner',q,rc=1);assert not out.exists()
  # Native automatic discovery and streamed aggregate from independently
  # compiled members. Use a different registry, one explicit app selection.
  reg=d/'auto-registry';reg.mkdir();wide2=pad(objs,65537);names=('app','stdlib','provider','helper1','helper2');payloads=[*base,*wide2];deps=[('stdlib','provider'),(),('helper1',),('helper2',),()]
  srcs=[pkg(n,p,dd,'emit' if n=='app' else 'obj-emit') for n,p,dd in zip(names,payloads,deps)];registry(names);ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\temit\n')
  auto=d/'auto';run(*entry,'--fresh',sdk,reg,ws,contract,auto);app(auto/'app');src,aa,payload=cbl((auto/'provider.cbl3').read_bytes());assert aa==abi and len(payload)==65537 and src[:4]==b'CMS1';actual=members(payload);assert actual[0]==wide2[0] and sorted(h(x) for x in actual)==sorted(h(x) for x in wide2);assert len(src)==8+3*68;index={h(obj):(len(sc),h(sc)) for obj,sc in zip(payloads[2:],srcs[2:])}
  for i,obj in enumerate(actual):assert (struct.unpack_from('<I',src,8+68*i)[0],src[12+68*i:76+68*i].decode())==index[h(obj)]
  assert (auto/'app').read_bytes()==(first/'app').read_bytes()
  print(t,'discovered wide CMR1 and exact CMS1 source ledger',flush=True)
  return {'target':t,'runtime':'matching QEMU-user','explicit_cmr1_bytes':len(bundle),'explicit_source_bytes':len(sources[2]),'explicit_native_author_replay':True,'caolib_author_reviewed':True,'same_length_lock_tamper_refused':True,'automatic_discovery_cmr1_bytes':len(payload),'automatic_members':list(map(len,actual)),'cms1_exact_sha_and_lengths':True,'application_result':24,'identical_elf':True,'path_empty':True}
specs=[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)];specs=[s for s in specs if not a.target or s[0]==a.target]
with ThreadPoolExecutor(max_workers=len(specs)) as ex:rows=list(ex.map(verify,specs))
a.receipt.write_text(json.dumps({'schema':'cao-wide-cmr1-managed-v1','targets':rows},indent=2)+'\n');print(json.dumps(rows),flush=True)
