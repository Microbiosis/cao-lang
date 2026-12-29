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
p.add_argument('--wide-raw-source',action='store_true',help='three raw CBL3 source sizes straddle 64 KiB; upgrade provider to 131073; verify exact source locks and caolib fresh authoring')
p.add_argument('--target',choices=['arm64','riscv64'],help='run only one target')
fixtures=p.add_mutually_exclusive_group()
fixtures.add_argument('--fp-address',action='store_true',help='RV64 F/D PCREL floating-point load/store relocations with integer ABI')
fixtures.add_argument('--relax-hints',action='store_true',help='canonical RV64 RELAX companions, with original instruction layout preserved')
fixtures.add_argument('--rvc',action='store_true',help='RISC-V64 compressed branches and jumps in mixed-linkable objects')
fixtures.add_argument('--provider-bundle',action='store_true',help='exercise a locked provider with three independently linked ELF objects')
fixtures.add_argument('--literal-address',action='store_true',help='AArch64 single PC-relative literal data loads')
fixtures.add_argument('--simd-address',action='store_true',help='AArch64 SIMD/FP scaled memory and signed word load relocations')
fixtures.add_argument('--adr-address',action='store_true',help='AArch64 single ADR data and function address relocations')
fixtures.add_argument('--got-address',action='store_true',help='canonical static GOT relaxation for named data and function pointers')
fixtures.add_argument('--byte-pointer',action='store_true',help='byte-granular ADD/ADDI and ABS64 data addresses')
fixtures.add_argument('--narrow-address',action='store_true',help='byte/halfword signed and unsigned data access with shared high')
fixtures.add_argument('--shared-high',action='store_true',help='multiple low consumers of one high relocation')
fixtures.add_argument('--interleaved-address',action='store_true',help='ARM64/RISC-V64 nonadjacent/interleaved address pairs')
fixtures.add_argument('--memory-address',action='store_true',help='ARM64 and RISC-V64 adjacent memory-address pairs')
fixtures.add_argument('--page-address',action='store_true',help='adjacent AArch64 ADRP/ADD or RISC-V PCREL HI/LO_I address relocations')
fixtures.add_argument('--function-pointer',action='store_true',help='exercise ABS64 data pointers to named and ABI functions')
fixtures.add_argument('--absolute32',action='store_true',help='exercise 32-bit absolute data and function pointers')
fixtures.add_argument('--absolute-data',action='store_true',help='exercise ABS64 pointers originating in initialized RO/RW data')
fixtures.add_argument('--data-origin',action='store_true',help='exercise PREL32 entries originating in initialized RO/RW data')
fixtures.add_argument('--cross-data',action='store_true',help='exercise cross-object named data and RO/RW/BSS pools in all roles')
fixtures.add_argument('--conditional-branch',action='store_true',help='exercise fixed-image conditional branches')
fixtures.add_argument('--tail-branch',action='store_true',help='exercise cross-object and local tail branches')
fixtures.add_argument('--cross-symbol',action='store_true',help='exercise additional named calls across independent objects')
fixtures.add_argument('--all-multi-text',action='store_true',help='exercise separate code sections and named helpers in all three ABI roles')
fixtures.add_argument('--multi-text',action='store_true',help='exercise provider with two separately aligned code sections and a helper function')
fixtures.add_argument('--ro-pool',action='store_true',help='exercise a read-only data pool with two internal PREL32 records')
fixtures.add_argument('--multi-data-sections',action='store_true',help='exercise multiple aligned R--, RW-, and NOBITS sections with a PREL32 array addend')
fixtures.add_argument('--bss-provider',action='store_true',help='exercise zero-filled provider storage')
fixtures.add_argument('--writable-provider',action='store_true',help='exercise separate R-- and RW- provider data')
fixtures.add_argument('--ro-named',action='store_true',help='exercise two named provider data symbols')
fixtures.add_argument('--repeat-provider',action='store_true',help='provider calls the same standard-library export twice')
fixtures.add_argument('--multi-call-fixture',action='store_true',help='exercise repeated provider calls with a target-specific assembler object')
p.add_argument('--sdk-entry',type=Path,help='directory with source-rebuilt cao-workspace-sdk-TARGET')
a=p.parse_args()
if a.wide_raw_source and not a.fresh_only:p.error('--wide-raw-source requires --fresh-only')
if not __debug__:
    p.error("acceptance requires Python assertions (do not use -O)")
