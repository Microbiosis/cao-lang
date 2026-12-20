#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Matching-target locked source replay and executable output, with caolib oracle."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
ENV = {'PATH': '/nonexistent'}
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('qemu_bin_dir', type=Path)
p.add_argument('oracle_manager', type=Path)
p.add_argument('--rebuilt', type=Path)
a = p.parse_args()
manager = a.oracle_manager.resolve()

def run(*cmd, ok=True):
    p = subprocess.run(cmd, env=ENV, capture_output=True, timeout=90)
    if p.returncode != (0 if ok else 1):
        raise RuntimeError((cmd, p.returncode, p.stdout, p.stderr))
    return p.stdout

def setup(reg, strict):
    for name, src, effect in (('base','草·','pure'), ('emit','·艹','write')):
        pkg = reg/name
        (pkg/'fragments').mkdir(parents=True)
        shutil.copyfile(ROOT/'LICENSE',pkg/'LICENSE')
        (pkg/'fragments/part.cao').write_text(src+'\n', encoding='utf-8')
        (pkg/'index').write_text(f'CAO-INDEX\t1\npackage\t{name}\t1.0.0\nfile\tfragment\tpart\n')
        run(manager,'pack',pkg,pkg/'index',pkg/'cao.package')
        if strict or name=='emit':
            (pkg/'cao.deps').write_text(
                ('CAO-DEPS\t2\neffect\tfragment\tpart\t'+effect+'\n' if strict else 'CAO-DEPS\t1\n') +
                ('require\tbase\t1.0.0\n' if name=='emit' else '')
            )
    (reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tbase\t1.0.0\tbase\npackage\temit\t1.0.0\temit\n')
    ws=reg/'workspace'
    ws.write_text(('CAO-WORKSPACE\t2\nallow\twrite\n' if strict else 'CAO-WORKSPACE\t1\n') +
        'require\temit\t1.0.0\nuse\tbase\tfragment\tpart\nuse\temit\tfragment\tpart\n')
    return ws

def compare(left, right):
    def tree(path):
        return {p.name:p.read_bytes() for p in path.iterdir()}
    assert tree(left) == tree(right), (tree(left),tree(right))

for target, isa in (('arm64','aarch64'),('riscv64','riscv64')):
    qemu = a.qemu_bin_dir.resolve()/f'qemu-{isa}'
    tool = ((a.rebuilt.resolve()/f'cao-workspace-replay-{target}') if a.rebuilt else
        ROOT/f'native-toolchain/experimental/linux-{target}/cao-workspace-replay')
    integrity = ROOT/f'linux-{target}/cao'
    compiler = ROOT/f'bootstrap/linux-{target}/cao'
    dispatch = (qemu,tool,'--runner',qemu)
    other = 'riscv64' if target=='arm64' else 'arm64'
    wrong_integrity = ROOT/f'linux-{other}/cao'
    wrong_compiler = ROOT/f'bootstrap/linux-{other}/cao'
    for strict in (False,True):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            reg=root/'registry'
            ws=setup(reg,strict)
            lock, oracle, plan, fresh, app, bad = (root/x for x in
                ('lock','oracle','snapshots','fresh','app','bad'))
            run(manager,'deps-lock',reg,ws,lock)
            run(manager,'deps-replay-plan',reg,ws,lock,oracle)
            assert (oracle/'cao.resolved').read_bytes()==lock.read_bytes()
            (oracle/'cao.resolved').unlink()
            lock_cmd=(*dispatch,'--locked',integrity,reg,ws,lock)
            run(*lock_cmd,plan)
            compare(plan, oracle)
            run(*dispatch,'--lock-exact',integrity,reg,ws,fresh)
            assert (fresh/'cao.resolved').read_bytes()==lock.read_bytes()
            compare(fresh/'plan',plan)
            run(*lock_cmd,plan,ok=False)
            compare(plan,oracle)
            run(*dispatch,'--locked',wrong_integrity,reg,ws,lock,bad,ok=False)
            frag=reg/'base/fragments/part.cao'
            original=frag.read_bytes()
            frag.write_bytes(original+'草·\n'.encode())
            run(*lock_cmd,bad,ok=False)
            run(manager,'pack',reg/'base',reg/'base/index',root/'new.package')
            (root/'new.package').replace(reg/'base/cao.package')
            updated=root/'updated'
            run(*dispatch,'--lock-exact',integrity,reg,ws,updated)
            new_plan=updated/'plan'
            # Both reserved snapshots must remain sufficient without the package store.
            shutil.rmtree(reg)
            run(*dispatch,wrong_compiler,integrity,plan/'build.csp',plan,bad,ok=False)
            for suffix, snap, expected in (('',plan,b'\x01'),('-fresh',new_plan,b'\x02')):
                dst=Path(str(app)+suffix)
                args=(*dispatch,compiler,integrity,snap/'build.csp',snap)
                duplicate=root/'direct'
                source=root/'merged.cao'
                source.write_bytes((snap/'000.cao').read_bytes()+(snap/'001.cao').read_bytes())
                run(qemu,compiler,source,duplicate)
                run(*args,dst)
                assert run(qemu,dst)==expected
                assert dst.read_bytes()==duplicate.read_bytes()
                print(target, 'format', 2 if strict else 1, suffix or 'original',
                      'stdout',expected.hex(),'image',hashlib.sha256(dst.read_bytes()).hexdigest(),flush=True)
                run(*args,dst,ok=False)
                assert dst.read_bytes()==duplicate.read_bytes()
                duplicate.unlink()
                part=snap/'000.cao'
                part.write_bytes(part.read_bytes()+b'\n')
                run(*args,bad,ok=False)
            assert not bad.exists() and not list(root.glob('*.cao-replay.*'))
print('16 rejection cases per target; both dependency-lock formats match caolib.')
