#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
bundle, replay, cao = (Path(p).resolve() for p in sys.argv[1:])
bins=bundle/'bin'
integrity=bins/'cao-integrity'
manager=bins/'caolib-x64'
sdk=bundle/'workspace-sdk'
flags=('--native-workspace',sdk,'--native-solver',bins/'cao-workspace-solve',
       '--native-registry',bins/'cao-workspace-registry')
def run(*args,ok=True):
    p=subprocess.run(args,env={'PATH':'/nonexistent'},capture_output=True,timeout=45)
    assert (p.returncode==0)==ok,(args,p.returncode,p.stderr)
    return p.stdout
with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    reg=root/'registry'
    shutil.copytree(sdk/'examples/locked-lib',reg)
    ws=reg/'demo.workspace'
    (reg/'demo.resolved').unlink()
    pack=reg/'example-value'
    dep=pack/'cao.deps'
    emit=reg/'cao-source/cao.deps'
    def fresh(out,ok=True):
        run(replay,'--lock-exact',integrity,reg,ws,out,ok=ok)
        assert not list(root.glob('*.cao-replay.*'))
        if not ok: assert not out.exists()
    def check(tag,expected):
        out,lock,plan=(root/(tag+s) for s in ('','-oracle','-plan'))
        fresh(out)
        run(manager,'deps-lock',reg,ws,lock,*flags)
        assert (out/'cao.resolved').read_bytes()==lock.read_bytes()
        run(manager,'deps-replay-plan',reg,ws,lock,plan,*flags)
        assert all(f.read_bytes()==(plan/f.name).read_bytes() for f in (out/'plan').iterdir())
        app=root/(tag+'-app')
        run(replay,cao,integrity,out/'plan/build.csp',out/'plan',app)
        assert run(app)==expected
        return out
    v1=check('v1',b'*')
    assert sorted(p.name for p in v1.iterdir())==['cao.resolved','plan']
    def break_file(file,new):
        b=file.read_bytes();file.write_bytes(new(b))
        fresh(root/'bad',ok=False)
        file.write_bytes(b)
    break_file(ws,lambda b:b.replace(b'1.0.0',b'^1.0.0'))
    break_file(dep,lambda b:b.replace(b'1.0.0',b'~1.0.0'))
    break_file(ws,lambda b:b.replace(b'1.0.0',b'1.0.0-beta'))
    break_file(ws,lambda b:b.replace(b'1.0.0',b'01.0.0'))
    break_file(dep,lambda b:b.replace(b'1.0.0',b'1.0.9'))
    break_file(ws,lambda b:b.replace(b'use\texample-value',b'require\tcao-source\t1.0.9\nuse\texample-value'))
    emit.write_bytes(b'CAO-DEPS\t1\nrequire\texample-value\t1.0.0\n')
    fresh(root/'bad',ok=False);emit.unlink()
    break_file(pack/'cao.package',lambda b:b.replace(b'example-value',b'wrong-name'))
    frag=pack/'fragments/set.cao'
    break_file(frag,lambda b:b+b'\n')
    break_file(ws,lambda b:b.replace(b'fragment\tset',b'fragment\tmissing'))
    run(replay,'--lock-exact',integrity,reg,ws,v1,ok=False)
    assert sorted(p.name for p in v1.iterdir())==['cao.resolved','plan']
    assert not list(root.glob('*.cao-replay.*'))
    ws.write_bytes(ws.read_bytes().replace(b'CAO-WORKSPACE\t1',b'CAO-WORKSPACE\t2\nallow\twrite'))
    dep.write_bytes(dep.read_bytes().replace(b'CAO-DEPS\t1',b'CAO-DEPS\t2')+b'effect\tfragment\tset\tpure\n')
    emit.write_bytes(b'CAO-DEPS\t2\neffect\tfragment\temit-cell\twrite\n')
    break_file(emit,lambda b:b.replace(b'write',b'spawn'))
    frag.write_bytes(frag.read_bytes()+'草·\n'.encode())
    run(manager,'pack',pack,pack/'cao.index',pack/'new.package')
    (pack/'new.package').replace(pack/'cao.package')
    check('v2',b'+')
print('Native first-lock exact profile: real v1 and v2 locks and plans match caolib byte-for-byte; apps * and +; 12 conflict, cycle, malformed, stale content, effect and no-overwrite refusals.')