if a.rvc:
    if a.target!='riscv64':p.error('--rvc requires --target riscv64')
    a.tail_branch=True
if a.conditional_branch:a.tail_branch=True
if a.tail_branch:a.cross_symbol=True
if a.shared_high or a.narrow_address or a.byte_pointer or a.got_address:a.cross_data=True
if a.interleaved_address:
    a.cross_data=True
if a.memory_address:
    a.cross_data=True
if a.page_address or a.adr_address or a.simd_address or a.literal_address or a.relax_hints or a.fp_address:a.cross_data=True
if a.fp_address and a.target!="riscv64":p.error("--fp-address requires --target riscv64")
if a.relax_hints and a.target!="riscv64":p.error("--relax-hints requires --target riscv64")
if a.literal_address and a.target!="arm64":p.error("--literal-address requires --target arm64")
if a.simd_address and a.target!="arm64":p.error("--simd-address requires --target arm64")
if a.adr_address and a.target!="arm64":p.error("--adr-address requires --target arm64")
if a.absolute32:a.function_pointer=True
if a.function_pointer:a.absolute_data=True
if a.absolute_data:a.data_origin=True
if a.data_origin:a.cross_data=True
if a.bss_provider or a.multi_data_sections:a.writable_provider=True
bump=-18 if a.provider_bundle else 36 if a.cross_data else 10 if a.tail_branch else 12 if a.cross_symbol else 5 if a.multi_text or a.all_multi_text else 57 if a.multi_data_sections else 39 if a.bss_provider else 38 if a.writable_provider else 29 if a.ro_named else 23 if a.multi_call_fixture or a.ro_pool or a.repeat_provider else 0
extra=int(a.multi_call_fixture or a.ro_pool or a.writable_provider or a.repeat_provider)
if a.host_native:
    if a.qemu_bin_dir is not None or sys.platform!='linux' or platform.machine() not in ('aarch64','riscv64'):
        p.error('--host-native requires a matching Linux AArch64 or RISC-V64 host and no QEMU directory')
    a.without_manager=True
elif a.qemu_bin_dir is None:
    p.error('supply a QEMU directory or --host-native')
if a.compiler_set is not None:
    if a.rebuilt is None:p.error('--compiler-set requires --rebuilt from a full --suite reconstruction')
    a.without_manager=True
