#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exact wide raw ELF through real package/lock/compile/reviewed paths."""
import argparse,json,struct,subprocess as sp,tempfile,shutil,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from fixtures import h,members,pack,move,archive
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'armrv-wide-cmr1'))
from emit import source
root=Path(__file__).resolve().parents[2];fix=root/'verification/armrv-trio/fixtures'
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--target',choices=('arm64','riscv64'));a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'};abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';lic=(root/'LICENSE').read_bytes()
def cbl(record):
    sl,al,ol=struct.unpack_from('<III',record,12);assert record[:4]==b'CBL3' and len(record)==216+sl+al+ol
    parts=(record[216:216+sl],record[216+sl:216+sl+al],record[216+sl+al:]);assert b''.join(h(x).encode() for x in parts)==record[24:216];return parts
def verify(spec):
    t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);host=root/'linux-x64/caolib';dist=root/f'native-toolchain/experimental/linux-{t}'
    def run(*cmd,data=b'',rc=0):
        r=sp.run([str(x) for x in cmd],input=data,capture_output=True,env=env,timeout=2400);assert r.returncode==rc,(t,cmd,r.returncode,rc,r.stderr[:400]);return r.stdout
    with tempfile.TemporaryDirectory(prefix='cao-wide-object-managed-') as td:
        d=Path(td);sdk=d/'sdk';sdk.mkdir();reg=d/'registry';reg.mkdir();ws=d/'workspace';contract=d/'abi';contract.write_bytes(abi)
        for name in ('cao-workspace-sdk','cao-workspace-build','cao-workspace-replay','cao-workspace-integrity','cao-workspace-range','cao-prel-link-trio'):shutil.copy2(dist/name,sdk/name)
        shutil.copy2(root/f'bootstrap/linux-{t}/cao',sdk/'compiler')
        entry=[q,sdk/'cao-workspace-sdk','--runner',q]
        def pkg(name,raw,deps=(),fragment='emit'):
            p=reg/name;(p/'fragments').mkdir(parents=True);(p/'LICENSE').write_bytes(lic);src=source(raw);(p/'fragments'/(fragment+'.cao')).write_bytes(src)
            (p/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\t{fragment}\t{h(src)}\n')
            if deps:(p/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t1.0.0\n' for x in deps))
            return src
        def registry(names):(reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{x}\t1.0.0\t{x}\n' for x in names))
        def app(exe,want):assert run(q,exe,data=struct.pack('<HH',9,10))==struct.pack('<H',want)
        def clean():assert not any('.cao-replay.' in x.name or x.name.startswith('.caolib-') for x in d.iterdir())
        raw=[move((fix/f'{tag}-{n}.o').read_bytes(),65537) for n in ('app-direct','stdlib','provider')]
        sources=[pkg('app',raw[0],('stdlib','provider')),pkg('stdlib',raw[1]),pkg('provider',raw[2])];registry(('app','stdlib','provider'));ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\temit\nuse\tstdlib\tfragment\temit\nuse\tprovider\tfragment\temit\n')
        first=d/'first';run(*entry,'--fresh',sdk,reg,ws,contract,first);app(first/'app',42);clean()
        records=[first/(x+'.cbl3') for x in ('app','stdlib','provider')];assert [cbl(x.read_bytes()) for x in records]==list(zip(sources,[abi]*3,raw))
        print(t,'wide raw explicit native author',flush=True)
        replay=d/'replay';run(*entry,'--replay',sdk,reg,ws,first,replay);assert (replay/'app').read_bytes()==(first/'app').read_bytes();app(replay/'app',42);clean()
        dep=d/'dep';run(host,'deps-lock',reg,ws,dep);assert dep.read_bytes()==(first/'cao.resolved').read_bytes()
        for author in (False,True):
            out=d/('manager-author' if author else 'manager-reviewed');tail=('--armrv-author',f'linux-{t}',contract) if author else ('--armrv-objects',f'linux-{t}',*records)
            run(host,'deps-exe',reg,ws,dep,root,out,*tail,'--runner',q);assert out.read_bytes()==(first/'app').read_bytes();app(out,42);clean()
        tamper=d/'tamper';bad=bytearray(records[1].read_bytes());bad[-1]^=1;tamper.write_bytes(bad)
        out=d/'refused';run(host,'deps-exe',reg,ws,dep,root,out,'--armrv-objects',f'linux-{t}',records[0],tamper,records[2],'--runner',q,rc=1);assert not out.exists();clean()
        print(t,'wide raw reviewed native and caolib author + replay',flush=True)
        # Each classification uses a wide raw ELF/ordinary ar private file.
        # The archive is not expanded by the package manager.
        reg=d/'auto-registry';reg.mkdir();orig=members((fix/f'{tag}-provider-bundle-3.cmr').read_bytes());wide=[move(x,65537) for x in orig];arc=archive(wide[1:]);names=('app','stdlib','provider','archive');payloads=[*raw[:2],wide[0],arc];deps=[('stdlib','provider'),(),('archive',),()]
        auto_src=[pkg(n,o,dd,'emit' if n=='app' else 'obj-emit') for n,o,dd in zip(names,payloads,deps)];registry(names);ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\temit\n')
        auto=d/'auto';run(*entry,'--fresh',sdk,reg,ws,contract,auto);app(auto/'app',24);clean()
        src,aa,payload=cbl((auto/'provider.cbl3').read_bytes());assert aa==abi and payload==pack([wide[0],arc]) and src[:4]==b'CMS1' and len(src)==8+2*68
        for i,sc in enumerate(auto_src[2:]):assert struct.unpack_from('<I',src,8+68*i)[0]==len(sc) and src[12+68*i:76+68*i].decode()==h(sc)
        old=d/'auto-replay';run(*entry,'--replay',sdk,reg,ws,auto,old);assert (old/'app').read_bytes()==(auto/'app').read_bytes();app(old/'app',24);clean()
        print(t,'wide discovered archive, CMS1 exact and reviewed replay',flush=True)
        return {'target':t,'runtime':'matching QEMU-user','raw_elf_bytes_each':65537,'raw_source_sizes':list(map(len,sources)),'native_author_and_reviewed':True,'manager_author_and_reviewed':True,'same_size_tamper_no_output':True,'archive_bytes':len(arc),'archive_member_sizes':list(map(len,wide[1:])),'auto_cmr1_bytes':len(payload),'cms1_exact':True,'auto_reviewed':True,'private_stage_cleanup':True,'raw_result':42,'archive_result':24,'path_empty':True}
specs=[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)];specs=[s for s in specs if not a.target or s[0]==a.target]
with ThreadPoolExecutor(max_workers=len(specs)) as ex:rows=list(ex.map(verify,specs))
a.receipt.write_text(json.dumps({'schema':'cao-wide-object-managed-v1','targets':rows},indent=2)+'\n');print(json.dumps(rows),flush=True)
