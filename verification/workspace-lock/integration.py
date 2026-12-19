#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the real caolib CLI with the Cao lock writer."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import os

p=argparse.ArgumentParser()
p.add_argument('manager',type=Path)
p.add_argument('writer',type=Path)
p.add_argument('--comparator',type=Path)
p.add_argument('--effects',type=Path)
p.add_argument('--runner',type=Path)
p.add_argument('--negative-helper-tests',action='store_true')
a=p.parse_args()
root=Path(__file__).resolve().parents[2]
manager=([a.runner.resolve()] if a.runner else [])+[a.manager.resolve()]
suffix=['--native-lock-writer',a.writer.resolve()]
if a.runner:
    suffix+=['--native-lock-runner',a.runner.resolve()]
env={'PATH':'/nonexistent'}
def invoke(*args, writer=True, ok=True, expected=None):
    mode=suffix if writer is True else writer if writer else []
    if writer is True and a.comparator and args[0] != "deps-lock":
        mode=["--native-lock-compare",a.comparator.resolve(),*mode]
    if writer is True and a.effects:
        mode=["--native-effects",a.effects.resolve(),*mode]
    res=subprocess.run([*manager,*args,*mode],env=env,capture_output=True,timeout=120)
    assert (res.returncode==0)==ok,(args,res.returncode,res.stderr)
    if expected is not None:
        assert expected in res.stderr,(expected,res.stderr)
    assert not list(base.glob('.caolib-lock-writer-*'))
    return res
