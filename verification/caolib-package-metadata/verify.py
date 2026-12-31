#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the actual manager with large indexes, manifests and dependencies."""
import argparse, hashlib, json, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('target',choices=['x64','arm64','riscv64'])
p.add_argument('manager',type=Path)
p.add_argument('qemu',type=Path)
p.add_argument('out',type=Path)
p.add_argument('--entries',type=int,default=1024)
p.add_argument('--requirements',type=int,default=1024)
p.add_argument('--profile',type=Path)
a=p.parse_args()
root=Path(__file__).resolve().parents[2]
q=[] if a.target=='x64' else [a.qemu.resolve()/('qemu-aarch64' if a.target=='arm64' else 'qemu-riscv64')]
m=[*q,a.manager.resolve()]
def h(b): return hashlib.sha256(b).hexdigest()
def run(*cmd,fail=False):
    r=subprocess.run(cmd,env={'PATH':'/nonexistent'},capture_output=True,timeout=1800)
    assert (r.returncode!=0)==fail,(cmd,r.returncode,r.stderr[:1000])
    return r.stdout
def call(*args,fail=False): return run(*m,*args,fail=fail)
def files(p): return {str(x.relative_to(p)):h(x.read_bytes()) for x in p.rglob('*') if x.is_file()}
def check_absent(path): assert not path.exists(),path
start=time.monotonic()
with tempfile.TemporaryDirectory(prefix='cao-manager-meta-') as td:
    d=Path(td);reg=d/'registry';reg.mkdir();loc=reg/'wide';loc.mkdir()
    lic=b'fixture license\n';(loc/'LICENSE').write_bytes(lic)
    for folder in ('fragments','tools','examples'):(loc/folder).mkdir()
    inc='草·\n'.encode();last='草·？艹\n'.encode()
    names=[f'f{i:06d}-'+'x'*54 for i in range(a.entries)]
    index=[];manifest=[];effects=[]
    for i,n in enumerate(names):
        k='fragment' if i in (0,a.entries-1) else ('fragment','tool','example')[i%3]
        folder={'fragment':'fragments','tool':'tools','example':'examples'}[k]
        data=last if i==a.entries-1 else inc
        (loc/folder/(n+'.cao')).write_bytes(data)
        index.append(f'file\t{k}\t{n}\n')
        manifest.append(f'file\t{k}\t{n}\t{h(data)}\n')
        effects.append(f'effect\t{k}\t{n}\t'+('write' if i==a.entries-1 else 'pure')+'\n')
    (loc/'tools'/(names[0]+'.cao')).write_bytes(inc)
    index.append(f'file\ttool\t{names[0]}\n')
    manifest.append(f'file\ttool\t{names[0]}\t{h(inc)}\n')
    effects.append(f'effect\ttool\t{names[0]}\tpure\n')
    idx=d/'index';idxdata=('CAO-INDEX\t1\npackage\twide\t1.0.0\n'+''.join(index)).encode();idx.write_bytes(idxdata)
    mp=loc/'cao.package'; expected=('CAO-PACKAGE\t1\npackage\twide\t1.0.0\nlicense\t'+h(lic)+'\n'+''.join(manifest)).encode()
    call('pack',loc,idx,mp);assert mp.read_bytes()==expected
    call('verify',loc);listed=call('list',loc);assert names[-1].encode() in listed
    installed=d/'installed';call('install',loc,installed)
    assert files(loc)==files(installed)
    # Set materialization exercises the new dynamic package index too.
    union=d/'union';call('set-pack','union',loc,installed,'wide-union','1.0.0',union)
    call('verify',union);assert len(list((union/'fragments').glob('*.cao')))==len(list((loc/'fragments').glob('*.cao')))
    req=[];pins={};registry=['package\twide\t1.0.0\twide\n']
    for i in range(a.requirements):
        n=f'p{i:06d}-'+'q'*54;pr=reg/f'p{i:06d}';(pr/'fragments').mkdir(parents=True)
        (pr/'LICENSE').write_bytes(lic);(pr/'fragments/part.cao').write_bytes(inc)
        mdata=f'CAO-PACKAGE\t1\npackage\t{n}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\tpart\t{h(inc)}\n'.encode()
        (pr/'cao.package').write_bytes(mdata)
        req.append(f'require\t{n}\t1.0.0\n');pins[n]=f'package\t{n}\t1.0.0\t{h(mdata)}\t-\n'
        registry.append(f'package\t{n}\t1.0.0\t{pr.name}\n')
    dp=loc/'cao.deps';deps=('CAO-DEPS\t2\n'+''.join(req+effects)).encode();dp.write_bytes(deps)
    # Audit/dedup two exact copies of the wide package without constructing
    # quadratic alias reports for the independent dependency fixtures.
    import shutil
    audit=d/'audit';audit.mkdir()
    shutil.copytree(loc,audit/'one');shutil.copytree(loc,audit/'two')
    (audit/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\twide\t1.0.0\tone\npackage\twide\t1.0.0\ttwo\n')
    clean=d/'clean';report=call('registry-dedup',audit,clean)
    assert b'duplicates=1' in report and files(clean/'pkg-1')==files(loc)
    pins['wide']=f'package\twide\t1.0.0\t{h(expected)}\t{h(deps)}\n'
    (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(registry))
    ws=d/'workspace';wsdata=f'CAO-WORKSPACE\t2\nallow\twrite\nrequire\twide\t1.0.0\nuse\twide\tfragment\t{names[0]}\nuse\twide\tfragment\t{names[-1]}\n'.encode();ws.write_bytes(wsdata)
    lock=d/'lock';lockdata=('CAO-DEPS-LOCK\t1\nworkspace\t'+h(wsdata)+'\n'+''.join(pins[n] for n in sorted(pins))+f'use\twide\t1.0.0\tfragment\t{names[0]}\t{h(inc)}\nuse\twide\t1.0.0\tfragment\t{names[-1]}\t{h(last)}\n').encode()
    call('deps-lock',reg,ws,lock);assert lock.read_bytes()==lockdata
    call('deps-check',reg,ws,lock)
    src=d/'source.cao';call('deps-build',reg,ws,lock,src);assert src.read_bytes()==inc+last
    exe=d/'app';call('deps-exe',reg,ws,lock,root,exe,*(['--runner',q[0]] if q else []));assert run(*q,exe)==b'2\n'
    vend=d/'vendor';call('deps-vendor',reg,ws,lock,vend)
    call('deps-check',vend,ws,lock)
    replay=d/'replay';call('deps-replay-plan',reg,ws,lock,replay)
    assert (replay/'cao.resolved').read_bytes()==lockdata
    assert (vend/'cao.resolved').read_bytes()==lockdata
    print(a.target,'default closure',len(idxdata),len(expected),len(deps),len(lockdata),flush=True)
    flags=[];native=False
    if a.profile:
        flags=['--native-workspace',a.profile.resolve(),*(['--native-lock-runner',q[0]] if q else []),'--native-registry',root/f'native-toolchain/experimental/linux-{a.target}/cao-workspace-registry']
        nl=d/'native.lock';call('deps-lock',reg,ws,nl,*flags);assert nl.read_bytes()==lockdata
        call('deps-check',reg,ws,nl,*flags)
        ns=d/'native.cao';call('deps-build',reg,ws,nl,ns,*flags);assert ns.read_bytes()==inc+last
        ne=d/'native-app';call('deps-exe',reg,ws,nl,root,ne,*flags);assert run(*q,ne)==b'2\n'
        assert ne.read_bytes()==exe.read_bytes()
        native=True;print(a.target,'native lock, composition and executable equal',flush=True)
    bad=d/'absent';refusals=0
    def reject(*args):
        global refusals
        call(*args,fail=True);check_absent(bad);refusals+=1
    for data in (idxdata+index[-2].encode(),idxdata+b'\x00\n',idxdata[:-1]):
        idx.write_bytes(data);reject('pack',loc,idx,bad)
    idx.write_bytes(idxdata)
    for data in (expected+manifest[-2].encode(),expected+b'\x00\n',expected[:-1],expected.replace(h(last).encode(),b'0'*64)):
        mp.write_bytes(data);reject('install',loc,bad)
    mp.write_bytes(expected)
    for data in (deps+effects[-2].encode(),deps+b'effect\tfragment\tunknown\tpure\n',deps[:-1]):
        dp.write_bytes(data);reject('deps-lock',reg,ws,bad)
        if flags: reject('deps-lock',reg,ws,bad,*flags)
    dp.write_bytes(deps)
    ws.write_bytes(wsdata.replace(b'allow\twrite',b'allow\tpure'));reject('deps-lock',reg,ws,bad)
    if flags: reject('deps-lock',reg,ws,bad,*flags)
    ws.write_bytes(wsdata)
    call('pack',loc,idx,mp,fail=True);assert mp.read_bytes()==expected
    call('deps-build',reg,ws,lock,src,fail=True);assert src.read_bytes()==inc+last
    refusals+=2
    result={'target':a.target,'entries':len(index),'requirements':len(req),'index_bytes':len(idxdata),'manifest_bytes':len(expected),'deps_bytes':len(deps),'lock_bytes':len(lockdata),'lock_sha256':h(lockdata),'app_output':'2\\n','set_pack':True,'registry_dedup':True,'offline_replay':True,'native_profile':native,'refusals':refusals,'seconds':round(time.monotonic()-start,2)}
    a.out.write_text(json.dumps(result,indent=2)+'\n');print(result,flush=True)
