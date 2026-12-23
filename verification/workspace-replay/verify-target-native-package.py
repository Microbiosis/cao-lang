#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native target package authoring and one-command workspace registry/bundle."""
import argparse
import platform
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile

repo=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('qemu',type=Path,nargs='?')
p.add_argument('--host-native',action='store_true',help='run directly on matching Linux ARM64/RISC-V64 without QEMU')
p.add_argument('--target',choices=('arm64','riscv64'))
p.add_argument('--bound',action='store_true',help='also exercise real standard and third-party object links from native registry')
p.add_argument('--suite',type=Path,help='optional rebuilt suite root with TARGET/g1 and TARGET/g2')
a=p.parse_args()
if not __debug__:
    p.error("acceptance requires Python assertions (do not use -O)")
def test(pair):
    arch,isa=pair;q=None if a.host_native else (a.qemu/f'qemu-{isa}').resolve()
    runner=() if q is None else (q,)
    child_runner=() if q is None else ('--runner',q)
    dist=repo/'native-toolchain/experimental'/f'linux-{arch}'
    tools=('cao-workspace-sdk','cao-package-pack','cao-workspace-build','cao-workspace-range','cao-workspace-replay','cao-workspace-integrity','cao-prel-link-trio')
    env={'PATH':'/nonexistent'}
    def run(*args,ok=True,inp=None):
        r=subprocess.run([*runner,*args],env=env,capture_output=True,timeout=300,input=inp)
        assert (r.returncode==0)==ok,(arch,args,r.returncode,r.stderr)
        return r.stdout
    def call(sdk,verb,*args,ok=True):
        return run(sdk/'cao-workspace-sdk',*child_runner,verb,sdk,*args,ok=ok)
    def tree(path):return {str(x.relative_to(path)):x.read_bytes() for x in path.rglob('*') if x.is_file()}
    def hash(b):return sha256(b).hexdigest()
    with tempfile.TemporaryDirectory(prefix=f'cao-{arch}-package ') as td:
        root=Path(td);sdks=[]
        for gen in ('g1','g2'):
            sdk=root/gen;sdk.mkdir();sdks.append(sdk)
            source=(a.suite/arch/gen).resolve() if a.suite else dist
            for name in tools:shutil.copy2(source/name,sdk/name)
            shutil.copy2(source/'compiler' if a.suite else repo/'bootstrap'/f'linux-{arch}'/'cao',sdk/'compiler')
        s1,s2=sdks;assert tree(s1)==tree(s2)
        sources=root/'sources';sources.mkdir()
        lic=(repo/'LICENSE').read_bytes()
        def pkg(dirname,name,version,code,dep,effect):
            loc=sources/dirname;(loc/'fragments').mkdir(parents=True)
            (loc/'LICENSE').write_bytes(lic);blob=(code+'\n').encode()
            (loc/'fragments/part.cao').write_bytes(blob)
            (loc/'cao.index').write_text(f'CAO-INDEX\t1\npackage\t{name}\t{version}\nfile\tfragment\tpart\n')
            (loc/'cao.deps').write_text(f'CAO-DEPS\t2\neffect\tfragment\tpart\t{effect}\n'+dep)
            call(s1,'--pack',loc,loc/'cao.index',loc/'cao.package')
            call(s2,'--pack',loc,loc/'cao.index',loc/'second.package')
            expected=f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{hash(lic)}\nfile\tfragment\tpart\t{hash(blob)}\n'.encode()
            assert (loc/'cao.package').read_bytes()==(loc/'second.package').read_bytes()==expected
            mp=run(s2/'cao-workspace-integrity','sha256',loc/'cao.package').decode().strip()
            dp=run(s2/'cao-workspace-integrity','sha256',loc/'cao.deps').decode().strip()
            assert mp==hash(expected)
            assert dp==hash((loc/'cao.deps').read_bytes())
            return loc,mp,dp
        base=pkg('base','base','1.0.0','草·','','pure')
        provider=pkg('provider','provider','1.0.0','草·？艹','require\tbase\t1.0.0\n','write')
        nxt=pkg('next','provider','1.1.0','草·草·？艹','require\tbase\t1.0.0\n','write')
        installed=root/'installed';call(s2,'--install',base[0],installed,base[1],base[2])
        assert tree(installed)=={k:v for k,v in tree(base[0]).items() if k not in ('cao.index','second.package')}
        # Use native registry maker, not Python/caolib to author registry.
        standalone=root/'standalone';call(s1,'--registry',standalone,*(base+provider))
        ws=root/'workspace'
        body='CAO-WORKSPACE\t2\nallow\twrite\nrequire\tprovider\t^1.0.0\nuse\tbase\tfragment\tpart\nuse\tprovider\tfragment\tpart\n'
        ws.write_text(body)
        first=root/'first'
        call(s1,'--registry-build',ws,first,*(base+provider))
        assert tree(standalone)==tree(first/'registry')
        assert run(first/'build/app')==b'2\n'
        assert (first/'workspace').read_bytes()==ws.read_bytes()
        nextout=root/'next'
        call(s2,'--registry-build',ws,nextout,*(base+provider+nxt))
        assert run(nextout/'build/app')==b'3\n'
        assert b'package\tprovider\t1.1.0\t' in (nextout/'build/cao.resolved').read_bytes()
        snapshot=tree(nextout)
        # The output bundle is self-contained, independent of authoring paths.
        (provider[0]/'fragments/part.cao').write_text('草艹\n')
        ws.write_text('changed input\n')
        replay=root/'replay'
        call(s1,'--source-locked',nextout/'registry',nextout/'workspace',nextout/'build',replay)
        assert tree(replay)==tree(nextout/'build') and tree(nextout)==snapshot
        ws.write_text(body)
        bad=root/'absent'
        def refuse(*triples,w=ws,s=s2,d=bad):
            call(s,'--registry-build',w,d,*triples,ok=False)
            if d==bad:assert not d.exists()
        refuse(*(base+provider)) # stale original
        (provider[0]/'fragments/part.cao').write_bytes((first/'registry/pkg-001/fragments/part.cao').read_bytes())
        refuse(*(base+provider+base))
        refuse(*(base+(provider[0],'0'*64,provider[2])))
        refuse(*(base+(provider[0],provider[1],'0'*64)))
        refuse(*provider) # missing dependency
        invalid=root/'invalid';invalid.write_text(body.replace('allow\twrite','allow\tpure'))
        refuse(*(base+provider),w=invalid)
        # Avoid repeating an entire successful application compile just to test
        # collision: registry-only transaction exercises no-overwrite here.
        call(s2,'--registry',standalone,*(base+provider),ok=False)
        assert tree(standalone)==tree(first/'registry')
        assert not list(root.rglob('*.cao-replay.*'))
        if a.bound:
            # Materialize the actual repository's native application object,
            # checked u16 standard-library object and provider that calls the
            # standard library twice. No registry file is written by Python.
            import struct
            fixture=repo/'verification/armrv-trio/fixtures'
            tag='arm' if arch=='arm64' else 'rv'
            roles=('app','stdlib','provider')
            kinds=('app-direct','stdlib','provider-repeat')
            inputs=[]
            for role,kind in zip(roles,kinds):
                loc=sources/f'trio-{role}';(loc/'fragments').mkdir(parents=True)
                (loc/'LICENSE').write_bytes(lic)
                (loc/'fragments/emit.cao').write_bytes((fixture/f'{tag}-{kind}-object.cao').read_bytes())
                (loc/'cao.index').write_text(f'CAO-INDEX\t1\npackage\ttrio-{role}\t1.0.0\nfile\tfragment\temit\n')
                deps={'app':['stdlib','provider'],'stdlib':[],'provider':['stdlib']}[role]
                dep='-'
                if deps:
                    (loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\ttrio-{x}\t1.0.0\n' for x in deps))
                    dep=run(s2/'cao-workspace-integrity','sha256',loc/'cao.deps').decode().strip()
                call(s1,'--pack',loc,loc/'cao.index',loc/'cao.package')
                pin=run(s2/'cao-workspace-integrity','sha256',loc/'cao.package').decode().strip()
                inputs.extend((loc,pin,dep))
            br=root/'bound registry';call(s2,'--registry',br,*inputs)
            bw=root/'bound workspace'
            bw.write_text('CAO-WORKSPACE\t1\nrequire\ttrio-app\t1.0.0\n'+''.join(f'use\ttrio-{role}\tfragment\temit\n' for role in roles))
            abi=root/'abi.txt';abi.write_bytes(b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n')
            out=root/'bound';call(s2,'--fresh',br,bw,abi,out)
            actual=run(out/'app',inp=struct.pack('<HH',9,10))
            assert actual==struct.pack('<H',65),(arch,actual)
            for role in roles:assert (out/f'{role}.cbl3').stat().st_size>216
            locked=root/'bound replay';call(s1,'--replay',br,bw,out,locked)
            assert tree(locked)=={k:v for k,v in tree(out).items() if not k.endswith('.cbl3')}
            assert run(locked/'app',inp=struct.pack('<HH',9,10))==actual
            wrong=root/'wrong contract';wrong.write_bytes(abi.read_bytes().replace(b'provider(u16)',b'provider(u32)'))
            call(s2,'--fresh',br,bw,wrong,bad,ok=False)
            assert not bad.exists() and not list(root.rglob('*.cao-replay.*'))
            print(arch,'native registry packages → independently locked app + stdlib + provider → 65; locked replay identical; bad ABI refused',flush=True)
        print(arch,'native pack/install/registry-build 2→3; byte-identical lock replay; 7 refusals;', 'matching Linux host' if a.host_native else 'matching QEMU', 'empty PATH',flush=True)

pairs=[('arm64','aarch64'),('riscv64','riscv64')]
if a.target:pairs=[x for x in pairs if x[0]==a.target]
if a.host_native:
    if a.qemu is not None or sys.platform!='linux':
        p.error('--host-native requires matching Linux and no QEMU directory')
    pairs=[x for x in pairs if x[1]==platform.machine()]
    if not pairs:p.error('--host-native requires a matching Linux AArch64 or RISC-V64 host')
elif a.qemu is None:
    p.error('supply a QEMU directory or --host-native')
else:
    for _,isa in pairs:
        if not (a.qemu/f'qemu-{isa}').is_file():p.error(f'missing QEMU executable for {isa}')
with ThreadPoolExecutor(len(pairs)) as pool:list(pool.map(test,pairs))
