#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise one-call native bundle creation with matching Linux targets in QEMU."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]
P=argparse.ArgumentParser(description=__doc__)
P.add_argument('bundle',type=Path)
P.add_argument('qemu_bin_dir',type=Path)
P.add_argument('--rebuilt',type=Path)
A=P.parse_args()
ORACLE=A.bundle.resolve()/'bin/caolib-x64'
DEMO=A.bundle.resolve()/'workspace-sdk/examples/locked-lib'
ENV={'PATH':'/nonexistent'}

def run(*args,ok=True):
    completed=subprocess.run(args,env=ENV,capture_output=True,timeout=120)
    assert completed.returncode==(0 if ok else 1),(args,completed.returncode,completed.stderr)
    return completed.stdout

def tree(path):
    return {str(p.relative_to(path)):p.read_bytes() for p in path.rglob('*') if p.is_file()}

for t,qisa in (('arm64','aarch64'),('riscv64','riscv64')):
    q=A.qemu_bin_dir.resolve()/f'qemu-{qisa}'
    tools=ROOT/f'native-toolchain/experimental/linux-{t}'
    foreign=ROOT/'native-toolchain/experimental'/('linux-riscv64' if t=='arm64' else 'linux-arm64')
    with tempfile.TemporaryDirectory(prefix='cao target one-call ') as tmp:
        home=Path(tmp)
        native=home/'SDK tools';native.mkdir()
        for name,src in [('build',tools/'cao-workspace-build'),('range',tools/'cao-workspace-range'),
                         ('replay',tools/'cao-workspace-replay'),('compiler',ROOT/f'bootstrap/linux-{t}/cao'),
                         ('integrity',ROOT/f'linux-{t}/cao')]:
            if A.rebuilt and name in ('build','range'):
                src=A.rebuilt.resolve()/f'cao-workspace-{name}-{t}'
            shutil.copy2(src,native/name)
        drv,ran,rep,cc,sha=[native/p for p in ('build','range','replay','compiler','integrity')]
        reg=home/'registry';shutil.copytree(DEMO,reg)
        ws=reg/'demo.workspace'
        std,provider=reg/'cao-source',reg/'example-value'
        (std/'cao.deps').write_text('CAO-DEPS\t2\neffect\tfragment\temit-cell\twrite\n')
        (provider/'cao.deps').write_bytes((provider/'cao.deps').read_bytes().replace(
            b'CAO-DEPS\t1\n',b'CAO-DEPS\t2\neffect\tfragment\tset\tpure\n'))
        exact=ws.read_bytes().replace(b'CAO-WORKSPACE\t1',b'CAO-WORKSPACE\t2\nallow\twrite')
        ws.write_bytes(exact)
        base=(q,drv,'--runner',q)
        def call(mode,out,lock=None,compiler=cc,resolver=ran,ok=True):
            extra=(lock,) if mode=='--locked' else (resolver,) if mode=='--range' else ()
            run(*base,mode,rep,compiler,sha,reg,ws,*extra,out,ok=ok)
        def check(label,mode,want,version,inlock=None):
            out=home/label
            call(mode,out,inlock)
            assert sorted(p.name for p in out.iterdir())==['app','cao.resolved','plan']
            lock=home/(label+'-oracle')
            plan=home/(label+'-plan')
            run(ORACLE,'deps-lock',reg,ws,lock)
            run(ORACLE,'deps-replay-plan',reg,ws,lock,plan)
            (plan/'cao.resolved').unlink()
            data=(out/'cao.resolved').read_bytes()
            assert data==lock.read_bytes() and b'package\texample-value\t'+version+b'\t' in data
            assert tree(out/'plan')==tree(plan)
            assert run(q,out/'app')==want
            print(t,label,version.decode(),'stdout',want.decode(),flush=True)
            return out
        first=check('exact','--exact',b'*',b'1.0.0')
        committed=check('locked','--locked',b'*',b'1.0.0',first/'cao.resolved')
        assert tree(first)==tree(committed)
        def add(ver,dep,fill):
            name='pkg'+str(len(list(reg.iterdir())))
            pkg=reg/name;shutil.copytree(provider,pkg)
            (pkg/'cao.deps').write_text('CAO-DEPS\t2\neffect\tfragment\tset\tpure\nrequire\tcao-source\t'+dep+'\n')
            frag=pkg/'fragments/set.cao'
            if fill:frag.write_bytes(frag.read_bytes()+'草·\n'.encode())
            index=pkg/'cao.index';index.write_bytes(index.read_bytes().replace(b'1.0.0',ver.encode(),1))
            (pkg/'cao.package').unlink()
            run(ORACLE,'pack',pkg,index,pkg/'cao.package')
            with (reg/'cao.registry').open('ab') as f:f.write(f'package\texample-value\t{ver}\t{name}\n'.encode())
            return pkg
        add('1.9.0-rc.1','1.0.0',False)
        add('1.8.0','2.0.0',False)
        top=add('1.2.0+local','1.0.0',True)
        caret=exact.replace(b'example-value\t1.0.0',b'example-value\t^1.0.0')
        ws.write_bytes(caret)
        ranged=check('caret','--range',b'+',b'1.2.0+local')
        ws.write_bytes(caret.replace(b'^1.0.0',b'~1.0.0'))
        check('tilde','--range',b'*',b'1.0.0')
        ws.write_bytes(caret.replace(b'^1.0.0',b'1.9.0-rc.1'))
        check('prerelease-pin','--range',b'*',b'1.9.0-rc.1')
        ws.write_bytes(caret.replace(b'^1.0.0',b'1.2.0+local'))
        check('build-tag-pin','--range',b'+',b'1.2.0+local')
        ws.write_bytes(caret)
        bad=home/'bad'
        before=tree(ranged)
        call('--range',ranged,ok=False)
        assert tree(ranged)==before
        sym=home/'dangling';sym.symlink_to(bad)
        call('--range',sym,ok=False);assert sym.is_symlink()
        call('--range',bad,resolver=foreign/'cao-workspace-range',ok=False)
        call('--range',bad,resolver=home/'missing',ok=False)
        call('--range',bad,compiler=sha,ok=False) # same architecture, fails after lock/plan
        call('--locked',bad,first/'cao.resolved',ok=False)
        call('--exact',bad,ok=False)
        frag=top/'fragments/set.cao';frag.write_bytes(frag.read_bytes()+b'\n')
        call('--locked',bad,ranged/'cao.resolved',ok=False)
        for edit in (caret.replace(b'^1.0.0',b'^9.0.0'),caret.replace(b'allow\twrite',b'allow\tread')):
            ws.write_bytes(edit)
            call('--range',bad,ok=False)
        assert not bad.exists() and not list(home.rglob('*.cao-replay.*'))
        shutil.rmtree(reg)
        assert run(q,committed/'app')==b'*' and run(q,ranged/'app')==b'+'
        print(t,'six successful one-call builds, ten refusals; immutable satisfied outputs',flush=True)
