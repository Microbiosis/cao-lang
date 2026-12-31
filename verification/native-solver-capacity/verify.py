#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual wide CDP2 workspace resolution, check, native executable, and negative paths."""
import argparse,hashlib,json,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('target',choices=('x64','arm64','riscv64'));p.add_argument('receipt',type=Path);p.add_argument('--legacy',type=Path);p.add_argument('--wide-owner',action='store_true');p.add_argument('--count',type=int,default=1024);a=p.parse_args()
root=Path(__file__).resolve().parents[2];work=a.work.resolve();t=a.target;assert not a.wide_owner or t=='x64';assert a.count>=3
q=[work/'qemu/usr/bin'/('qemu-aarch64' if t=='arm64' else 'qemu-riscv64')] if t!='x64' else []
manager=[*q,work/'managers'/('caolib-'+t)];solver=work/'rebuilt'/('solve-'+t)
profile=['--native-workspace',work/'profile',*(['--native-lock-runner',q[0]] if q else []),'--native-solver',solver,'--native-registry',root/f'native-toolchain/experimental/linux-{t}/cao-workspace-registry']
h=lambda b:hashlib.sha256(b).hexdigest()
d=work/(('wide-' if a.wide_owner else 'full-')+t+('' if a.count==1024 else f'-{a.count}'));d.mkdir();reg=d/'registry';reg.mkdir();ws=d/'workspace';lic=(root/'LICENSE').read_bytes()
rows=[];files={}
def package(name,version,rel,src,deps=()):
 loc=reg/rel;(loc/'fragments').mkdir(parents=True)
 (loc/'LICENSE').write_bytes(lic);(loc/'fragments/item.cao').write_bytes(src)
 manifest=f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\nfile\tfragment\titem\t{h(src)}\n'.encode()
 (loc/'cao.package').write_bytes(manifest)
 meta=('CAO-DEPS\t1\n'+''.join(f'require\t{n}\t{v}\n' for n,v in deps)).encode() if deps else None
 if meta:(loc/'cao.deps').write_bytes(meta)
 rows.append(f'package\t{name}\t{version}\t{rel}\n')
 files[name,version]=(h(manifest),h(meta) if meta else '-',h(src))
inc='草·\n'.encode();emit='？艹\n'.encode()
if a.wide_owner:
 names=['guard','provider'];selected={'guard':'1.0.0','provider':'1.0.0'}
 for i in range(1024):
  package('provider',f'1.0.{i}',f'provider-{i:04}',inc)
 package('guard','1.0.0','guard',emit,(('provider','1.0.0'),))
 uses=['provider','guard']
 ws.write_text('CAO-WORKSPACE\t1\nrequire\tprovider\t^1.0.0\nrequire\tguard\t1.0.0\n'+''.join(f'use\t{n}\tfragment\titem\n' for n in uses))
else:
 width=max(4,len(str(a.count-1)));names=[f'node-{i:0{width}}' for i in range(a.count)];uses=[names[-1],names[0]];selected={n:'1.0.0' for n in names};selected[names[1]]='1.0.63'
 for i,n in enumerate(names):
  deps=((names[i+1],'^1.0.0' if i==0 else '1.0.0'),) if i+1<len(names) else ()
  package(n,'1.0.0',n,emit if i==0 else inc,deps)
 for i in range(1,65):
  deps=[(names[2],'1.0.0')]
  if i==64:deps.append((names[0],'1.0.0'))
  package(names[1],f'1.0.{i}',f'higher-{i:02}',inc,deps)
 ws.write_text(f'CAO-WORKSPACE\t1\nrequire\t{names[0]}\t1.0.0\n'+''.join(f'use\t{n}\tfragment\titem\n' for n in uses))
(reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(reversed(rows)))
expected=f'CAO-DEPS-LOCK\t1\nworkspace\t{h(ws.read_bytes())}\n'
for n,v in sorted(selected.items()):
 mh,dh,sh=files[n,v];expected+=f'package\t{n}\t{v}\t{mh}\t{dh}\n'
for n in uses:
 v=selected[n];expected+=f'use\t{n}\t{v}\tfragment\titem\t{files[n,v][2]}\n'
times={}
def call(label,*args,fail=False,expect=None):
 start=time.monotonic()
 r=subprocess.run([str(x) for x in args],env={'PATH':'/nonexistent'},capture_output=True,timeout=1800)
 times[label]=round(time.monotonic()-start,3)
 assert (r.returncode!=0)==fail,(label,r.returncode,r.stderr[:1500])
 if expect:assert expect in r.stderr,r.stderr
 print(t,label,times[label],flush=True)
 return r
baseline=d/'baseline';lock=d/'lock';app=d/'app'
call('default_lock',*manager,'deps-lock',reg,ws,baseline)
assert baseline.read_bytes()==expected.encode()
call('native_lock',*manager,'deps-lock',reg,ws,lock,*profile)
assert lock.read_bytes()==baseline.read_bytes()
call('native_check',*manager,'deps-check',reg,ws,lock,*profile)
call('native_exe',*manager,'deps-exe',reg,ws,lock,root,app,*profile)
assert call('run',*q,app).stdout==b'1\n'
# Full width profile is run on all targets. One x64 negative additionally
# forces the previously rejected cyclic highest candidate; old protocol fails.
if t=='x64' and not a.wide_owner:
 bad=d/'bad';meta=reg/names[0]/'cao.deps';original=meta.read_text()
 try:
  meta.write_text(original.replace('^1.0.0','1.0.64'))
  call('forced_cycle',*manager,'deps-lock',reg,ws,bad,*profile,fail=True,expect=b'NativeBuildFailed')
  assert not bad.exists()
 finally:meta.write_text(original)
 if a.legacy:
  old=[a.legacy.resolve() if x==solver else x for x in profile]
  call('old_solver',*manager,'deps-lock',reg,ws,bad,*old,fail=True,expect=b'NativeBuildFailed');assert not bad.exists()
 # Replaying an altered lock cannot write an executable (fixture is restored).
 changed=d/'tampered';changed.write_bytes(lock.read_bytes()[:-2]+b'0\n' if lock.read_bytes()[-2:-1]!=b'0' else lock.read_bytes()[:-2]+b'1\n')
 call('stale_lock',*manager,'deps-exe',reg,ws,changed,root,bad,*profile,fail=True)
 assert not bad.exists()
 assert call('run_unchanged',*q,app).stdout==b'1\n'
receipt={'target':t,'mode':'wide_owner' if a.wide_owner else 'deep_workspace','selected_packages':len(names),'eligible_registry_rows':len(rows),'eligible_owner_versions':1024 if a.wide_owner else 65,'native_default_exact':True,'lock_bytes':lock.stat().st_size,'lock_sha256':h(lock.read_bytes()),'exe_sha256':h(app.read_bytes()),'output':'1','full_native_profile':True,'cycle_backtrack':not a.wide_owner,'elapsed_s':times,'runtime':'QEMU-user' if q else 'native Linux x64'}
a.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
