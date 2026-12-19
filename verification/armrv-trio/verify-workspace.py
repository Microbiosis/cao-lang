# SPDX-License-Identifier: MIT
"""Build locked registry packages through the public deps-exe command."""
import argparse
from hashlib import sha256
import os
import shutil
from pathlib import Path
import struct
import subprocess
import tempfile

here=Path(__file__).resolve().parent
sdk=here.parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--target-only-rebuilt', type=Path, metavar='CACHE',
               help='resolve and build only with matching target tools and a replayed linker')
p.add_argument('--target', choices=['arm64','riscv64'])
p.add_argument('--matching-manager',action='store_true',help='also run target caolib with explicit host QEMU for child exec')
p.add_argument('--direct-app',action='store_true',help='use native direct-call ELF relocations')
p.add_argument('--readonly-provider',action='store_true',help='use a separately mapped provider constant')
p.add_argument('--provider-dependency',action='store_true',help='third-party provider imports the standard library')
args=p.parse_args()
if args.target_only_rebuilt and args.matching_manager:
    p.error('--target-only-rebuilt already uses the matching manager')
if args.provider_dependency:
    args.readonly_provider=True
    args.direct_app=True
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
env={'PATH':'/nonexistent'}
roles=('app','stdlib','provider')
def digest(b):
    return sha256(b).hexdigest()
def invoke(cmd,data=b'',ok=True):
    manager = next((Path(t) for t in cmd[:2] if Path(t).name == 'caolib'), None)
    if manager is not None and 'NATIVE_LOCK_WRITER_DIR' in os.environ:
        i = list(cmd).index(manager)
        if cmd[i+1] in ('deps-lock','deps-check','deps-build','deps-exe','deps-vendor'):
            arch = manager.parent.name
            helper = Path(os.environ['NATIVE_LOCK_WRITER_DIR']) / ('v2-' + arch)
            cmd = list(cmd)
            if cmd[i+1] != 'deps-lock' and 'NATIVE_LOCK_COMPARE_DIR' in os.environ:
                cmd += ['--native-lock-compare', Path(os.environ['NATIVE_LOCK_COMPARE_DIR']) / ('compare-' + arch)]
            cmd += ['--native-lock-writer', helper]
            if arch != 'linux-x64':
                isa = 'aarch64' if arch == 'linux-arm64' else 'riscv64'
                cmd += ['--native-lock-runner', Path(os.environ['QEMU_BIN_DIR']) / ('qemu-' + isa)]
    result=subprocess.run(cmd,input=data,capture_output=True,env=env,timeout=600)
    if ok:
        assert result.returncode==0,(list(map(str,cmd)),result.returncode,result.stderr)
    return result

