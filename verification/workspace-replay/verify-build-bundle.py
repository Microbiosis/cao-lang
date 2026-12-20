#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

bundle, driver, replay, cao=(Path(p).resolve() for p in sys.argv[1:])
bins=bundle/'bin'
manager=bins/'caolib-x64'
sdk=bundle/'workspace-sdk'
flags=('--native-workspace',sdk,'--native-solver',bins/'cao-workspace-solve',
       '--native-registry',bins/'cao-workspace-registry')
def run(*args,ok=True):
    p=subprocess.run(args,env={'PATH':'/nonexistent'},capture_output=True,timeout=45)
    assert (p.returncode==0)==ok,(args,p.returncode,p.stderr)
    return p.stdout

with tempfile.TemporaryDirectory(prefix='cao isolated ') as temp:
    root=Path(temp)
    native=root/'native only'
    native.mkdir()
    for src,name in ((driver,'build'),(replay,'replay'),(cao,'cao'),(bins/'cao-integrity','integrity')):
        shutil.copyfile(src,native/name)
        (native/name).chmod(0o700)
    exe,rp,compiler,integrity=(native/name for name in ('build','replay','cao','integrity'))
    reg=root/'registry'
    shutil.copytree(sdk/'examples/locked-lib',reg)
    ws=reg/'demo.workspace'
    (reg/'demo.resolved').unlink()
    stdlib=reg/'cao-source/cao.deps'
    third=reg/'example-value/cao.deps'
    ws.write_bytes(ws.read_bytes().replace(b'CAO-WORKSPACE\t1',b'CAO-WORKSPACE\t2\nallow\twrite'))
    stdlib.write_bytes(b'CAO-DEPS\t2\neffect\tfragment\temit-cell\twrite\n')
    third.write_bytes(third.read_bytes().replace(b'CAO-DEPS\t1',b'CAO-DEPS\t2')+b'effect\tfragment\tset\tpure\n')
    fresh=root/'new exact'
    run(exe,'--exact',rp,compiler,integrity,reg,ws,fresh)
    assert sorted(f.name for f in fresh.iterdir())==['app','cao.resolved','plan']
    oracle=root/'oracle'
    run(manager,'deps-lock',reg,ws,oracle,*flags)
    plain=root/'ordinary'
    run(manager,'deps-exe',reg,ws,oracle,sdk,plain,*flags)
    assert (fresh/'cao.resolved').read_bytes()==oracle.read_bytes()
    assert (fresh/'app').read_bytes()==plain.read_bytes() and run(fresh/'app')==b'*'

    # A range still needs the existing resolver once, but the native locked
    # build must accept its approved result without invoking the resolver.
    ws.write_bytes(ws.read_bytes().replace(b'example-value\t1.0.0',b'example-value\t^1.0.0'))
    lock=root/'range-approved'
    run(manager,'deps-lock',reg,ws,lock,*flags)
    locked=root/'approved range'
    run(exe,'--locked',rp,compiler,integrity,reg,ws,lock,locked)
    assert (locked/'cao.resolved').read_bytes()==lock.read_bytes()
    assert (locked/'app').read_bytes()==plain.read_bytes() and run(locked/'app')==b'*'
    before={path.relative_to(locked):path.read_bytes() for path in locked.rglob('*') if path.is_file()}
    bad=root/'bad'
    run(exe,'--exact',rp,compiler,integrity,reg,ws,bad,ok=False)
    run(exe,'--locked',rp,compiler,integrity,reg,ws,oracle,bad,ok=False)
    run(exe,'--locked',rp,'/bin/true',integrity,reg,ws,lock,bad,ok=False)
    run(exe,'--locked',rp,compiler,'/bin/true',reg,ws,lock,bad,ok=False)
    run(exe,'--locked',rp,compiler,integrity,reg,ws,lock,locked,ok=False)
    link=root/'dangling'
    link.symlink_to(bad)
    run(exe,'--locked',rp,compiler,integrity,reg,ws,lock,link,ok=False)
    assert link.is_symlink() and not bad.exists()
    assert before=={path.relative_to(locked):path.read_bytes() for path in locked.rglob('*') if path.is_file()}
    assert not list(root.glob('*.cao-replay.*'))
    shutil.rmtree(reg)
    assert run(locked/'app')==b'*'
print('Native one-call bundle: exact first lock or approved range lock, format 2, real caolib lock/app match; six refusals, atomic no-overwrite, empty PATH and no manager in isolated runtime.')
