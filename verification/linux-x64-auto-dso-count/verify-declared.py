#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Declared DSO source author/reviewed replay, exact cohort, native execution."""
import argparse,hashlib,json,os,struct,subprocess as sp,sys,tempfile,time
from pathlib import Path
P=Path;R=P(__file__).resolve().parents[2]
p=argparse.ArgumentParser();p.add_argument('G1',type=P);p.add_argument('G2',type=P);p.add_argument('L1',type=P);p.add_argument('L2',type=P);p.add_argument('--old-workspace',type=P);p.add_argument('--old-link',type=P);p.add_argument('--counts',type=int,nargs='+',default=[8,9,33]);p.add_argument('--mixed',action='store_true');p.add_argument('--receipt',type=P,required=True);a=p.parse_args()
G1,G2,L1,L2=(v.resolve() for v in (a.G1,a.G2,a.L1,a.L2))
h=lambda b:hashlib.sha256(b).hexdigest()
def run(*args,inp=None,lib=None,ok=True):
 env={'PATH':'/nonexistent'}
 if lib is not None:env['LD_LIBRARY_PATH']=str(lib)
 r=sp.run(args,input=inp,capture_output=True,env=env,timeout=1200)
 assert (r.returncode==0)==ok,(args[:4],r.returncode,r.stderr[-500:]);return r.stdout
def host(*args,data=None):
 return sp.run(args,input=data,capture_output=True,check=True).stdout
