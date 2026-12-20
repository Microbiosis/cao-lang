#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare trusted format-2 recovery with caolib and verify no effect bypass."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

bundle, replay, cao = (Path(p).resolve() for p in sys.argv[1:])
bin_dir=bundle/'bin'
sdk=bundle/'workspace-sdk'
manager=bin_dir/'caolib-x64'
integrity=bin_dir/'cao-integrity'
flags=('--native-workspace',sdk,'--native-solver',bin_dir/'cao-workspace-solve',
       '--native-registry',bin_dir/'cao-workspace-registry')
def run(*args,ok=True):
    p=subprocess.run(args,env={'PATH':'/nonexistent'},capture_output=True,timeout=45)
    assert (p.returncode==0)==ok,(args,p.returncode,p.stderr)
    return p.stdout
def digest(b):
    return sha256(b).hexdigest().encode()
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    registry=root/'registry'
    shutil.copytree(sdk/'examples/locked-lib',registry)
    ws=registry/'demo.workspace'
    lock=root/'approved.resolved'
    src=registry/'cao-source/cao.deps'
    val=registry/'example-value/cao.deps'
    ws.write_bytes(ws.read_bytes().replace(b'CAO-WORKSPACE\t1\n', b'CAO-WORKSPACE\t2\nallow\tread,write\n'))
    src.write_bytes(b'CAO-DEPS\t2\neffect\tfragment\temit-cell\twrite\n')
    val.write_bytes(val.read_bytes().replace(b'CAO-DEPS\t1\n',b'CAO-DEPS\t2\n')+b'effect\tfragment\tset\tpure\n')
    run(manager,'deps-lock',registry,ws,lock,*flags)
    old=root/'oracle'
    run(manager,'deps-replay-plan',registry,ws,lock,old,*flags)
    ordinary=root/'ordinary'
    run(manager,'deps-exe',registry,ws,lock,sdk,ordinary,*flags)
    def recover(output,ok=True):
        run(replay,'--locked',integrity,registry,ws,lock,output,ok=ok)
        if not ok: assert not output.exists() and not list(root.glob('*.cao-replay.*'))
    plan=root/'plan'
    recover(plan)
    assert all(f.read_bytes()==(old/f.name).read_bytes() for f in plan.iterdir())
    output=root/'app'
    run(replay,cao,integrity,plan/'build.csp',plan,output)
    assert output.read_bytes()==ordinary.read_bytes() and run(output)==b'*'
    bad=root/'bad'
    def change(file,new,rebind):
        before,temp_lock=file.read_bytes(),lock.read_bytes()
        file.write_bytes(new(before))
        if rebind:
            original=digest(before)
            assert temp_lock.count(original)==1
            lock.write_bytes(temp_lock.replace(original,digest(file.read_bytes())))
        recover(bad,ok=False)
        file.write_bytes(before); lock.write_bytes(temp_lock)
    change(ws,lambda b:b.replace(b'allow\tread,write',b'allow\tread'),False)
    change(ws,lambda b:b.replace(b'allow\tread,write',b'allow\tread'),True)
    change(ws,lambda b:b.replace(b'allow\tread,write',b'allow\tread,read'),True)
    change(ws,lambda b:b.replace(b'allow\tread,write\n',b''),True)
    change(src,lambda b:b.replace(b'\twrite\n',b'\tspawn\n'),True)
    change(src,lambda b:b.replace(b'\twrite\n',b'\twrite,\n'),True)
    change(src,lambda b:b.replace(b'\twrite\n',b'\twrite,write\n'),True)
    change(src,lambda b:b.replace(b'\twrite\n',b'\tpure,read\n'),True)
    change(src,lambda b:b.replace(b'\twrite\n',b'\tread,\n'),True)
    change(src,lambda b:b.splitlines(keepends=True)[0],True)
    change(src,lambda b:b+b'\n'.join(b.splitlines()[1:])+b'\n',True)
    orig=lock.read_bytes()
    lines=orig.splitlines(keepends=True)
    lock.write_bytes(b''.join(lines[:-2]+lines[-2:][::-1]))
    recover(bad,ok=False)
    lock.write_bytes(b''.join(lines[:-1]))
    recover(bad,ok=False)
    lock.write_bytes(orig)
    # Newly approved declaration + order survives removal of registry at replay.
    ws.write_bytes(ws.read_bytes().replace(b'allow\tread,write',b'allow\tread,write,spawn'))
    src.write_bytes(src.read_bytes().replace(b'\twrite\n',b'\twrite,spawn\n'))
    run(manager,'deps-lock',registry,ws,root/'renewed.resolved',*flags)
    lock.write_bytes((root/'renewed.resolved').read_bytes())
    fresh=root/'fresh'
    recover(fresh)
    shutil.rmtree(registry)
    run(replay,cao,integrity,fresh/'build.csp',fresh,root/'fresh-app')
    assert run(root/'fresh-app')==b'*'
print('Format-2 native recovery matches real manager plan and executable. Coverage: pure and write allowed; 13 stale/budget/declaration/order refusals; newly approved combined write,spawn plan replays without registry.')
