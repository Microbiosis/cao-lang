#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent cross-runtime check of captured actual positive artifacts.

The fixture directory must be produced by verify.py through its positive
lock/check/build/exe stages, before its mutation stage. It is not a fixture
generator or a substitute for those calls.
"""
import argparse, hashlib, json, subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('target',choices=['arm64','riscv64'])
for n in ('manager','profile','qemu','fixture','receipt'):p.add_argument(n,type=Path)
a=p.parse_args();root=Path(__file__).resolve().parents[2];d=a.fixture.resolve()
q=a.qemu.resolve()/('qemu-aarch64' if a.target=='arm64' else 'qemu-riscv64')
m=a.manager.resolve();flags=['--native-workspace',a.profile.resolve(),'--native-lock-runner',q,'--native-registry',root/f'native-toolchain/experimental/linux-{a.target}/cao-workspace-registry']
env={'PATH':'/nonexistent'};h=lambda b:hashlib.sha256(b).hexdigest()
def call(*cmd,fail=False):
    r=subprocess.run([q,m,*cmd],env=env,capture_output=True,timeout=300)
    assert (r.returncode!=0)==fail,(cmd,r.returncode,r.stderr)
    return r
ws=d/'workspace';reg=d/'registry';lock=d/'lock-1025';native=d/'native-1025'
raw=ws.read_bytes();pkg=reg/'wide';rows=raw.decode().splitlines()
use=[x.split('\t')[3] for x in rows if x.startswith('use\t')]
req=[x for x in rows if x.startswith('require\t')]
frags=[(pkg/'fragments'/f'{n}.cao').read_bytes() for n in use]
expected=('CAO-DEPS-LOCK\t1\nworkspace\t'+h(raw)+'\n'+f'package\twide\t1.0.0\t{h((pkg/"cao.package").read_bytes())}\t{h((pkg/"cao.deps").read_bytes())}\n'+''.join(f'use\twide\t1.0.0\tfragment\t{n}\t{h(b)}\n' for n,b in zip(use,frags))).encode()
assert len(use)==1026 and len(set(use))==8 and len(req)==1024
assert lock.read_bytes()==native.read_bytes()==expected
assert (d/'source-1025.cao').read_bytes()==(d/'native-1025.cao').read_bytes()==b''.join(frags)
app=d/'app-1025';na=d/'native-app-1025'
assert app.read_bytes()==na.read_bytes()
for exe in (app,na):
    assert subprocess.check_output([q,exe],env=env)==b'1\n'
vendor=d/'offline';call('deps-vendor',reg,ws,lock,vendor)
assert (vendor/'cao.resolved').read_bytes()==expected
call('deps-check',vendor,ws,lock)
call('deps-build',vendor,ws,lock,d/'offline.cao')
assert (d/'offline.cao').read_bytes()==b''.join(frags)
denied=d/'denied';denied.write_bytes(raw.replace(b'allow\twrite',b'allow\tpure'));bad=d/'bad'
for f in ([],flags):
    r=call('deps-lock',reg,denied,bad,*f,fail=True)
    assert b'EffectNotAllowed' in r.stderr and use[-1].encode() in r.stderr and not bad.exists()
corrupt=d/'corrupt';corrupt.write_bytes(expected.replace(h(frags[-1]).encode(),b'0'*64))
call('deps-build',reg,ws,corrupt,bad,fail=True);assert not bad.exists()
plan=d/'wide-plan';call('deps-replay-plan',reg,ws,lock,plan)
assert (plan/'build.csp').read_text()=='CSP1\n'+''.join(h(b)+'\n' for b in frags)
assert all((plan/f'{i:03}.cao').read_bytes()==b for i,b in enumerate(frags))
a.receipt.write_text(json.dumps({'target':a.target,'runtime':'QEMU-user','uses':len(use),'distinct_fragments':len(set(use)),'root_requirements':len(req),'workspace_bytes':len(raw),'lock_bytes':len(expected),'source_bytes':len(b''.join(frags)),'lock_sha256':h(expected),'app_sha256':h(app.read_bytes()),'default_native_exact_runtime_output':'1','default_offline_vendor_rebuild':True,'late_effect_default_native_refusals':True,'corrupt_lock_refusal_and_wide_plan_exact':True},indent=2)+'\n')
