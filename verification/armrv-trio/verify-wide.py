#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Wide named imports, initialized pointer relocations and native workspace replay."""
import argparse, hashlib, json, struct, subprocess as sp, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('qemu',type=Path);p.add_argument('--target',choices=('arm64','riscv64'),required=True)
p.add_argument('--baseline',type=Path,required=True);p.add_argument('--sdk-pair',type=Path)
p.add_argument('--profile',choices=('named-functions','absolute-data-pointers'),help='verify one independent profile')
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();assert __debug__
root=Path(__file__).resolve().parents[2];f=Path(__file__).parent/'fixtures';t=a.target
tag,isa,m=('arm','aarch64',183) if t=='arm64' else ('rv','riscv64',243)
q=a.qemu.resolve()/('qemu-'+isa);dist=root/'native-toolchain/experimental'/('linux-'+t)
sdk1,sdk2=(a.sdk_pair.resolve()/'g1',a.sdk_pair.resolve()/'g2') if a.sdk_pair else (dist,dist)
tool=sdk2/'cao-prel-link-trio';baseline=a.baseline.resolve()/'native-toolchain/experimental'/('linux-'+t)/'cao-prel-link-trio'
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
ENV={'PATH':'/nonexistent'}
def h(b):return hashlib.sha256(b).hexdigest()
def run(exe,data=b'',*args,rc=0):
 z=sp.run([q,exe,*args],input=data,capture_output=True,env=ENV,timeout=1800)
 assert z.returncode==rc,(t,exe,args,z.returncode,rc,z.stderr[:200],z.stdout[:100]);return z.stdout
def pieces(name):
 return ((f/f'{tag}-{name}-object.cao').read_bytes(),abi,(f/f'{tag}-{name}.o').read_bytes())
def request(p):return struct.pack('<4sIII',b'CBI3',*map(len,p))+b''.join(p)
def lock(role,p):return struct.pack('<4sIIIII',b'CBL3',m,role,*map(len,p))+b''.join(h(x).encode() for x in p)+b''.join(p)
roles=['app','stdlib','provider']
def author(i,p,exe=tool,rc=0):
 out=run(exe,request(p),'--author-'+roles[i],rc=rc)
 assert out==(lock(i+1,p) if rc==0 else b'')
 return out
def sections(b):
 o=struct.unpack_from('<Q',b,40)[0];n=struct.unpack_from('<H',b,60)[0]
 return [struct.unpack_from('<IIQQQQIIQQ',b,o+64*i) for i in range(n)]
