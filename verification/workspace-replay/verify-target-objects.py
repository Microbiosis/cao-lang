#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare bounded native --objects bundles with caolib's existing trio path."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import platform
import struct
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
FIX=ROOT/'verification/armrv-trio/fixtures'
EMIT=ROOT/'verification/armrv-pair/emit.py'
ABI=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('qemu_bin_dir',type=Path,nargs='?')
p.add_argument('--host-native',action='store_true',help='test only the matching Linux host without QEMU or caolib')
p.add_argument('--without-manager',action='store_true',help='test fresh builds offline without invoking caolib')
p.add_argument('--rebuilt',type=Path)
p.add_argument('--compiler-set',type=Path,help='only use the reconstructed static workspace SDK and generation compilers')
p.add_argument('--fresh-only',action='store_true')
a=p.parse_args()
if a.host_native:
    if a.qemu_bin_dir is not None or sys.platform!='linux' or platform.machine() not in ('aarch64','riscv64'):
        p.error('--host-native requires a matching Linux AArch64 or RISC-V64 host and no QEMU directory')
    a.without_manager=True
elif a.qemu_bin_dir is None:
    p.error('supply a QEMU directory or --host-native')
if a.compiler_set is not None:
    if a.rebuilt is None:p.error('--compiler-set requires --rebuilt from a full --suite reconstruction')
    a.without_manager=True
if a.without_manager:a.fresh_only=True
def run(*cmd,inp=b'',ok=True):
    r=subprocess.run(cmd,input=inp,capture_output=True,env={'PATH':'/nonexistent'},timeout=150)
    if ok: assert r.returncode==0,(cmd,r.returncode,r.stderr)
    return r