with tempfile.TemporaryDirectory() as d:
    base=Path(d)
    package=base/'lib'
    (package/'fragments').mkdir(parents=True)
    (package/'LICENSE').write_bytes((root/'LICENSE').read_bytes())
    fragment='草·？艹\n'.encode()
    (package/'fragments'/'one.cao').write_bytes(fragment)
    index=package/'index'
    index.write_text('CAO-INDEX\t1\npackage\talpha\t1.0.0\nfile\tfragment\tone\n')
    invoke('pack',package,index,package/'cao.package',writer=False)
    (base/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\talpha\t1.0.0\tlib\n')
    workspace=base/'workspace'
    lock=base/'lock'
    ordinary=base/'ordinary'
    for strict in (False,True):
        meta=package/'cao.deps'
        selected='require\talpha\t1.0.0\nuse\talpha\tfragment\tone\n'
        if strict:
            meta.write_text('CAO-DEPS\t2\neffect\tfragment\tone\twrite\n')
        workspace.write_text(('CAO-WORKSPACE\t2\nallow\twrite\n' if strict else 'CAO-WORKSPACE\t1\n')+selected)
        invoke('deps-lock',base,workspace,ordinary,writer=False)
        invoke('deps-lock',base,workspace,lock)
        saved=lock.read_bytes()
        assert saved==ordinary.read_bytes()
        invoke('deps-check',base,workspace,lock)
        composed=base/f'{strict}.cao'
        invoke('deps-build',base,workspace,lock,composed)
        assert composed.read_bytes().strip()==fragment.strip()
        vendor=base/f'vendor-{strict}'
        invoke('deps-vendor',base,workspace,lock,vendor)
        invoke('deps-check',vendor,vendor/'cao.workspace',vendor/'cao.resolved')
        if not a.runner:
            exe=base/f'exe-{strict}'
            invoke('deps-exe',base,workspace,lock,root,exe)
            assert subprocess.check_output([exe],env=env)==b'1\n'
        invoke('deps-lock',base,workspace,lock,ok=False)
        assert lock.read_bytes()==saved
        lock.write_bytes(saved.replace(b'\tfragment\t',b'\ttool\t'))
        invoke('deps-check',base,workspace,lock,ok=False,expected=b'DependencyLockMismatch')
        if a.comparator:
            # Only a same-size use hash mutation, so the frame reaches the comparator.
            idx=len(saved)-2
            lock.write_bytes(saved[:idx]+(b'0' if saved[idx:idx+1]!=b'0' else b'1')+saved[idx+1:])
            invoke('deps-check',base,workspace,lock,ok=False,expected=b'DependencyLockMismatch')
            stale_output=base/'invalid.cao'
            invoke('deps-build',base,workspace,lock,stale_output,ok=False)
            assert not stale_output.exists()
            lock.write_bytes(saved)
            no_comparator=base/'nonexistent-comparator'
            invoke('deps-check',base,workspace,lock,writer=['--native-lock-compare',no_comparator,*suffix],ok=False)
        lock.unlink()
        ordinary.unlink()
    if a.effects:
        blocked=base/'blocked'
        workspace.write_text('CAO-WORKSPACE\t2\nallow\tpure\n'+selected)
        invoke('deps-lock',base,workspace,blocked,ok=False,expected=b'requires write')
        assert not blocked.exists()
        meta.unlink()
        invoke('deps-lock',base,workspace,blocked,ok=False,expected=b'MissingEffectDeclaration')
        assert not blocked.exists()
        meta.write_text('CAO-DEPS\t2\neffect\tfragment\tone\twrite\n')
        workspace.write_text('CAO-WORKSPACE\t2\nallow\twrite\n'+selected)
        invoke('deps-lock',base,workspace,blocked,writer=[
            '--native-effects',base/'missing-native-check',*suffix],ok=False)
        assert not blocked.exists()
        if a.negative_helper_tests:
            helper=base/'effect-helper'
            for result,status in ((b'\xa8',0),(b'\xa8\x02\x01',0),(b'\xa8\x01\x05',0),
                                  (b'\xa8\0\0',1)):
                helper.write_text('#!/usr/bin/python3\nimport sys\nsys.stdout.buffer.write('+
                                  repr(result)+f')\nraise SystemExit({status})\n')
                os.chmod(helper,0o700)
                invoke('deps-lock',base,workspace,blocked,
                       writer=['--native-effects',helper,*suffix],ok=False)
                assert not blocked.exists()
        print('Native effect gate accepted strict locks, rejected missing declarations and denied effects.')
    if a.negative_helper_tests:
        assert a.runner is None
        valid=base/'good'
        invoke('deps-lock',base,workspace,valid)
        full=valid.read_bytes()
        fail=base/'must-not-exist'
        for contents in (None,b'',full,full+b'\xa8\xa8',full+b'\t\n\xa8',
                         full.replace(b'\tfragment\t',b'\ttool\t')+b'\xa8',
                         full.replace(b'1.0.0',b'1.0.1',1)+b'\xa8',
                         full.replace(b'workspace\t',b'workspace\t1',1)+b'\xa8',
                         b'X'*65537+b'\xa8'):
            helper=base/'test-helper'
            if contents is not None:
                helper.write_text('#!/usr/bin/python3\nimport sys\nsys.stdout.buffer.write('+repr(contents)+')\n')
                os.chmod(helper,0o700)
            invoke('deps-lock',base,workspace,fail,writer=['--native-lock-writer',helper],ok=False)
            assert not fail.exists()
        helper.write_text('#!/usr/bin/python3\nimport sys\nsys.stdout.buffer.write('+repr(full+b'\xa8')+')\nraise SystemExit(1)\n')
        invoke('deps-lock',base,workspace,fail,writer=['--native-lock-writer',helper],ok=False,expected=b'NativeBuildFailed')
        assert not fail.exists()
        invoke('deps-lock',base,workspace,fail,writer=['--native-lock-writer','relative'],ok=False,expected=b'TrustedLockWriterMustBeAbsolute')
        assert not fail.exists()
        if a.comparator:
            invoke('deps-check',base,workspace,valid,
                   writer=['--native-lock-compare',a.comparator.resolve()],ok=False)
            for result,status in ((b'',0),(b'\xa8\xa8',0),(b'\xa8',1)):
                helper.write_text('#!/usr/bin/python3\nimport sys\nsys.stdout.buffer.write('+
                                  repr(result)+f')\nraise SystemExit({status})\n')
                invoke('deps-build',base,workspace,valid,fail,
                       writer=['--native-lock-compare',helper,*suffix],ok=False)
                assert not fail.exists()
if a.comparator:
    comparator=([a.runner.resolve()] if a.runner else [])+[a.comparator.resolve()]
    def frame(a,b):
        assert len(a)==len(b)
        result=bytearray(b'CLC1')
        for i in range(0,len(a),255):
            left,right=a[i:i+255],b[i:i+255]
            result.append(len(left))
            result.extend(byte for pair in zip(left,right) for byte in pair)
        return result+b'\0\xa5'
    def compare(data, passed):
        r=subprocess.run(comparator,input=data,env=env,capture_output=True,timeout=30,check=True)
        assert r.stdout==(b'\xa8' if passed else b''),(len(data),r.stdout)
    value=(b'alpha\t1.0.0\n'*24)
    sample=frame(value,value)
    compare(sample,True)
    long=b'X'*65536
    compare(frame(long,long),True)
    for i in range(len(sample)):
        compare(sample[:i],False)
    for idx in (0,254,255,len(value)-1):
        for replacement in (0,ord('Z')):
            changed=value[:idx]+bytes([replacement])+value[idx+1:]
            assert changed!=value
            compare(frame(value,changed),False)
    print(f'Native lock comparator accepted 64 KiB and refused {len(sample)} truncations plus mutations.')
print('Native lock input and bytes exercised through lock/check/build/vendor; no silent fallback.')
if not a.runner:
    print('Ordinary and strict-policy executables ran with the native writer selected.')
if a.negative_helper_tests:
    print('Missing/relative helper, nonzero exit, oversized output, invalid receipts/rows, and stale locks rejected.')
