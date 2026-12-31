#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Re-emit same ordered source inputs from a real exported cross-target plan."""
import argparse, hashlib,json,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('target',choices=['arm64','riscv64'])
for n in ('sdk','qemu','fixture','receipt'):p.add_argument(n,type=Path)
a=p.parse_args();d=a.fixture.resolve();sdk=a.sdk.resolve();q=a.qemu.resolve()/('qemu-aarch64' if a.target=='arm64' else 'qemu-riscv64');env={'PATH':'/nonexistent'}
h=lambda b:hashlib.sha256(b).hexdigest()
base=(q,sdk/'cao-workspace-replay','--runner',q)
def run(*args):
 r=subprocess.run([*base,*args],env=env,capture_output=True,timeout=900)
 assert r.returncode==0,(r.returncode,r.stderr)
raw=(d/'lock-1026').read_bytes();rows=[l.decode().split('\t') for l in raw.splitlines() if l.startswith(b'use\t')]
assert len(rows)==1026
src=[d/'registry'/r[1]/'fragments'/f'{r[4]}.cao' for r in rows]
assert all(h(p.read_bytes())==r[-1] for p,r in zip(src,rows))
dest=d/'manual'
run('--author',sdk/'cao-workspace-integrity',dest,*src)
plan=b'CSP1\n'+b''.join(r[-1].encode()+b'\n' for r in rows)
assert (dest/'build.csp').read_bytes()==plan and len(list(dest.glob('*.cao')))==len(rows)
assert all((dest/f'{i:03}.cao').read_bytes()==p.read_bytes() for i,p in enumerate(src))
app=d/'manual-app';run(sdk/'compiler',sdk/'cao-workspace-integrity',dest/'build.csp',dest,app)
assert subprocess.check_output([q,app],env=env)==b'1\n'
assert not list(d.rglob('*.cao-replay.*'))
a.receipt.write_text(json.dumps({'target':a.target,'uses':len(rows),'plan_sha256':h(plan),'app_sha256':h(app.read_bytes()),'native_author_replay_exact':True,'runtime_output':'1'},indent=2)+'\n')