def tree(p):return {str(x.relative_to(p)):h(x.read_bytes()) for x in p.rglob('*') if x.is_file()}
with tempfile.TemporaryDirectory(prefix='cao-auto-dso-count-') as td:
 w=P(td);native=L1/'native-toolchain/experimental/linux-x64';target=L1/'native-toolchain/linux-x64'
 bind=R/'examples/native/static-provider.caobind';abi=R/'examples/native/provider/spark.tsv';app=R/'examples/native/static-provider.cao'
 aid=w/'id';digest=w/'digest';al=w/'abi.lock';digest.write_bytes(run(native/'cao-sha256',target,abi));run(native/'cao-abi-envelope',target,abi,aid);al.write_bytes(run(native/'cao-sha256',target,abi,'--emit-lock',aid))
 lic=(R/'LICENSE').read_bytes();spark=w/'spark.o';host('as','--64','-o',spark,data=(R/'verification/two-object-ro/spark.S').read_bytes())
 def objlock(o):
  lk=o.with_suffix('.lock');lk.write_bytes(run(native/'cao-sha256',target,o,'--emit-object-lock',aid,digest));return lk
 sl=objlock(spark);cases=[];neg=[]
 for count in a.counts:
  base=w/f'n{count}';base.mkdir();reg=base/'registry';reg.mkdir();names=[f'f{i:05d}' for i in range(count)]
  # Two independent provider objects. Last DSO is versioned data, with
  # GOTPCREL reaching the new high-index object marker.
  code='.text\n.globl cao_test_bias\n.type cao_test_bias,@function\ncao_test_bias:\n push %r8\n push %r9\n push %rbx\n xor %ebx,%ebx\n'+''.join(f' call {v}\n add %eax,%ebx\n' for v in names[:-1])+' mov final_data@GOTPCREL(%rip),%rax\n add (%rax),%ebx\n mov %ebx,%eax\n pop %rbx\n pop %r9\n pop %r8\n ret\n.type final_data,@object\n.symver final_data,'+names[-1]+'@V_LAST\n.section .note.GNU-stack,"",@progbits\n'
  helper=base/'helper.o';host('as','--64','-mrelax-relocations=yes','-o',helper,data=code.encode());hl=objlock(helper)
  dsos=[];ver=base/'version';ver.write_text('V_LAST { global: '+names[-1]+'; local: *; };\n')
  for i,v in enumerate(names):
   oo=base/'dso.o';dso=base/f'libd{i:05d}.so'
   text=(f'.data\n.globl impl\n.type impl,@object\n.size impl,4\nimpl: .long 1\n.symver impl,{v}@V_LAST\n' if i==count-1 else f'.text\n.globl {v}\n.type {v},@function\n{v}: mov $1,%eax; ret\n')
   host('as','--64','-o',oo,data=text.encode())
   host('ld','-shared','-s','-z','noseparate-code','--hash-style=sysv','-soname',dso.name,'-o',dso,oo,*(['--version-script',ver] if i==count-1 else []))
   host(sys.executable,R/'verification/dynamic-versioned/strip-sections.py',dso);dsos.append(dso)
  rows=[]
  def pack(name,items,deps=()):
   root=reg/(name+'-1.0.0');(root/'fragments').mkdir(parents=True);(root/'LICENSE').write_bytes(lic)
   m=f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\n'
   for entry,raw in items:
    dst=root/'fragments'/(entry+'.cao')
    if entry=='app':dst.write_bytes(raw.read_bytes())
    else:host(sys.executable,R/'verification/armrv-pair/emit.py',*(['--archive'] if entry.startswith('arc-') else []),raw,dst)
    m+=f'file\tfragment\t{entry}\t{h(dst.read_bytes())}\n'
   (root/'cao.package').write_text(m)
   if deps:(root/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t^1.0.0\n' for x in deps))
   rows.append(f'package\t{name}\t1.0.0\t{root.name}\n')
  pack('app',[('app',app)],['obj','shared'])
  arc=None
  if a.mixed:
   arc=base/'helper.a';host('ar','rcsD',arc,helper)
   pack('obj',[('obj-a-spark',spark),('arc-b-helper',arc)])
  else:pack('obj',[('obj-a-spark',spark),('obj-b-helper',helper)])
  pack('shared',[(f'dso-{i:05d}',dso) for i,dso in reversed(list(enumerate(dsos)))])
  (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(reversed(rows)))
  ws=base/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t^1.0.0\nuse\tapp\tfragment\tapp\n')
  def author(g,l,out,ok=True):
   run(g/'cao-workspace-build','--sdk-managed-author',g,l,reg,ws,out,bind,abi,al,'cao_spark_provider',ok=ok)
   if not ok:assert not out.exists() and not list(out.parent.glob(out.name+'.cao-replay.*'))
  def replay(g,l,out,lock,cohort,ok=True):
   run(g/'cao-workspace-build','--sdk-managed-replay',g,l,reg,ws,out,bind,abi,al,'cao_spark_provider',lock,cohort,ok=ok)
   if not ok:assert not out.exists() and not list(out.parent.glob(out.name+'.cao-replay.*'))
  first=base/'first';second=base/'second';oracle=base/'oracle';t=time.monotonic();author(G1,L1,first);elapsed=time.monotonic()-t
  lock=first/'cao.resolved';cohort=first/'cao.cohort';replay(G2,L2,second,lock,cohort);assert tree(first)==tree(second)
  pins=[x for f in dsos for x in ('--shared-pin',f,h(f.read_bytes()))]
  run(native/'cao-bound-schedule','--native-bound-many',L1,oracle,app,bind,abi,al,spark,sl,helper,hl,'cao_spark_provider',*pins)
  expected=struct.pack('<I',(0x69b-(count&255))&0xffff|0xffff0000)
  assert run(oracle,inp=b'\x01',lib=base)==expected and run(second/'app',inp=b'\x01',lib=second/'lib')==expected
  assert (first/'app').read_bytes()==oracle.read_bytes()
  rel=host('readelf','-rWD',oracle).decode();dyn=host('readelf','-dW',oracle).decode()
  assert rel.count('R_X86_64_GLOB_DAT')==count and f'{names[-1]}@V_LAST' in rel and dyn.count('(NEEDED)')==count
  assert tree(first/'lib')=={f.name:h(f.read_bytes()) for f in dsos}
  lines=cohort.read_text().splitlines();assert lines[0]==(f'CAO-COHORT\t4\tx86-64\t2\t1\t{count}' if a.mixed else f'CAO-COHORT\t2\tx86-64\t2\t{count}')
  tail=[s for f in dsos for s in (f.name,h(f.read_bytes()))]+([h(arc.read_bytes())] if arc else []);assert lines[-len(tail):]==tail
  plan=first/'plan/build.csp';assert plan.read_bytes().count(b'DSO1\n')==1 and plan.stat().st_size==(15 if a.mixed else 10)+65*(3+count)
  assert sum(v.startswith('use\t') for v in lock.read_text().splitlines())==3+count
  if a.old_workspace and a.old_link and count<=8:
   previous=base/'old';author(a.old_workspace.resolve(),a.old_link.resolve(),previous);assert tree(previous)==tree(first)
  elif a.old_workspace and a.old_link and count==9:
   author(a.old_workspace.resolve(),a.old_link.resolve(),base/'old-refused',False)
  cases.append({'DSOs':count,'imports':count,'archives':int(a.mixed),'versioned_last_data':True,'plan_bytes':plan.stat().st_size,'cohort_bytes':cohort.stat().st_size,'lock_bytes':lock.stat().st_size,'app_bytes':oracle.stat().st_size,'app_sha256':h(oracle.read_bytes()),'result_hex':expected.hex(),'author_seconds':round(elapsed,3),'reviewed_exact':True})
  print(json.dumps(cases[-1]),flush=True)
  if count==max(a.counts):
   def bad(tag,l=lock,c=cohort):replay(G2,L2,base/('bad-'+tag),l,c,False);neg.append(tag)
   badlock=base/'bad-lock';badlock.write_text('\n'.join(lock.read_text().splitlines()[:-1])+'\n');bad('missing-last-role',l=badlock)
   badcohort=base/'bad-cohort';badlines=lines[:];badlines[-2 if a.mixed else -1]='0'*64;badcohort.write_text('\n'.join(badlines)+'\n');bad('last-dso-digest',c=badcohort)
   file=reg/'shared-1.0.0/fragments'/f'dso-{count-1:05d}.cao';original=file.read_bytes();file.write_bytes(original+b' ');bad('last-dso-source');file.write_bytes(original)
   before=tree(first);run(G2/'cao-workspace-build','--sdk-managed-author',G2,L2,reg,ws,first,bind,abi,al,'cao_spark_provider',ok=False);assert tree(first)==before;neg.append('no-overwrite')
 result={'runtime':'native Linux x86-64','cases':cases,'negative':neg,'prior_checked':bool(a.old_workspace and a.old_link)}
 a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
