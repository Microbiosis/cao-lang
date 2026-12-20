#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Recover exact ordered snapshots using approved, ordinary format-1 locks."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

bundle, replay, cao = map(lambda p: Path(p).resolve(), sys.argv[1:])
integrity = bundle/'bin/cao-integrity'
demo = bundle/'workspace-sdk/examples/locked-lib'
sdk = bundle/'workspace-sdk'
manager = bundle/'bin/caolib-x64'
flags = ('--native-workspace',sdk,'--native-solver',bundle/'bin/cao-workspace-solve',
         '--native-registry',bundle/'bin/cao-workspace-registry')
def run(*args, success=True):
    p = subprocess.run(args, env={'PATH':'/nonexistent'}, capture_output=True, timeout=45)
    assert (p.returncode==0)==success, (args,p.returncode,p.stderr)
    return p.stdout
with tempfile.TemporaryDirectory() as root:
    root=Path(root)
    registry=root/'registry'
    shutil.copytree(demo,registry)
    workspace,lock = registry/'demo.workspace',registry/'demo.resolved'
    plan,oracle,app,ordinary = [root/p for p in ('plan','oracle','app','ordinary')]
    run(manager,'deps-replay-plan',registry,workspace,lock,oracle,*flags)
    run(manager,'deps-exe',registry,workspace,lock,sdk,ordinary,*flags)
    def recover(out,success=True):
        run(replay,'--locked',integrity,registry,workspace,lock,out,success=success)
        if not success: assert not out.exists() and not list(root.glob('*.cao-replay.*'))
    recover(plan)
    for file in plan.iterdir():
        assert file.read_bytes()==(oracle/file.name).read_bytes()
    assert len(list(plan.iterdir()))==3
    run(replay,cao,integrity,plan/'build.csp',plan,app)
    assert run(app)==b'*' and app.read_bytes()==ordinary.read_bytes()
    def tamper(path,make):
        original=path.read_bytes()
        path.write_bytes(make(original))
        recover(root/'failed',success=False)
        path.write_bytes(original)
    value=registry/'example-value'
    fragment=value/'fragments/set.cao'
    edited=lambda b:b+'草·\n'.encode()
    for f in (workspace,value/'cao.package',value/'cao.deps',fragment):
        tamper(f,lambda b:b+b'\n')
    tamper(lock,lambda b:b[:-1])
    tamper(lock,lambda b:b.replace(b'\tfragment\t',b'\tobject\t'))
    tamper(lock,lambda b:b.replace(b'CAO-DEPS-LOCK\t1',b'CAO-DEPS-LOCK\t2'))
    wd,ld=workspace.read_bytes(),lock.read_bytes()
    v2=wd.replace(b'CAO-WORKSPACE\t1',b'CAO-WORKSPACE\t2')
    workspace.write_bytes(v2)
    lock.write_bytes(ld.replace(sha256(wd).hexdigest().encode(),sha256(v2).hexdigest().encode()))
    recover(root/'failed',success=False)
    workspace.write_bytes(wd); lock.write_bytes(ld)
    reg=registry/'cao.registry'
    tamper(reg,lambda b:b+b.splitlines(keepends=True)[1])
    tamper(reg,lambda b:b.replace(b'\t1.0.0\tcao-source\n',b'\t1.0.0\t../cao-source\n'))
    absent=registry/'cao-source/cao.deps'
    absent.write_text('CAO-DEPS\t1\n')
    recover(root/'failed',success=False)
    absent.unlink()
    original_dir=registry/'original'
    value.rename(original_dir)
    value.symlink_to(original_dir,target_is_directory=True)
    recover(root/'failed',success=False)
    value.unlink(); original_dir.rename(value)
    run(replay,'--locked',integrity,registry,workspace,lock,plan,success=False)
    assert (plan/'build.csp').read_bytes()==(oracle/'build.csp').read_bytes()
    fragment.write_bytes(edited(fragment.read_bytes()))
    run(manager,'pack',value,value/'cao.index',value/'new.package')
    (value/'new.package').replace(value/'cao.package')
    recover(root/'failed',success=False)
    newlock=root/'fresh.resolved'
    run(manager,'deps-lock',registry,workspace,newlock,*flags)
    fresh=root/'fresh'
    run(replay,'--locked',integrity,registry,workspace,newlock,fresh)
    # The fresh plan alone is now sufficient; the entire input store is gone.
    shutil.rmtree(registry)
    rebuilt=root/'fresh-app'
    run(replay,cao,integrity,fresh/'build.csp',fresh,rebuilt)
    assert run(rebuilt)==b'+'
    assert not list(root.glob('*.cao-replay.*'))
print('Format-1 native lock recovery: plan and executable match caolib byte-for-byte; stale lock and 13 other refusals; fresh approved lock replays + without original registry.')