if a.sdk_entry is not None and a.compiler_set is None:p.error('--sdk-entry requires --compiler-set')
if a.provider_bundle or a.cross_data or a.cross_symbol or a.multi_text or a.all_multi_text or a.ro_pool or a.ro_named or a.writable_provider or a.repeat_provider:a.without_manager=True
if a.without_manager:a.fresh_only=True
def run(*cmd,inp=b'',ok=True):
    r=subprocess.run(cmd,input=inp,capture_output=True,env={'PATH':'/nonexistent'},timeout=900)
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
            integrity=stage(integrity,'cao-workspace-integrity')
            link=stage(link,'cao-prel-link-trio')
            replay=stage(replay,'cao-workspace-replay')
            resolver=stage(resolver,'cao-workspace-range')
        if a.sdk_entry is not None:
            entry=a.sdk_entry.resolve()/f'cao-workspace-sdk-{t}'
            assert entry.read_bytes()==(sdk/'cao-workspace-sdk').read_bytes()
            entry=stage(entry,'cao-workspace-sdk')
            entry_prefix=target(entry,*(() if q is None else ('--runner',q)))
        reg=d/'registry';reg.mkdir()
        roles=('app','stdlib','provider')
        kinds=('app-function-pointer' if a.function_pointer else 'app-absolute-data' if a.absolute_data else 'app-data-origin' if a.data_origin else 'app-cross-data' if a.cross_data else 'app-cross-symbol' if a.cross_symbol else 'app-multi-text' if a.all_multi_text else 'app-multi' if a.multi_call_fixture or a.writable_provider else 'app-direct','stdlib-absolute-data' if a.absolute_data else 'stdlib-data-origin' if a.data_origin else 'stdlib-cross-data' if a.cross_data else 'stdlib-cross-symbol' if a.cross_symbol else 'stdlib-multi-text' if a.all_multi_text else 'stdlib','provider-bundle-3' if a.provider_bundle else 'provider-function-pointer' if a.function_pointer else 'provider-data-origin' if a.data_origin else 'provider-cross-data' if a.cross_data else 'provider-cross-symbol' if a.cross_symbol else 'provider-multi-text' if a.multi_text or a.all_multi_text else 'provider-repeat' if a.repeat_provider else 'provider-sections' if a.multi_data_sections else 'provider-bss' if a.bss_provider else 'provider-rw' if a.writable_provider else 'provider-ro-named' if a.ro_named else 'provider-ro-pool' if a.ro_pool else 'provider-long' if a.multi_call_fixture and t=='riscv64' else 'provider-stdlib')
        if a.absolute32:kinds=tuple(k+'-absolute32' for k in roles)
        if a.tail_branch:kinds=tuple(k+'-tail' for k in roles)
        if a.conditional_branch:kinds=tuple(k+'-conditional' for k in roles)
        if a.adr_address:kinds=tuple(k+'-adr-address' for k in roles)
        if a.literal_address:kinds=tuple(k+'-literal-address' for k in roles)
        if a.simd_address:kinds=tuple(k+'-simd-address' for k in roles)
        if a.page_address:kinds=tuple(k+'-page-address' for k in roles)
        if a.memory_address:kinds=tuple(k+'-memory-address' for k in roles)
        if a.interleaved_address:kinds=tuple(k+'-interleaved-address' for k in roles)
        if a.shared_high:kinds=tuple(k+'-shared-high' for k in roles)
        if a.narrow_address:kinds=tuple(k+'-narrow-address' for k in roles)
        if a.got_address:kinds=tuple(k+'-got-address' for k in roles)
        if a.rvc:kinds=tuple(k+'-rvc' for k in roles)
        if a.relax_hints:kinds=tuple(k+'-relax-hints' for k in roles)
        if a.fp_address:kinds=tuple(k+'-fp-address' for k in roles)
        if a.byte_pointer:kinds=('app-byte-pointer','stdlib-narrow-address','provider-narrow-address')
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
            if a.wide_raw_source:
                n=(65535,65536,65537)[i];b=src.read_bytes();assert len(b)<n;src.write_bytes(b+b' '*(n-len(b)))
            suffix='cmr' if a.provider_bundle and role=='provider' else 'o'
            obj=(FIX/f'{tag}-{k}.{suffix}').read_bytes();objects.append(obj)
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
            if a.sdk_entry is not None:
                bundle=lock.parent
                assert lock==bundle/'cao.resolved' and records==[bundle/f'{role}.cbl3' for role in roles]
                r=run(*entry_prefix,'--replay',staged,reg,ws,bundle,out,ok=ok)
            else:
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
                if a.sdk_entry is not None and solver==resolver:
                    r=run(*entry_prefix,'--fresh',staged,reg,ws,contract,out,ok=ok)
                else:
                    r=run(*first_cmd,solver,link,contract,out,ok=ok)
                if not ok: assert r.returncode==1 and not bad.exists() and not list(d.glob('*.cao-replay.*')),(r,out)
            def oracle(out,label,want,version):
                if a.rvc:assert struct.unpack_from('<I',(out/'app').read_bytes(),48)[0]==1
                approved=out/'cao.resolved'
                assert b'package\ttrio-provider\t'+version+b'\t' in approved.read_bytes()
                records=[out/f'{r}.cbl3' for r in roles]
                if a.wide_raw_source:
                    selected=[*sources[:2],sources[2] if version==b'1.0.0' else new_source]
                    for i,(record,source) in enumerate(zip(records,selected)):
                        raw=record.read_bytes();magic,arch,role,sl,al,ol=struct.unpack_from('<4sIIIII',raw)
                        b=source.read_bytes();assert (magic,arch,role,sl,al)==(b'CBL3',183 if t=='arm64' else 243,i+1,len(b),len(ABI))
                        assert len(raw)==216+sl+al+ol and raw[216:216+sl]==b and raw[216+sl:216+sl+al]==ABI
                        assert raw[24:216]==b''.join(h(x).encode() for x in (b,ABI,raw[216+sl+al:]))
                if not a.without_manager:
                    control=d/(label+'.resolved')
                    run(manager,'deps-lock',reg,ws,control)
                    assert approved.read_bytes()==control.read_bytes()
                    legacy=d/(label+'-legacy')
                    run(manager,'deps-exe',reg,ws,control,ROOT,legacy,'--armrv-objects',f'linux-{t}',*records,'--runner',q)
                    assert (out/'app').read_bytes()==legacy.read_bytes()
                    if a.wide_raw_source:
                        minted=d/(label+'-manager-author')
                        run(manager,'deps-exe',reg,ws,control,ROOT,minted,'--armrv-author',f'linux-{t}',abi,'--runner',q)
                        assert minted.read_bytes()==legacy.read_bytes()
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
            oracle(start,'first',42+bump,b'1.0.0')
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
            data=bytearray(objects[-1])
            if a.rvc:
                data=bytearray((FIX/'rv-provider-rvc-upgrade.o').read_bytes())
            elif a.provider_bundle:
                assert data[:4]==b'CMR1'
                at=8
                for i in range(struct.unpack_from('<I',data,4)[0]):
                    size=struct.unpack_from('<I',data,at)[0];at+=4
                    last=at;at+=size
                assert at==len(data)
                sh=struct.unpack_from('<Q',data,last+40)[0]+last
                text=[x for x in (struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i)
                    for i in range(struct.unpack_from('<H',data,last+60)[0])) if x[1:3]==(1,6) and x[5]]
                assert len(text)==1
                at=last+text[0][4]
                word=struct.unpack_from('<I',data,at)[0]
                assert word==(0x11000c00 if t=='arm64' else 0x00350513)
                struct.pack_into('<I',data,at,word+(0x400 if t=='arm64' else 0x100000))
            else:
                sh=struct.unpack_from('<Q',data,40)[0]
                ro=[x for x in (struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i)
                    for i in range(struct.unpack_from('<H',data,60)[0])) if x[1:3]==(1,3 if a.writable_provider else 2) and x[5]==(8 if a.cross_data else 16 if a.ro_pool or a.ro_named else 4)]
                if a.multi_data_sections:
                    ro=[x for x in ro if struct.unpack_from('<I',data,x[4])[0]==23]
                assert len(ro)==1
                at=ro[0][4]+(12 if a.ro_named else 8 if a.ro_pool else 0);struct.pack_into('<I',data,at,struct.unpack_from('<I',data,at)[0]+1)
            obj=d/'next.o';obj.write_bytes(data)
            run(sys.executable,EMIT,*(('--bundle',) if a.provider_bundle else ()),obj,new_source)
            if a.wide_raw_source:
                n=131073;b=new_source.read_bytes();assert len(b)<n;new_source.write_bytes(b+b' '*(n-len(b)))
            manifest(higher,new_source.read_bytes())
            mf=higher/'cao.package';mf.write_text(mf.read_text().replace('provider-next\t1.0.0','trio-provider\t1.1.0'))
            (reg/'cao.registry').write_text(registry+'package\ttrio-provider\t1.1.0\tprovider-next\n')
            next_out=d/'next';first(next_out)
            approved,records=oracle(next_out,'next',43+bump+extra,b'1.1.0')
            assert (start/'cao.resolved').read_bytes()==initial_lock and tree(start)==before
            replayed=d/'fresh-replay';build(replayed,lock=approved,records=records)
            assert tree(replayed)=={k:v for k,v in tree(next_out).items() if not k.endswith('.cbl3')}
            if a.wide_raw_source:
                old=d/'old-wide';build(old,lock=start/'cao.resolved',records=[start/f'{r}.cbl3' for r in roles])
                assert (old/'app').read_bytes()==(start/'app').read_bytes()
                before_src=new_source.read_bytes();new_source.write_bytes(before_src[:-1]+b'\n')
                build(bad,lock=approved,records=records,ok=False);new_source.write_bytes(before_src)
                # Corrupt the source byte of a CBL3 without changing its size.
                changed=d/'changed.cbl3';b=bytearray(records[-1].read_bytes());b[216+131072]^=1;changed.write_bytes(b)
                build(bad,lock=approved,records=[*records[:2],changed],ok=False)
                print(t,'exact raw CBL3 source sizes 65535/65536/65537/131073; author, reviewed and old lock; same-size source/record tamper rejected',flush=True)
            if a.cross_symbol or a.cross_data or a.provider_bundle:
                # Mint a legitimate new package manifest and source whose object
                # contains no definition of the app's additional named import.
                # Resolution and authoring can pass; the final link must refuse.
                saved_source=new_source.read_bytes()
                next_before=tree(next_out)
                saved_manifest=mf.read_bytes()
                if a.provider_bundle:
                    # Only remove the last member's definition; keep both callers.
                    missing=bytes(data[:last])+bytes(data[last:]).replace(b'helper2\0',b'helperZ\0')
                else:missing=bytes(data).replace(b'provider_zero\0',b'missing_zeros\0') if a.cross_data else bytes(data).replace(b'provider_extra\0',b'missing_target\0')
                assert missing!=data and len(missing)==len(data)
                obj.write_bytes(missing)
                run(sys.executable,EMIT,*(("--bundle",) if a.provider_bundle else ()),obj,new_source)
                manifest(higher,new_source.read_bytes())
                mf.write_text(mf.read_text().replace('provider-next\t1.0.0','trio-provider\t1.1.0'))
                first(bad,ok=False)
                assert tree(next_out)==next_before
                new_source.write_bytes(saved_source);mf.write_bytes(saved_manifest)
                print(t,'valid newly locked package with absent cross-object symbol refused without output',flush=True)
            if a.sdk_entry is not None:
                # No fallback when the short entry's SDK is wrong or incomplete.
                linker_bytes=link.read_bytes()
                link.write_bytes((ROOT/f'native-toolchain/experimental/linux-{other}/cao-prel-link-trio').read_bytes())
                first(bad,ok=False)
                link.unlink()
                first(bad,ok=False)
                link.write_bytes(linker_bytes);link.chmod(0o755)
                # Source-only entry uses the same range and workspace replay tools.
                pure=d/'source registry';pure.mkdir()
                package=pure/'source';(package/'fragments').mkdir(parents=True)
                (package/'LICENSE').write_bytes(lic)
                fragment=b"\xe8\x8d\x89\xc2\xb7\xc2\xb7\xe8\x89\xb9\n"
                (package/'fragments/emit.cao').write_bytes(fragment)
                manifest(package,fragment)
                (pure/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tsource\t1.0.0\tsource\n')
                simple=d/'source.workspace'
                simple.write_text('CAO-WORKSPACE\t1\nrequire\tsource\t^1.0.0\nuse\tsource\tfragment\temit\n')
                output=d/'source-out'
                run(*entry_prefix,'--source',staged,pure,simple,output)
                assert run(*target(output/'app')).stdout==b'\1'
                # Resolve without the build, compiler or linker executables.
                only=d/'resolve sdk';only.mkdir()
                for tool in (replay,resolver,integrity):
                    shutil.copy2(tool, only/tool.name)
                resolved=d/'resolved-only'
                run(*entry_prefix,'--resolve',only,pure,simple,resolved)
                assert {f.name for f in resolved.iterdir()}=={'cao.resolved','plan'}
                assert (resolved/'cao.resolved').read_bytes()==(output/'cao.resolved').read_bytes()
                locked_source=d/'locked-source'
                fallback=resolver.with_suffix('.unused')
                resolver.rename(fallback)
                try:
                    run(*entry_prefix,'--source-locked',staged,pure,simple,resolved,locked_source)
                    assert (locked_source/'app').read_bytes()==(output/'app').read_bytes()
                    # The new provider is already available, but a reviewed
                    # older workspace lock must keep the earlier one.
                    locked_bound=d/'locked-bound'
                    run(*entry_prefix,'--build-locked',staged,reg,ws,start,abi,locked_bound)
                    oracle(locked_bound,'locked-bound',42+bump,b'1.0.0')
                    assert tree(locked_bound)==before
                    run(*entry_prefix,'--build-locked',staged,reg,ws,start,abi,locked_bound,ok=False)
                    assert tree(locked_bound)==before
                    bad_approval=d/'bad-approval';bad_approval.mkdir()
                    (bad_approval/'cao.resolved').write_bytes(initial_lock[:-1]+b'X')
                    r=run(*entry_prefix,'--build-locked',staged,reg,ws,bad_approval,abi,bad,ok=False)
                    assert r.returncode==1 and not bad.exists() and not list(d.glob('*.cao-replay.*'))
                finally:
                    fallback.rename(resolver)
                print(t,'short SDK: resolve-only, locked source and locked bound build ran; stale and occupied outputs refused',flush=True)
            print(t,'host native' if a.host_native else 'QEMU','isolated SDK' if a.without_manager else 'caolib parity',f'first dependency and CBL3 locks; ^1.0.0 upgrade 1.0.0 -> 1.1.0, {42+bump} -> {43+bump+extra}; five refusals',flush=True)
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
        ro=[x for x in sections if x[1:3]==(1,3 if a.writable_provider else 2) and x[5]==4]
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
if a.target:cases=[case for case in cases if case[0]==a.target]
assert cases,"selected target does not match host"
with ThreadPoolExecutor(len(cases)) as pool:
    list(pool.map(lambda case:verify(*case),cases))
