#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual large default and native-gated source workspaces, not CSP1 plans."""
import argparse, hashlib, json, shutil, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('target',choices=['x64','arm64','riscv64'])
for n in ('manager','baseline','profile','qemu','receipt'): p.add_argument(n,type=Path)
p.add_argument('--count',type=int,default=1025)
p.add_argument('--distinct',type=int,help='number of distinct fragment files; repeat ordered use rows when smaller than count')
p.add_argument('--large-only',action='store_true',help='skip small boundary profiles already exercised separately')
p.add_argument('--capture-positive',type=Path,help='copy the verified large actual artifacts to a new fixture directory; follow with verify-cross-closure.py')
a=p.parse_args()
root=Path(__file__).resolve().parents[2]
q=[] if a.target=='x64' else [a.qemu.resolve()/('qemu-aarch64' if a.target=='arm64' else 'qemu-riscv64')]
m=[*q,a.manager.resolve()];old=[*q,a.baseline.resolve()]
flags=['--native-workspace',a.profile.resolve(),*(['--native-lock-runner',q[0]] if q else []),'--native-registry',root/f'native-toolchain/experimental/linux-{a.target}/cao-workspace-registry']
h=lambda b:hashlib.sha256(b).hexdigest()
env={'PATH':'/nonexistent'}
def run(*cmd,fail=False):
    r=subprocess.run(cmd,env=env,capture_output=True,timeout=900)
    assert (r.returncode!=0)==fail,(cmd,r.returncode,r.stderr[:1200])
    return r