def symbols(b):
 sec=sections(b);sy=next(s for s in sec if s[1]==2);st=sec[sy[6]]
 rows={}
 for i in range(1,sy[5]//24):
  at=sy[4]+i*24;no=struct.unpack_from('<I',b,at)[0]
  name=b[st[4]+no:st[4]+st[5]].split(b'\0',1)[0].decode()
  if name:rows[name]=(i,st[4]+no)
 return rows
def replace_reloc(b,old,new):
 sy=symbols(b);before,after=sy[old][0],sy[new][0]
 x=bytearray(b);count=0
 for s in sections(b):
  if s[1]!=4:continue
  for i in range(s[5]//24):
   off=s[4]+24*i;info=struct.unpack_from('<Q',b,off+8)[0]
   if info>>32==before:
    struct.pack_into('<Q',x,off+8,after<<32|(info&0xffffffff));count+=1
 assert count==1
 return bytes(x)
def rename(b,old,new):
 assert len(old)==len(new)
 sy=symbols(b);i=sy[old][1];x=bytearray(b);x[i:i+len(old)]=new.encode();return bytes(x)
cases=((0,0),(9,10),(255,1),(1000,1000),(65500,5))
def check(exe,delta):
 for x,y in cases:
  assert run(exe,struct.pack('<HH',x,y))==struct.pack('<H',(x+y+delta)&65535)
 assert run(exe,struct.pack('<HH',65535,1),rc=6)==b''
 assert run(exe,b'',rc=1)==b''
 return len(cases)+2
def package(reg,folder,name,version,src,deps=()):
 p=reg/folder;(p/'fragments').mkdir(parents=True)
 lic=(root/'LICENSE').read_bytes();(p/'LICENSE').write_bytes(lic);(p/'fragments/obj-main.cao').write_bytes(src)
 (p/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\nfile\tfragment\tobj-main\t{h(src)}\n')
 if deps:(p/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{n}\t{v}\n' for n,v in deps))
 return f'package\t{name}\t{version}\t{folder}\n'
def tree(p):return {str(x.relative_to(p)):h(x.read_bytes()) for x in p.rglob('*') if x.is_file()}
profiles={}
with tempfile.TemporaryDirectory(prefix='cao-wide-') as tmp:
 d=Path(tmp);app=pieces('app-direct');la=author(0,app)
 for name,std,prov,prefix in [('named-functions','stdlib-wide','provider-wide','wide_call_'),('absolute-data-pointers','stdlib-wide-data','provider-wide-pointer','wide_data_')]:
  if a.profile and a.profile!=name:continue
  case=d/name;case.mkdir();s=pieces(std+'-48');v=pieces(prov+'-48');up=pieces(std+'-upgrade')
  # Previous 24-slot profile refuses the same valid 48-slot inputs.
  author(1,s,baseline,rc=1);author(2,v,baseline,rc=1)
  ls,lv=author(1,s),author(2,v);lu=author(1,up)
  old=run(tool,la+ls+lv);new=run(tool,la+lu+lv);assert old!=new
  x=case/'app';x.write_bytes(old);x.chmod(0o755);checks=check(x,48)
  x.write_bytes(new);checks+=check(x,49)
  assert run(tool,la+ls+lv)==old;x.write_bytes(old);checks+=check(x,48)
  rejects=0
  s49,v49=pieces(std+'-49'),pieces(prov+'-49')
  l49s,l49v=author(1,s49),author(2,v49)
  x.write_bytes(run(tool,la+l49s+l49v));checks+=check(x,49)
  # 49 references now work; only an actual missing definition refuses.
  assert run(tool,la+ls+l49v,rc=1)==b'';rejects+=1
  # If only a low bitmap bit is set, the high named slot is unused.
  for index in (32,47):
   bad=v[:2]+(replace_reloc(v[2],prefix+str(index),prefix+'0'),)
   author(2,bad,rc=1);assert run(tool,la+ls+lock(3,bad),rc=1)==b'';rejects+=2
  missing=v[:2]+(rename(v[2],prefix+'47',prefix+'99'),)
  missing_lock=author(2,missing);assert run(tool,la+ls+missing_lock,rc=1)==b'';rejects+=1
  duplicate=s[:2]+(rename(s[2],prefix+'47',prefix+'46'),)
  author(1,duplicate,rc=1);assert run(tool,la+lock(2,duplicate)+lv,rc=1)==b'';rejects+=2
  broken=bytearray(v[2]);broken[-1]^=1
  assert run(tool,la+ls+lv[:-len(v[2])]+broken,rc=1)==b'';rejects+=1
  result={'direct_checks':checks,'direct_refusals':rejects,'previous_24_cap_refused':True,'48_accepted':True,'49_accepted':True,'missing_49th_definition_refused':True,'high_unreferenced_32_47_refused':True,'missing_high_definition_refused':True,'duplicate_high_export_refused':True,'old_lock_exact':True,'direct_image_sha256':h(old),'upgraded_image_sha256':h(new)}
  if a.sdk_pair:
   reg=case/'registry';reg.mkdir()
   rows='CAO-REGISTRY\t1\n'
   rows+=package(reg,'app','wide-app','1.0.0',app[0],[('wide-stdlib','^1.0.0'),('wide-provider','1.0.0')])
   rows+=package(reg,'stdlib','wide-stdlib','1.0.0',s[0])
   rows+=package(reg,'provider','wide-provider','1.0.0',v[0])
   db=reg/'cao.registry';db.write_text(rows)
   ws=case/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\twide-app\t1.0.0\nuse\twide-app\tfragment\tobj-main\n')
   contract=case/'abi';contract.write_bytes(abi)
   def fresh(sdk,out,rc=0):return run(sdk/'cao-workspace-sdk',b'','--runner',q,'--fresh',sdk,reg,ws,contract,out,rc=rc)
   def replay(sdk,approved,out,rc=0):return run(sdk/'cao-workspace-sdk',b'','--runner',q,'--replay',sdk,reg,ws,approved,out,rc=rc)
   first=case/'first';fresh(sdk1,first)
   replayed=case/'replayed';replay(sdk2,first,replayed)
   # Native replay intentionally consumes, rather than republishes, the
   # CBL3 authoring records. All other locked artifacts must be exact.
   assert tree(replayed)=={k:v for k,v in tree(first).items() if not k.endswith('.cbl3')}
   assert (first/'app').read_bytes()==old
   checks=check(first/'app',48)+check(replayed/'app',48)
   rows+=package(reg,'stdlib-upgrade','wide-stdlib','1.1.0',up[0]);db.write_text(rows)
   second=case/'second';fresh(sdk2,second);assert (second/'app').read_bytes()==new
   pinned=case/'pinned';replay(sdk2,first,pinned);assert tree(pinned)=={k:v for k,v in tree(first).items() if not k.endswith('.cbl3')}
   rebuilt=case/'rebuilt';run(sdk2/'cao-workspace-sdk',b'','--runner',q,'--build-locked',sdk2,reg,ws,first,contract,rebuilt)
   assert tree(rebuilt)==tree(first)
   checks+=check(second/'app',49)+check(pinned/'app',48)+check(rebuilt/'app',48)
   assert b'wide-stdlib\t1.0.0' in (first/'cao.resolved').read_bytes() and b'wide-stdlib\t1.1.0' in (second/'cao.resolved').read_bytes()
   bad=case/'bad';source=reg/'stdlib-upgrade/fragments/obj-main.cao';source.write_bytes(source.read_bytes()+b'\n')
   fresh(sdk2,bad,rc=1);assert not bad.exists();source.write_bytes(up[0])
   # A newly authored 49-reference provider with only 48 library definitions, valid package hashes and
   # dependency graph, must still be refused by the real SDK link path.
   invalid_rows=rows+package(reg,'provider-over','wide-provider-over','1.0.0',pieces(prov+'-49')[0])
   invalid_rows+=package(reg,'app-over','wide-app-over','1.0.0',app[0],[('wide-stdlib','1.1.0'),('wide-provider-over','1.0.0')])
   db.write_text(invalid_rows);overws=case/'workspace-over'
   overws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\twide-app-over\t1.0.0\nuse\twide-app-over\tfragment\tobj-main\n')
   over=case/'over';run(sdk2/'cao-workspace-sdk',b'','--runner',q,'--fresh',sdk2,reg,overws,contract,over,rc=1)
   assert not over.exists()
   result.update({'managed_workspace_verified':True,'managed_checks':checks,'managed_upgrade_old_lock':True,'stale_source_refused':True,'managed_missing_49th_definition_refused':True})
   print(t,name,'native managed upgrade and old lock match',flush=True)
  profiles[name]=result
  print(t,name,result,flush=True)
a.receipt.write_text(json.dumps({'target':t,'runtime':'QEMU-user','path_empty':True,'historical_48_boundary_crossed':True,'profiles':profiles},indent=2)+'\n')
