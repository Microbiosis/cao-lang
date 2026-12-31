#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual >1000-role native ARM/RV object workspaces, exact reviewed replay."""
import argparse,hashlib,json,shutil,struct,subprocess as sp,sys,tempfile,time
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'verification/armrv-wide-cmr1'))
from emit import source
p=argparse.ArgumentParser()
p.add_argument('target',choices=('arm64','riscv64'));p.add_argument('qemu',type=Path);p.add_argument('zig',type=Path);p.add_argument('baseline',type=Path);p.add_argument('receipt',type=Path)
p.add_argument('--count',type=int,default=1002);p.add_argument('--explicit',action='store_true');p.add_argument('--plan-only',action='store_true');p.add_argument('--cross-compiler',type=Path,help='explicitly route only compiler invocations through real x64 Cao cross compilation; all other processes use matching QEMU');a=p.parse_args()
t=a.target;isa='aarch64' if t=='arm64' else 'riscv64';tag='arm' if t=='arm64' else 'rv';machine=183 if t=='arm64' else 243
q=a.qemu.resolve()/('qemu-'+isa);dist=root/f'native-toolchain/experimental/linux-{t}';fix=root/'verification/armrv-trio/fixtures';h=lambda b:hashlib.sha256(b).hexdigest()
n=a.count;assert 3<=n<=60000
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
times={}
with tempfile.TemporaryDirectory(prefix='cao-object-plan-') as td:
 d=Path(td);sdk=d/'sdk';old=d/'old';reg=d/'reg';ws=d/'workspace';lic=(root/'LICENSE').read_bytes()
 for s in (sdk,old):
  s.mkdir()
  for name in ('cao-workspace-sdk','cao-workspace-build','cao-workspace-replay','cao-workspace-integrity','cao-workspace-range','cao-prel-link-trio'):shutil.copy2(dist/name,s/name)
  shutil.copy2(root/f'bootstrap/linux-{t}/cao',s/'compiler')
 for tool in ('replay','range','build'):shutil.copy2(a.baseline.resolve()/t/f'cao-workspace-{tool}',old/f'cao-workspace-{tool}')
 def call(label,*cmd,data=b'',rc=0):
  start=time.monotonic();r=sp.run([str(x) for x in cmd],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=5400)
  times[label]=round(time.monotonic()-start,3)
  assert r.returncode==rc,(t,label,r.returncode,rc,r.stderr[:300])
  if rc:assert not r.stdout
  print(t,label,times[label],flush=True)
  return r.stdout
 runner=q
 if a.cross_compiler:
  runner=d/'cross-runner'
  runner.write_text('#!'+sys.executable+'\nimport os,sys\nfrom pathlib import Path\nq='+repr(str(q))+'\nc='+repr(str(a.cross_compiler.resolve()))+'\nt='+repr('linux-'+t)+'\nif Path(sys.argv[1]).name=="compiler":os.execv(c,[c,t,*sys.argv[2:]])\nos.execv(q,[q,*sys.argv[1:]])\n')
  runner.chmod(0o700)
 def entry(s):return (q,s/'cao-workspace-sdk','--runner',runner)
 def assemble(name,entry,callee=None):
  dst=d/name;args=[f'-DENTRY={entry}',f'-DCALLEE={callee}' if callee else '-DLEAF=3']
  sp.run([str(a.zig.resolve()),'cc','-target',f'{isa}-linux-musl',*(['-march=generic_rv64','-mabi=lp64'] if isa=='riscv64' else []),*args,'-g0','-c',str(fix/'provider-bundle.S'),'-o',str(dst)],check=True,capture_output=True)
  return dst.read_bytes()
 # The object fixtures are generated from three real assembled templates.
 # Only equal-width, null-terminated strtab symbols are renamed, preserving
 # each ELF section, symbol and relocation index. Every source is separately
 # compiled and emitted by the actual target-native Cao compiler.
 def replace_symbol(b,old,new):
  old=old.encode()+b'\0';new=new.encode()+b'\0';assert len(old)==len(new) and b.count(old)==1
  return b.replace(old,new)
 def helper(i):return f'helper{i:05d}'
 first=assemble('first.o','provider',helper(1))
 middle=assemble('mid.o',helper(1),helper(2))
 leaf=assemble('leaf.o',helper(1))
 def obj(i):
  if i==0:return first if n>3 else assemble('single.o','provider')
  if i==n-3:return replace_symbol(leaf,helper(1),helper(i))
  # Temporary equal-width names avoid replacing an already renamed symbol.
  b=replace_symbol(middle,helper(1),'temp__00000')
  b=replace_symbol(b,helper(2),helper(i+1))
  return replace_symbol(b,'temp__00000',helper(i))
 roles=[('app','emit'),('z-math','obj-stdlib'),('a-service','obj-provider')]
 vals={roles[0]:(fix/f'{tag}-app-direct.o').read_bytes(),roles[1]:(fix/f'{tag}-stdlib.o').read_bytes(),roles[2]:obj(0)}
 for i in range(1,n-2):vals[(f'helper-{(i-1)//80:04d}',f'obj-{i:05d}')]=obj(i)
 order=roles if a.explicit else roles[:1];order=order+sorted(set(vals)-set(order))
 link=roles+sorted(set(vals)-set(roles));names=sorted({k[0] for k in vals});deps={name:[] for name in names}
 deps['app']=['z-math','a-service'];deps['a-service']=[name for name in names if name.startswith('helper-')]
 reg.mkdir();src={}
 for name in names:
  loc=reg/name;(loc/'fragments').mkdir(parents=True);(loc/'LICENSE').write_bytes(lic);rows=[]
  for k,raw in reversed(list(vals.items())):
   if k[0]!=name:continue
   s=source(raw);src[k]=s;(loc/'fragments'/f'{k[1]}.cao').write_bytes(s);rows.append(f'file\tfragment\t{k[1]}\t{h(s)}\n')
  (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\n'+''.join(rows))
  if deps[name]:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t1.0.0\n' for x in deps[name]))
 (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{x}\t1.0.0\t{x}\n' for x in reversed(names)))
 ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\n'+''.join(f'use\t{x}\tfragment\t{y}\n' for x,y in (roles if a.explicit else roles[:1])))
 contract=d/'abi';contract.write_bytes(abi)
 lock=b'CAO-DEPS-LOCK\t1\nworkspace\t'+h(ws.read_bytes()).encode()+b'\n'
 for name in names:
  f=reg/name/'cao.package';dep=reg/name/'cao.deps'
  lock+=f'package\t{name}\t1.0.0\t{h(f.read_bytes())}\t{h(dep.read_bytes()) if dep.exists() else "-"}\n'.encode()
 lock+=b''.join(f'use\t{k[0]}\t1.0.0\tfragment\t{k[1]}\t{h(src[k])}\n'.encode() for k in order)
 plan=b'CSP1\n'+b''.join(h(src[k]).encode()+b'\n' for k in order)
 def check(out):
  assert (out/'cao.resolved').read_bytes()==lock and (out/'plan/build.csp').read_bytes()==plan
  assert len(list((out/'plan').glob('*.cao')))==n
  for i,k in enumerate(order):assert (out/'plan'/f'{i:03d}.cao').read_bytes()==src[k]
 def clean():assert not list(d.glob('*.cao-replay.*'))
 old_out=d/'old-out';call('old_resolve',*entry(old),'--resolve',old,reg,ws,old_out,rc=1 if n>1000 else 0)
 if n>1000:assert not old_out.exists()
 else:check(old_out)
 clean()
 out=d/'resolved';call('resolve',*entry(sdk),'--resolve',sdk,reg,ws,out);check(out);clean()
 if a.cross_compiler:
  # Independently confirm real target-native compilation yields exactly the
  # same machine code for three source/role positions, including >999.
  for i in sorted({0,1,n-1}):
   left=d/f'native-emit-{i}';right=d/f'cross-emit-{i}';f=out/'plan'/f'{i:03d}.cao'
   call(f'crosscheck_native_{i}',q,sdk/'compiler',f,left)
   call(f'crosscheck_host_{i}',a.cross_compiler.resolve(),'linux-'+t,f,right)
   assert left.read_bytes()==right.read_bytes()
 result={'target':t,'compiler_route':'explicit x64 Cao cross compiler; matching-native samples exact' if a.cross_compiler else 'matching native Cao via QEMU','roles':n,'packages':len(names),'explicit_owners':a.explicit,'lock_bytes':len(lock),'lock_sha256':h(lock),'plan_bytes':len(plan),'plan_sha256':h(plan),'old_refused':n>1000,'new_resolved_exact':True,'runtime':'matching QEMU-user','path_empty':True}
 if not a.plan_only:
  fresh=d/'fresh';call('fresh',*entry(sdk),'--fresh',sdk,reg,ws,contract,fresh);check(fresh);clean()
  payload=b'CMR1'+struct.pack('<I',n-2)+b''.join(struct.pack('<I',len(vals[k]))+vals[k] for k in link[2:])
  cms=b'CMS1'+struct.pack('<I',n-2)+b''.join(struct.pack('<I',len(src[k]))+h(src[k]).encode() for k in link[2:])
  record=struct.pack('<4sIIIII',b'CBL3',machine,3,len(cms),len(abi),len(payload))+b''.join(h(x).encode() for x in (cms,abi,payload))+cms+abi+payload
  assert (fresh/'provider.cbl3').read_bytes()==record
  expect=struct.pack('<H',n+19)
  assert call('run',q,fresh/'app',data=struct.pack('<HH',9,10))==expect
  call('overflow_refusal',q,fresh/'app',data=struct.pack('<HH',65535,1),rc=6)
  def tree(path):return {str(p.relative_to(path)):h(p.read_bytes()) for p in path.rglob('*') if p.is_file()}
  before=tree(fresh);review=d/'review';call('review',*entry(sdk),'--replay',sdk,reg,ws,fresh,review);check(review);clean()
  assert tree(fresh)==before and tree(review)=={k:v for k,v in before.items() if not k.endswith('.cbl3')}
  assert call('review_run',q,review/'app',data=struct.pack('<HH',9,10))==expect
  for kind in ('omit','reorder','digest'):
   bad=d/f'bad-{kind}';bad.mkdir();lines=lock.splitlines(keepends=True)
   if kind=='omit':lines.pop()
   elif kind=='reorder':lines[-1],lines[-2]=lines[-2],lines[-1]
   else:lines[-1]=lines[-1][:-65]+b'0'*64+b'\n'
   (bad/'cao.resolved').write_bytes(b''.join(lines));dest=d/f'rejected-{kind}';call(kind,*entry(sdk),'--build-locked',sdk,reg,ws,bad,contract,dest,rc=1);assert not dest.exists();clean()
  result.update({'fresh_reviewed_exact':True,'cms1_bytes':len(cms),'cmr1_bytes':len(payload),'provider_record_sha256':h(record),'output_9_10':n+19,'negative_lock_cases':3})
 result.update({'private_cleanup':True,'elapsed_s':times})
 a.receipt.write_text(json.dumps(result,indent=2)+'\n')
