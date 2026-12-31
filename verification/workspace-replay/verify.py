#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Use caolib once to export a real lock; replay uses only three Cao tools."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

bundle, tools = [Path(p).resolve() for p in sys.argv[1:]]
sdk = bundle/'workspace-sdk'
demo = sdk/'examples/locked-lib'
bins = bundle/'bin'
manager = bins/'caolib-x64'
flags = ('--native-workspace', sdk, '--native-solver', bins/'cao-workspace-solve',
         '--native-registry', bins/'cao-workspace-registry')
env = {'PATH':'/nonexistent'}
def call(*args, ok=True):
    p = subprocess.run(args, env=env, capture_output=True, timeout=30)
    assert (p.returncode == 0) == ok, (args,p.returncode,p.stderr)
    return p.stdout

with tempfile.TemporaryDirectory() as temp:
    base = Path(temp)
    author, runtime = base/'author', base/'runtime'
    author.mkdir(); runtime.mkdir()
    registry = author/'registry'
    shutil.copytree(demo, registry)
    locked, workspace = registry/'demo.resolved', registry/'demo.workspace'
    plan, ordinary = author/'plan', author/'ordinary'
    call(manager,'deps-replay-plan',registry,workspace,locked,plan,*flags)
    call(manager,'deps-exe',registry,workspace,locked,sdk,ordinary,*flags)
    assert call(ordinary)==b'*'
    call(manager,'deps-replay-plan',registry,workspace,locked,plan,*flags,ok=False)
    assert not list(author.glob('.caolib-replay-*'))
    # Capture a lock-bound snapshot and copy only replay prerequisites.
    isolated = runtime/'plan'
    shutil.copytree(plan, isolated)
    for src, name in [(tools/'cao-workspace-replay','replay'),(tools/'cao' if (tools/'cao').exists() else sdk/'bootstrap/linux-x64/cao','cao'),(bins/'cao-integrity','integrity')]:
        shutil.copyfile(src,runtime/name)
        (runtime/name).chmod(0o700)
    expected = ['CSP1', *(hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in sorted(isolated.glob('*.cao')))]
    assert (isolated/'build.csp').read_text().splitlines()==expected
    replay = (runtime/'replay', runtime/'cao', runtime/'integrity')
    audit = isolated/'build.csp'
    tail = (audit, isolated)
    dest = runtime/'app'
    assert sorted(p.name for p in runtime.iterdir()) == ['cao','integrity','plan','replay']
    call(*replay,*tail,dest)
    assert dest.read_bytes()==ordinary.read_bytes() and call(dest)==b'*'
    # Explicit native author and replay need neither the manager nor its registry.
    # Use the already known order, not a second dependency resolution.
    manual = runtime/'manual'
    fragments = sorted(isolated.glob('*.cao'))
    native_author = (replay[0],'--author',replay[2])
    call(*native_author,manual,*fragments)
    assert sorted(p.name for p in manual.iterdir()) == ['%03d.cao' % k for k in range(len(fragments))]+['build.csp']
    assert (manual/'build.csp').read_bytes()==audit.read_bytes()
    manual_app = runtime/'manual-app'
    call(*replay,manual/'build.csp',manual,manual_app)
    assert manual_app.read_bytes()==ordinary.read_bytes() and call(manual_app)==b'*'
    edited_inputs = runtime/'edited-inputs'
    shutil.copytree(isolated,edited_inputs)
    changed_fragments = sorted(edited_inputs.glob('*.cao'))
    changed_fragments[0].write_bytes(changed_fragments[0].read_bytes()+'草·\n'.encode())
    custom = runtime/'custom-plan'
    call(*native_author,custom,*changed_fragments)
    shutil.rmtree(edited_inputs)
    custom_app = runtime/'custom-app'
    call(*replay,custom/'build.csp',custom,custom_app)
    assert call(custom_app)==b'+'
    call(*native_author,manual,*fragments,ok=False)
    assert (manual/'build.csp').read_bytes()==audit.read_bytes()
    failed = runtime/'failed-author'
    call(*native_author,failed,ok=False)
    wide_author=runtime/"above-old-cap"
    call(*native_author,wide_author,*([fragments[0]]*129))
    assert len(list(wide_author.iterdir()))==130
    call(*native_author,failed,*fragments,runtime/'missing',ok=False)
    link = runtime/'author-fragment-link'
    link.symlink_to(fragments[0])
    call(*native_author,failed,fragments[0],link,ok=False)
    fifo = runtime/'author-fragment-fifo'
    os.mkfifo(fifo)
    call(*native_author,failed,fifo,ok=False)
    over = runtime/'author-oversize'
    with over.open('wb') as f:
        f.truncate(4*1024*1024+1)
    bigplan=runtime/'past-old-author-cap'
    call(*native_author,bigplan,over)
    assert (bigplan/'000.cao').read_bytes()==over.read_bytes()
    assert (bigplan/'build.csp').read_text().splitlines()==['CSP1',hashlib.sha256(over.read_bytes()).hexdigest()]
    occupied = runtime/'author-dangling'
    occupied.symlink_to(failed)
    call(*native_author,occupied,*fragments,ok=False)
    assert occupied.is_symlink() and not failed.exists()
    call(replay[0],'--author','/bin/true',failed,*fragments,ok=False)
    call(*native_author,failed,'relative.cao',ok=False)
    assert not failed.exists()
    maxplan = runtime/'max-plan'
    call(*native_author,maxplan,*([fragments[0]]*128))
    assert len(list(maxplan.iterdir())) == 129
    assert (maxplan/'build.csp').read_text().splitlines() == ['CSP1'] + [hashlib.sha256(fragments[0].read_bytes()).hexdigest()]*128
    assert not list(runtime.glob('*.cao-replay.*'))
    call(*replay,*tail,dest,ok=False)
    assert dest.read_bytes()==ordinary.read_bytes()
    bad = runtime/'bad'
    fragment = isolated/'000.cao'
    saved = fragment.read_bytes()
    fragment.write_bytes(saved+b'\n')
    call(*replay,*tail,bad,ok=False); assert not bad.exists()
    fragment.unlink()
    fragment.symlink_to(runtime/'cao')
    call(*replay,*tail,bad,ok=False); assert not bad.exists()
    fragment.unlink(); fragment.write_bytes(saved)
    dangling = runtime/'dangling'
    dangling.symlink_to(bad)
    call(*replay,*tail,dangling,ok=False); assert dangling.is_symlink() and not bad.exists()
    call(replay[0],'/bin/true',replay[2],*tail,bad,ok=False); assert not bad.exists()
    src = audit.read_bytes()
    audit.write_bytes(src[:-1])
    call(*replay,*tail,bad,ok=False); assert not bad.exists()
    audit.write_bytes(src)
    # Relock a real edited provider and replay its new lock-bound snapshot.
    provider = registry/'example-value'
    fragment = provider/'fragments/set.cao'
    fragment.write_bytes(fragment.read_bytes()+'草·\n'.encode())
    call(manager,'pack',provider,provider/'cao.index',provider/'new.package')
    (provider/'new.package').replace(provider/'cao.package')
    call(manager,'deps-replay-plan',registry,workspace,locked,author/'stale',*flags,ok=False)
    assert not (author/'stale').exists()
    new_lock,new_plan=author/'new.lock',author/'new-plan'
    call(manager,'deps-lock',registry,workspace,new_lock,*flags)
    call(manager,'deps-replay-plan',registry,workspace,new_lock,new_plan,*flags)
    renewed=runtime/'renewed'
    shutil.copytree(new_plan,renewed)
    changed=runtime/'changed'
    call(*replay,renewed/'build.csp',renewed,changed)
    assert call(changed)==b'+'
    assert not list(runtime.glob('*.cao-replay.*'))
print('Ordinary lock export -> isolated replay, no caolib, empty PATH: executable byte-identical, stdout *. Tamper, symlink, duplicate output, incomplete frame and empty compiler rejected. Stale source lock rejected, re-lock and native replay emitted +.')

print('Native explicit ordered-source plan author matched manager digest plan and native application bytes. Edited explicit inputs and 128/129-fragment boundary passed; malformed author requests failed without a final plan.')