for arch,isa,tag in [('arm64','aarch64','arm'),('riscv64','riscv64','rv')]:
    if args.target and args.target!=arch:
        continue
    q=Path(os.environ.get('QEMU_BIN_DIR','/usr/bin')).resolve()/f'qemu-{isa}'
    tu=f'linux-{arch}'
    provider='provider-stdlib' if args.provider_dependency else ('provider-ro' if args.readonly_provider else 'provider')
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        build_sdk=sdk
        if args.target_only_rebuilt:
            build_sdk=root/'sdk'
            # A missing target tool must fail, not silently find a shipped
            # linker, a host Cao, or a host package manager.
            for rel in (f'{tu}/caolib', f'bootstrap/{tu}/cao'):
                dst=build_sdk/rel
                dst.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(sdk/rel,dst)
            rel=f'native-toolchain/experimental/{tu}/cao-prel-link-trio'
            rebuilt=args.target_only_rebuilt.resolve()/f'{arch}-cao-prel-link-trio'
            assert rebuilt.read_bytes()==(sdk/rel).read_bytes(),arch
            linker=build_sdk/rel
            linker.parent.mkdir(parents=True)
            shutil.copy2(rebuilt,linker)
            manager=[q,build_sdk/tu/'caolib']
        else:
            linker=sdk/f'native-toolchain/experimental/{tu}/cao-prel-link-trio'
            manager=[sdk/'linux-x64/caolib']
        reg=root/'registry'
        reg.mkdir()
        listing='CAO-REGISTRY\t1\n'
        ws='CAO-WORKSPACE\t1\n'
        uses=''
        lockfiles=[]
        for role in roles:
            name=f'trio-{role}'
            pkg=reg/name;pkg.mkdir()
            lic=(sdk/'LICENSE').read_bytes()
            (pkg/'LICENSE').write_bytes(lic)
            fixture_role='app-direct' if args.direct_app and role=='app' else (
                provider if role=='provider' else role)
            values=(here/'fixtures'/f'{tag}-{fixture_role}-object.cao').read_bytes()
            (pkg/'fragments').mkdir(); (pkg/'fragments'/'emit.cao').write_bytes(values)
            # Source package entry candidate and third-party dependency edge.
            (pkg/'cao.package').write_text(
                f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{digest(lic)}\nfile\tfragment\temit\t{digest(values)}\n')
            if role=='app':
                (pkg/'cao.deps').write_text('CAO-DEPS\t1\nrequire\ttrio-stdlib\t1.0.0\nrequire\ttrio-provider\t1.0.0\n')
                ws+=f'require\t{name}\t1.0.0\n'
            if args.provider_dependency and role=='provider':
                (pkg/'cao.deps').write_text('CAO-DEPS\t1\nrequire\ttrio-stdlib\t1.0.0\n')
            uses+=f'use\t{name}\tfragment\temit\n'
            listing+=f'package\t{name}\t1.0.0\t{name}\n'
            obj=(here/'fixtures'/f'{tag}-{fixture_role}.o').read_bytes()
            request=struct.pack('<4sIII',b'CBI3',len(values),len(abi),len(obj))+values+abi+obj
            record=invoke([q,linker,'--author-'+role],request).stdout
            path=root/f'{role}.cbl3'
            path.write_bytes(record)
            lockfiles.append(path)
        (reg/'cao.registry').write_text(listing)
        work=root/'trio.workspace';work.write_text(ws+uses)
        lock=root/'trio.resolved'
        invoke([*manager,'deps-lock',reg,work,lock])
        locked=lock.read_bytes()
        def cmd(cli,out,rec=None,target=tu,runner=q):
            extra=['--runner',runner] if runner is not None else []
            return [*cli,'deps-exe',reg,work,lock,build_sdk,out,'--armrv-objects',target,*(rec or lockfiles),*extra]
        def refuse(name,command,out):
            result=invoke(command,ok=False)
            assert result.returncode!=0 and not out.exists(),(name,result.returncode,result.stderr)
            assert not list(root.glob('.caolib-trio-*')),(name,'leaked build directory')
        if not args.target_only_rebuilt:
            bypass=root/'without-runner'
            refuse('incompatible host without runner',cmd(manager,bypass,runner=None),bypass)
        bad=root/'bad-target'
        refuse('wrong target',cmd(manager,bad,target='linux-x64'),bad)
        bad=root/'swap'
        refuse('swapped provider and standard library',cmd(manager,bad,[lockfiles[0],lockfiles[2],lockfiles[1]]),bad)
        out=root/'app'
        invoke(cmd(manager,out))
        direct=invoke([q,linker],b''.join(f.read_bytes() for f in lockfiles)).stdout
        assert out.read_bytes()==direct
        assert invoke([q,out],struct.pack('<HH',9,10)).stdout==struct.pack('<H',42)
        assert invoke([q,out],struct.pack('<HH',255,1)).stdout==struct.pack('<H',279)
        carry=invoke([q,out],struct.pack('<HH',65535,1),ok=False)
        assert (carry.returncode,carry.stdout)==(6,b'')
        saved=out.read_bytes()
        occupied=invoke(cmd(manager,out),ok=False)
        assert occupied.returncode and out.read_bytes()==saved
        bad=root/'tampered-lock'
        lock.write_bytes(locked+b'\n')
        refuse('mutated workspace resolution',cmd(manager,bad),bad)
        lock.write_bytes(locked)
        assert lock.read_bytes()==locked
        source=reg/'trio-provider'/'fragments'/'emit.cao'
        source.write_bytes(source.read_bytes()+b'\n')
        bad=root/'changed-package'
        refuse('mutated source file',cmd(manager,bad),bad)
        source.write_bytes(source.read_bytes()[:-1])
        stale=root/'corrupt.cbl3'
        blob=bytearray(lockfiles[2].read_bytes())
        blob[-1]^=1
        stale.write_bytes(blob)
        bad=root/'changed-object'
        refuse('stale linked object',cmd(manager,bad,[lockfiles[0],lockfiles[1],stale]),bad)
        if args.matching_manager:
            native=root/'native-manager'
            invoke(cmd([q,sdk/tu/'caolib'],native))
            assert native.read_bytes()==saved
        abi_file=root/'trio.abi'
        abi_file.write_bytes(abi)
        def fresh(cli,out,contract=abi_file,runner=q):
            return [*cli,'deps-exe',reg,work,lock,build_sdk,out,'--armrv-author',tu,contract,
                    *(['--runner',runner] if runner is not None else [])]
        new=root/'fresh-app'
        invoke(fresh(manager,new))
        assert new.read_bytes()==saved and lock.read_bytes()==locked
        assert invoke(fresh(manager,new),ok=False).returncode and new.read_bytes()==saved
        if args.matching_manager:
            new=root/'fresh-native-manager'
            invoke(fresh([q,sdk/tu/'caolib'],new))
            assert new.read_bytes()==saved
        if args.target_only_rebuilt:
            for tool in (linker,build_sdk/'bootstrap'/tu/'cao'):
                hidden=tool.with_suffix('.off')
                tool.rename(hidden)
                try:
                    bad=root/'missing-tool'
                    refuse(f'no fallback when {tool.name} is missing',fresh(manager,bad),bad)
                finally:
                    hidden.rename(tool)
        else:
            bad=root/'fresh-without-runner'
            refuse('author without runner',fresh(manager,bad,runner=None),bad)
        incorrect=root/'incorrect.abi'
        incorrect.write_bytes(abi.replace(b'provider(u16)',b'provider(u32)'))
        bad=root/'wrong-abi'
        refuse('foreign ABI contract',fresh(manager,bad,incorrect),bad)

        # Publish a different provider to the test registry; its object and
        # package supply chain must really change, not just the CBL3 metadata.
        before=source.read_bytes()
        data=bytearray((here/'fixtures'/f'{tag}-{provider}.o').read_bytes())
        shoff=struct.unpack_from('<Q',data,40)[0]
        nsec=struct.unpack_from('<H',data,60)[0]
        sections=[struct.unpack_from('<IIQQQQIIQQ',data,shoff+64*i) for i in range(nsec)]
        text_sections=[sec for sec in sections if sec[1]==1 and sec[2]&4 and sec[5]]
        assert len(text_sections)==1
        if args.readonly_provider:
            readonly=[sec for sec in sections if sec[1:3]==(1,2) and sec[5]==4]
            assert len(readonly)==1
            at,change=readonly[0][4],1
        else:
            at,change=text_sections[0][4],1<<(10 if arch=='arm64' else 20)
        inst=struct.unpack_from('<I',data,at)[0]
        struct.pack_into('<I',data,at,inst+change)
        obj=root/'provider-new.o'
        obj.write_bytes(data)
        subprocess.run([os.sys.executable,here.parent/'armrv-pair'/'emit.py',obj,source],check=True)
        manifest=source.parent.parent/'cao.package'
        manifest.write_text(manifest.read_text().replace(digest(before),digest(source.read_bytes())))
        bad=root/'old-resolution'
        refuse('old dependency lock for new package',fresh(manager,bad),bad)
        lock.unlink()
        invoke([*manager,'deps-lock',reg,work,lock])
        bad=root/'old-object-lock'
        refuse('old object lock for new package',cmd(manager,bad),bad)
        new=root/'fresh-updated-provider'
        invoke(fresh(manager,new))
        assert new.read_bytes()!=saved
        assert invoke([q,new],struct.pack('<HH',9,10)).stdout==struct.pack('<H',43)
        carry=invoke([q,new],struct.pack('<HH',65535,1),ok=False)
        assert (carry.returncode,carry.stdout)==(6,b'')
        if args.target_only_rebuilt and args.provider_dependency:
            # Change the shared dependency, not either of its callers. Both
            # calls must observe the new result after target-only resolution.
            stdpkg=reg/'trio-stdlib'
            stdsrc=stdpkg/'fragments'/'emit.cao'
            stdobj=bytearray((here/'fixtures'/f'{tag}-stdlib.o').read_bytes())
            shoff=struct.unpack_from('<Q',stdobj,40)[0]
            nsec=struct.unpack_from('<H',stdobj,60)[0]
            sections=[struct.unpack_from('<IIQQQQIIQQ',stdobj,shoff+64*i) for i in range(nsec)]
            text_sections=[sec for sec in sections if sec[1]==1 and sec[2]&4 and sec[5]]
            assert len(text_sections)==1
            delta,old_inst,new_inst={
                'arm64':(20,0x2a0203e0,0x11000440),
                'riscv64':(28,0x00028513,0x00128513)
            }[arch]
            at=text_sections[0][4]+delta
            assert struct.unpack_from('<I',stdobj,at)[0]==old_inst
            struct.pack_into('<I',stdobj,at,new_inst)
            updated=root/'stdlib-new.o'
            updated.write_bytes(stdobj)
            old_src=digest(stdsrc.read_bytes())
            subprocess.run([os.sys.executable,here.parent/'armrv-pair'/'emit.py',updated,stdsrc],check=True)
            manifest=stdpkg/'cao.package'
            manifest.write_text(manifest.read_text().replace(old_src,digest(stdsrc.read_bytes())))
            bad=root/'old-shared-resolution'
            refuse('old resolution after shared library update',fresh(manager,bad),bad)
            lock.unlink()
            invoke([*manager,'deps-lock',reg,work,lock])
            final=root/'fresh-updated-stdlib'
            invoke(fresh(manager,final))
            assert invoke([q,final],struct.pack('<HH',9,10)).stdout==struct.pack('<H',45)
            carry=invoke([q,final],struct.pack('<HH',65535,1),ok=False)
            assert (carry.returncode,carry.stdout)==(6,b'')
            print(arch,'both callers see the re-locked standard library: 43 -> 45',flush=True)
        assert not list(root.glob('.caolib-trio-*'))
        print(arch,'fresh lock authoring passes; revised provider returns 43; both stale locks refused',flush=True)
        if args.target_only_rebuilt:
            print(arch,'target-only deps-lock and deps-exe pass with replayed linker; missing compiler and linker refused',flush=True)
        print(arch,'public locked deps-exe passes; ELF sha256',digest(saved),flush=True)