def h(data):return sha256(data).hexdigest()
def tree(path):return {str(x.relative_to(path)):x.read_bytes() for x in path.rglob('*') if x.is_file()}
def verify(t,isa,tag,other):
    q=None if a.host_native else a.qemu_bin_dir.resolve()/f'qemu-{isa}'
    def target(*argv):return (q,*argv) if q is not None else argv
    sdk=ROOT/f'native-toolchain/experimental/linux-{t}'
    builder=(a.rebuilt.resolve()/f'cao-workspace-build-{t}') if a.rebuilt else sdk/'cao-workspace-build'
    manager=ROOT/'linux-x64/caolib'
    compiler=ROOT/f'bootstrap/linux-{t}/cao'
    integrity=ROOT/f'linux-{t}/cao'
    link=sdk/'cao-prel-link-trio'
    replay=sdk/'cao-workspace-replay'
    resolver=sdk/'cao-workspace-range'
    if a.compiler_set is not None:
        rebuilt=a.rebuilt.resolve()
        compiler=a.compiler_set.resolve()/t/'g2-cao'
        integrity=rebuilt/f'cao-workspace-integrity-{t}'
        link=rebuilt/f'cao-prel-link-trio-{t}'
        replay=rebuilt/f'cao-workspace-replay-{t}'
        resolver=rebuilt/f'cao-workspace-range-{t}'
    with tempfile.TemporaryDirectory(prefix='cao trio native ') as tmp:
        d=Path(tmp)
        if a.without_manager:
            staged=d/'isolated-sdk';staged.mkdir()
            def stage(src,name):
                dst=staged/name;shutil.copy2(src,dst);return dst
            builder=stage(builder,'cao-workspace-build')
            compiler=stage(compiler,'compiler')
            integrity=stage(integrity,'integrity')
            link=stage(link,'cao-prel-link-trio')
            replay=stage(replay,'cao-workspace-replay')
            resolver=stage(resolver,'cao-workspace-range')
        reg=d/'registry';reg.mkdir()
        roles=('app','stdlib','provider')
        kinds=('app-direct','stdlib','provider-stdlib')
        ws=d/'trio.workspace'
        dep=d/'trio.resolved'
        rec=[d/f'{x}.cbl3' for x in roles]
        sources=[]
        objects=[]
        lic=(ROOT/'LICENSE').read_bytes()
        registry='CAO-REGISTRY\t1\n'
        work='CAO-WORKSPACE\t1\n'
        def manifest(pkg,src):
            (pkg/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{pkg.name}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\temit\t{h(src)}\n')
        def author(i,obj):
            src=sources[i].read_bytes()
            packet=struct.pack('<4sIII', b'CBI3',len(src),len(ABI),len(obj))+src+ABI+obj
            rec[i].write_bytes(run(*target(link,'--author-'+roles[i]),inp=packet).stdout)
        for i,(role,k) in enumerate(zip(roles,kinds)):
            pkg=reg/f'trio-{role}';(pkg/'fragments').mkdir(parents=True)
            (pkg/'LICENSE').write_bytes(lic)
            src=pkg/'fragments/emit.cao';sources.append(src)
            src.write_bytes((FIX/f'{tag}-{k}-object.cao').read_bytes())
            obj=(FIX/f'{tag}-{k}.o').read_bytes();objects.append(obj)
            manifest(pkg,src.read_bytes())
            deps={'app':['stdlib','provider'],'stdlib':[],'provider':['stdlib']}[role]
            if deps:
                text='CAO-DEPS\t1\n'
                text+=''.join(f'require\ttrio-{x}\t1.0.0\n' for x in deps)
                (pkg/'cao.deps').write_text(text)
            registry+=f'package\t{pkg.name}\t1.0.0\t{pkg.name}\n'
            if not a.fresh_only:author(i,obj)
        work+='require\ttrio-app\t1.0.0\n'+''.join(f'use\ttrio-{x}\tfragment\temit\n' for x in roles)
        ws.write_text(work)
        (reg/'cao.registry').write_text(registry)
        if not a.fresh_only:run(manager,'deps-lock',reg,ws,dep)
        prefix=target(builder,*(() if q is None else ('--runner',q)))
        common=(replay,compiler,integrity,reg,ws)
        cmd=(*prefix,'--objects',*common)
        bad=d/'failed'
        def build(out,lock=dep,linker=link,records=rec,ok=True):
            r=run(*cmd,lock,linker,*records,out,ok=ok)
            if not ok: assert r.returncode==1 and not bad.exists() and not list(d.glob('*.cao-replay.*')),(r, out)
        def verified(label,want):
            out=d/label;build(out)
            old=d/(label+'-legacy')
            run(manager,'deps-exe',reg,ws,dep,ROOT,old,'--armrv-objects',f'linux-{t}',*rec,'--runner',q)
            assert (out/'app').read_bytes()==old.read_bytes() and (out/'cao.resolved').read_bytes()==dep.read_bytes()
            assert run(q,out/'app',inp=struct.pack('<HH',9,10)).stdout==struct.pack('<H',want)
            carry=run(q,out/'app',inp=struct.pack('<HH',65535,1),ok=False)
            assert carry.returncode==6 and not carry.stdout
            return out
        abi=d/'abi.txt';abi.write_bytes(ABI)
        if a.fresh_only:
            workspace=work.replace('require\ttrio-app\t1.0.0','require\ttrio-app\t^1.0.0')
            ws.write_text(workspace)
            first_cmd=(*prefix,'--objects-fresh',*common)
            def first(out,contract=abi,solver=resolver,ok=True):
                r=run(*first_cmd,solver,link,contract,out,ok=ok)
                if not ok: assert r.returncode==1 and not bad.exists() and not list(d.glob('*.cao-replay.*')),(r,out)
            def oracle(out,label,want,version):
                approved=out/'cao.resolved'
                assert b'package\ttrio-provider\t'+version+b'\t' in approved.read_bytes()
                records=[out/f'{r}.cbl3' for r in roles]
                if not a.without_manager:
                    control=d/(label+'.resolved')
                    run(manager,'deps-lock',reg,ws,control)
                    assert approved.read_bytes()==control.read_bytes()
                    legacy=d/(label+'-legacy')
                    run(manager,'deps-exe',reg,ws,control,ROOT,legacy,'--armrv-objects',f'linux-{t}',*records,'--runner',q)
                    assert (out/'app').read_bytes()==legacy.read_bytes()
                assert run(*target(out/'app'),inp=struct.pack('<HH',9,10)).stdout==struct.pack('<H',want)
                overflow=run(*target(out/'app'),inp=struct.pack('<HH',65535,1),ok=False)
                assert overflow.returncode==6 and not overflow.stdout
                return approved,records
            # Make the provider a ranged transitive requirement. Neither
            # the dependency lock nor the object locks exist on entry.
            app_dep=sources[0].parent.parent/'cao.deps'
            app_dep.write_text(app_dep.read_text().replace('trio-provider\t1.0.0','trio-provider\t^1.0.0'))
            assert not dep.exists() and not any(path.exists() for path in rec)
            start=d/'first';first(start)
            oracle(start,'first',42,b'1.0.0')
            before=tree(start);initial_lock=before['cao.resolved']
            first(start,ok=False);assert tree(start)==before
            first(bad,solver=ROOT/f'native-toolchain/experimental/linux-{other}/cao-workspace-range',ok=False)
            wrong=d/'wrong.abi';wrong.write_bytes(ABI.replace(b'provider(u16)',b'provider(u32)'))
            first(bad,contract=wrong,ok=False)
            ws.write_text(workspace.replace('^1.0.0','^2.0.0'))
            first(bad,ok=False)
            ws.write_text(workspace.replace('CAO-WORKSPACE\t1','CAO-WORKSPACE\t2\nallow\twrite'))
            first(bad,ok=False)
            ws.write_text(workspace)
            # Add a valid higher provider version; re-resolve rather than
            # rewriting the original workspace or dependency lock.
            higher=reg/'provider-next';shutil.copytree(sources[2].parent.parent,higher)
            new_source=higher/'fragments/emit.cao'
            data=bytearray(objects[-1]);sh=struct.unpack_from('<Q',data,40)[0]
            ro=[x for x in (struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i)
                for i in range(struct.unpack_from('<H',data,60)[0])) if x[1:3]==(1,2) and x[5]==4]
            assert len(ro)==1
            at=ro[0][4];struct.pack_into('<I',data,at,struct.unpack_from('<I',data,at)[0]+1)
            obj=d/'next.o';obj.write_bytes(data)
            run(sys.executable,EMIT,obj,new_source)
            manifest(higher,new_source.read_bytes())
            mf=higher/'cao.package';mf.write_text(mf.read_text().replace('provider-next\t1.0.0','trio-provider\t1.1.0'))
            (reg/'cao.registry').write_text(registry+'package\ttrio-provider\t1.1.0\tprovider-next\n')
            next_out=d/'next';first(next_out)
            approved,records=oracle(next_out,'next',43,b'1.1.0')
            assert (start/'cao.resolved').read_bytes()==initial_lock and tree(start)==before
            replayed=d/'fresh-replay';build(replayed,lock=approved,records=records)
            assert tree(replayed)=={k:v for k,v in tree(next_out).items() if not k.endswith('.cbl3')}
            print(t,'host native' if a.host_native else 'QEMU','isolated SDK' if a.without_manager else 'caolib parity','first dependency and CBL3 locks; ^1.0.0 upgrade 1.0.0 -> 1.1.0, 42 -> 43; five refusals',flush=True)
            return
        fresh_cmd=(*cmd[:4],'--objects-author',*cmd[5:])
        def author_build(out,contract=abi,lock=dep,ok=True):
            r=run(*fresh_cmd,lock,link,contract,out,ok=ok)
            if not ok: assert r.returncode==1 and not bad.exists() and not list(d.glob('*.cao-replay.*')),(r,out)
        def authored(label,old):
            out=d/label;author_build(out)
            for i,role in enumerate(roles):
                assert (out/f'{role}.cbl3').read_bytes()==rec[i].read_bytes()
            before=tree(out)
            assert {k:v for k,v in before.items() if not k.endswith('.cbl3')}==tree(old)
            return out
        original=verified('original',42)
        authorized=authored('authored-original',original)
        saved=tree(authorized)
        author_build(authorized,ok=False);assert tree(authorized)==saved
        wrong_abi=d/'wrong.abi';wrong_abi.write_bytes(ABI.replace(b'provider(u16)',b'provider(u32)'))
        author_build(bad,contract=wrong_abi,ok=False)
        wrong_abi.write_bytes(b'x'*4097)
        author_build(bad,contract=wrong_abi,ok=False)
        before=tree(original);build(original,ok=False);assert tree(original)==before
        build(bad,linker=ROOT/f'native-toolchain/experimental/linux-{other}/cao-prel-link-trio',ok=False)
        build(bad,records=[rec[0],rec[2],rec[1]],ok=False)
        damaged=d/'damaged'
        record=bytearray(rec[-1].read_bytes());record[24]^=1;damaged.write_bytes(record)
        build(bad,records=[*rec[:2],damaged],ok=False)
        bad_lock=d/'bad-lock';bad_lock.write_bytes(dep.read_bytes()+b'\n')
        build(bad,lock=bad_lock,ok=False)
        r1,r2=(f'use\ttrio-{x}\tfragment\temit\n' for x in roles[1:])
        ws.write_text(work.replace(r1+r2,r2+r1))
        bad_lock.write_bytes(dep.read_bytes().replace(h(work.encode()).encode(),h(ws.read_bytes()).encode()))
        build(bad,lock=bad_lock,ok=False);ws.write_text(work)
        # Update only the provider's read-only constant. The original
        # dependency lock and then the old object lock must both refuse.
        data=bytearray(objects[-1]);sh=struct.unpack_from('<Q',data,40)[0]
        sections=[struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i) for i in range(struct.unpack_from('<H',data,60)[0])]
        ro=[x for x in sections if x[1:3]==(1,2) and x[5]==4]
        assert len(ro)==1
        at=ro[0][4];struct.pack_into('<I',data,at,struct.unpack_from('<I',data,at)[0]+1)
        obj=d/'new.o';obj.write_bytes(data)
        run(sys.executable,EMIT,obj,sources[-1])
        manifest(sources[-1].parent.parent,sources[-1].read_bytes())
        build(bad,ok=False);author_build(bad,ok=False);dep.unlink()
        run(manager,'deps-lock',reg,ws,dep)
        build(bad,ok=False)
        author(2,data)
        fresh=verified('updated',43)
        newly=authored('authored-updated',fresh)
        rebuilt=d/'replay-newly-authored'
        build(rebuilt,records=[newly/f'{role}.cbl3' for role in roles])
        assert tree(rebuilt)==tree(fresh)
        assert (original/'app').read_bytes()!=(fresh/'app').read_bytes()
        strict_work=work.replace('CAO-WORKSPACE\t1\n','CAO-WORKSPACE\t2\nallow\twrite\n')
        ws.write_text(strict_work)
        for source in sources:
            dp=source.parent.parent/'cao.deps'
            old=dp.read_text() if dp.exists() else 'CAO-DEPS\t1\n'
            dp.write_text(old.replace('CAO-DEPS\t1','CAO-DEPS\t2')+'effect\tfragment\temit\twrite\n')
        strict_lock=d/'strict.resolved'
        run(manager,'deps-lock',reg,ws,strict_lock)
        build(bad,lock=strict_lock,ok=False)
        author_build(bad,lock=strict_lock,ok=False)
        print(t,'42 -> 43; overflow refused; approved and fresh authoring parity; 14 invalid builds refused',flush=True)

cases=[('arm64','aarch64','arm','riscv64'),('riscv64','riscv64','rv','arm64')]
if a.host_native:cases=[case for case in cases if case[1]==platform.machine()]
with ThreadPoolExecutor(len(cases)) as pool:
    list(pool.map(lambda case:verify(*case),cases))