def call(*cmd,fail=False):return run(*m,*cmd,fail=fail)
start=time.monotonic()
with tempfile.TemporaryDirectory(prefix='cao-workspace-capacity-') as tmp:
    d=Path(tmp);reg=d/'registry';loc=reg/'wide';(loc/'fragments').mkdir(parents=True)
    lic=b'test license\n';(loc/'LICENSE').write_bytes(lic)
    distinct=a.distinct or a.count
    assert 2<=distinct<=a.count and a.count>=1025
    names=[f'f{i:06d}-'+'x'*54 for i in range(distinct)]
    neutral='草·草艹\n'.encode();emit='草·？艹\n'.encode()
    mp=loc/'cao.package';dp=loc/'cao.deps'
    entries={n:neutral for n in names};entries[names[-1]]=emit
    mp.write_text('CAO-PACKAGE\t1\npackage\twide\t1.0.0\nlicense\t'+h(lic)+'\n'+''.join(f'file\tfragment\t{n}\t{h(b)}\n' for n,b in entries.items()))
    for n,b in entries.items(): (loc/'fragments'/f'{n}.cao').write_bytes(b)
    effects='CAO-DEPS\t2\n'+''.join(f'effect\tfragment\t{n}\t'+('write' if n==names[-1] else 'pure')+'\n' for n in names)
    dp.write_text(effects);(reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\twide\t1.0.0\twide\n')
    ws=d/'workspace'; bad=d/'absent'; profiles=[]
    for count in ((a.count,) if a.large_only else (127,128,129,a.count)):
        # The original quota combined requirements and use rows. Reverse
        # distinct fragments, retain duplicates, and keep terminal output last.
        uses=[names[(count-2-i)%(distinct-1)] for i in range(count-1)]+[names[-1]]
        if count==a.count: uses.insert(1,uses[0])
        roots=1 if count< a.count else 1024
        raw=('CAO-WORKSPACE\t2\nallow\twrite\n'+'require\twide\t1.0.0\n'*roots+''.join(f'use\twide\tfragment\t{n}\n' for n in uses)).encode()
        ws.write_bytes(raw)
        expected=('CAO-DEPS-LOCK\t1\nworkspace\t'+h(raw)+'\n'+f'package\twide\t1.0.0\t{h(mp.read_bytes())}\t{h(dp.read_bytes())}\n'+''.join(f'use\twide\t1.0.0\tfragment\t{n}\t{h(entries[n])}\n' for n in uses)).encode()
        lock=d/f'lock-{count}';native=d/f'native-{count}'
        call('deps-lock',reg,ws,lock);assert lock.read_bytes()==expected
        call('deps-check',reg,ws,lock)
        prior=d/f'prior-{count}'
        run(*old,'deps-lock',reg,ws,prior,fail=count>127)
        if count==127:assert prior.read_bytes()==expected
        else:assert not prior.exists()
        call('deps-lock',reg,ws,native,*flags);assert native.read_bytes()==expected
        call('deps-check',reg,ws,native,*flags)
        src=d/f'source-{count}.cao';ns=d/f'native-{count}.cao'
        call('deps-build',reg,ws,lock,src);call('deps-build',reg,ws,native,ns,*flags)
        assert src.read_bytes()==ns.read_bytes()==b''.join(entries[n] for n in uses)
        app=d/f'app-{count}';na=d/f'native-app-{count}'
        call('deps-exe',reg,ws,lock,root,app,*(['--runner',q[0]] if q else []))
        call('deps-exe',reg,ws,native,root,na,*flags)
        assert run(*q,app).stdout==run(*q,na).stdout==b'1\n'
        assert app.read_bytes()==na.read_bytes()
        profiles.append({'uses':len(uses),'distinct_fragments':len(set(uses)),'root_requirements':roots,'workspace_bytes':len(raw),'lock_bytes':len(expected),'source_bytes':src.stat().st_size,'lock_sha256':h(expected),'app_sha256':h(app.read_bytes()),'runtime_output':'1'})
        print(a.target,profiles[-1],flush=True)
    assert len(raw)>65536 and len(expected)>65536
    if a.capture_positive:
        assert a.large_only and a.count==1025 and distinct==8
        capture=a.capture_positive.resolve();capture.mkdir()
        shutil.copytree(reg,capture/'registry')
        for f in (ws,lock,native,src,ns,app,na):shutil.copy2(f,capture/f.name)
        a.receipt.write_text(json.dumps({'target':a.target,'profiles':profiles,'positive_default_native_exact':True},indent=2)+'\n')
        raise SystemExit(0)
    vendor=d/'vendor';call('deps-vendor',reg,ws,lock,vendor,*flags);assert (vendor/'cao.resolved').read_bytes()==expected
    call('deps-check',vendor,ws,lock,*flags)
    out=d/'offline.cao';call('deps-build',vendor,ws,lock,out,*flags);assert out.read_bytes()==src.read_bytes()
    refusals=0
    def reject(*args,needle=None):
        global refusals
        r=call(*args,fail=True)
        if needle:assert needle in r.stderr,r.stderr
        assert not bad.exists();refusals+=1
    # Native-local receipt index must be converted to global ordered use.
    ws.write_bytes(raw.replace(b'allow\twrite',b'allow\tpure'))
    for f in ([],flags): reject('deps-lock',reg,ws,bad,*f,needle=b'EffectNotAllowed')
    r=call('deps-lock',reg,ws,bad,*flags,fail=True);assert names[-1].encode() in r.stderr, r.stderr
    ws.write_bytes(raw)
    # Missing late declaration and malformed late row must refuse.
    dp.write_text(effects.removesuffix(f'effect\tfragment\t{names[-1]}\twrite\n'))
    for f in ([],flags): reject('deps-lock',reg,ws,bad,*f,needle=b'MissingEffectDeclaration')
    dp.write_text(effects)
    for corrupt in (raw[:-1],raw+b'use\twide\tbad\tunknown\n',raw+b'use\twide\tfragment\tmissing\n'):
        ws.write_bytes(corrupt);reject('deps-lock',reg,ws,bad)
    ws.write_bytes(raw)
    for corrupt in (expected[:-1],expected+expected.splitlines(keepends=True)[-1],expected.replace(h(emit).encode(),b'0'*64)):
        corrupt_lock=d/'corrupt';corrupt_lock.write_bytes(corrupt)
        for f in ([],flags):reject('deps-build',reg,ws,corrupt_lock,bad,*f)
    sym=d/'symlink';sym.symlink_to(ws);reject('deps-lock',reg,sym,bad)
    plan=d/'wide-plan';call('deps-replay-plan',reg,ws,lock,plan)
    assert (plan/'build.csp').read_text()=='CSP1\n'+''.join(h(entries[n])+'\n' for n in uses)
    assert all((plan/f'{i:03}.cao').read_bytes()==entries[n] for i,n in enumerate(uses))
    call('deps-exe',reg,ws,lock,root,app,*(['--runner',q[0]] if q else []),fail=True)
    assert h(app.read_bytes())==profiles[-1]['app_sha256']
    result={'target':a.target,'runtime':'QEMU-user' if q else 'Linux x64','profiles':profiles,'offline_native_exact':True,'late_effect_refusal':True,'negative_cases':refusals+2,'seconds':round(time.monotonic()-start,2)}
    a.receipt.write_text(json.dumps(result,indent=2)+'\n')
