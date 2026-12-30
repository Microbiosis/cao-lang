#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Real managed high-count named imports and paired address relocations."""
import argparse,json,struct,subprocess as sp,tempfile,shutil,sys,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from fixtures import root,fix,assemble,counts,replace_reloc
here=Path(__file__).resolve().parent;sys.path.insert(0,str(here.parent/'armrv-wide-cmr1'))
from emit import source
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--clang',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--target',choices=('arm64','riscv64'));a=p.parse_args();assert __debug__
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';env={'PATH':'/nonexistent'};lic=(root/'LICENSE').read_bytes();n=128;h=lambda b:hashlib.sha256(b).hexdigest()
def cbl(record):
    sl,al,ol=struct.unpack_from('<III',record,12);assert record[:4]==b'CBL3' and len(record)==216+sl+al+ol
    parts=(record[216:216+sl],record[216+sl:216+sl+al],record[216+sl+al:]);assert b''.join(h(x).encode() for x in parts)==record[24:216];return parts
def verify(spec):
    t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);host=root/'linux-x64/caolib';dist=root/f'native-toolchain/experimental/linux-{t}'
    def run(*cmd,data=b'',rc=0):
        r=sp.run([str(x) for x in cmd],input=data,capture_output=True,env=env,timeout=2400);assert r.returncode==rc,(t,cmd,r.returncode,rc,r.stderr[:400]);return r.stdout
    with tempfile.TemporaryDirectory(prefix='cao-dynamic-tables-managed-') as td:
        d=Path(td);sdk=d/'sdk';sdk.mkdir();reg=d/'registry';reg.mkdir();ws=d/'workspace';contract=d/'abi';contract.write_bytes(abi)
        for name in ('cao-workspace-sdk','cao-workspace-build','cao-workspace-replay','cao-workspace-integrity','cao-workspace-range','cao-prel-link-trio'):shutil.copy2(dist/name,sdk/name)
        shutil.copy2(root/f'bootstrap/linux-{t}/cao',sdk/'compiler');entry=[q,sdk/'cao-workspace-sdk','--runner',q]
        def pkg(name,raw,deps=(),fragment='emit',version='1.0.0'):
            folder=name+'-'+version.replace('.','-');p=reg/folder;(p/'fragments').mkdir(parents=True);(p/'LICENSE').write_bytes(lic);src=source(raw);(p/'fragments'/(fragment+'.cao')).write_bytes(src)
            (p/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\nfile\tfragment\t{fragment}\t{h(src)}\n')
            if deps:(p/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t^1.0.0\n' for x in deps))
            return f'package\t{name}\t{version}\t{folder}\n',src
        def app(exe,want):assert run(q,exe,data=struct.pack('<HH',9,10))==struct.pack('<H',want)
        def clean():assert not any('.cao-replay.' in x.name or x.name.startswith('.caolib-') for x in d.iterdir())
        raw=[(fix/f'{tag}-app-direct.o').read_bytes(),assemble(a.clang,d,isa,'stdlib-wide-data',n),assemble(a.clang,d,isa,'provider-pairs',n)]
        pkgs=[pkg('app',raw[0],('stdlib','provider')),pkg('stdlib',raw[1]),pkg('provider',raw[2])]
        (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(x[0] for x in pkgs));ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\temit\nuse\tstdlib\tfragment\temit\nuse\tprovider\tfragment\temit\n')
        first=d/'first';run(*entry,'--fresh',sdk,reg,ws,contract,first);app(first/'app',147);clean()
        records=[first/(x+'.cbl3') for x in ('app','stdlib','provider')];assert [cbl(x.read_bytes()) for x in records]==list(zip([x[1] for x in pkgs],[abi]*3,raw))
        replay=d/'replay';run(*entry,'--replay',sdk,reg,ws,first,replay);assert (first/'app').read_bytes()==(replay/'app').read_bytes();clean()
        dep=d/'dep';run(host,'deps-lock',reg,ws,dep);assert dep.read_bytes()==(first/'cao.resolved').read_bytes()
        for mint in (True,False):
            out=d/('author' if mint else 'reviewed');tail=('--armrv-author',f'linux-{t}',contract) if mint else ('--armrv-objects',f'linux-{t}',*records)
            run(host,'deps-exe',reg,ws,dep,root,out,*tail,'--runner',q);app(out,147);assert out.read_bytes()==(first/'app').read_bytes();clean()
        print(t,'128 imports / 256 RELA native + manager authored and reviewed',flush=True)
        reg=d/'auto-registry';reg.mkdir()
        pkgs=[pkg('app',raw[0],('stdlib','provider'),'emit'),pkg('stdlib',raw[1],fragment='obj-emit'),pkg('provider',raw[2],fragment='obj-emit')]
        db=reg/'cao.registry';row='CAO-REGISTRY\t1\n'+''.join(x[0] for x in pkgs);db.write_text(row);ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\temit\n')
        auto=d/'auto';run(*entry,'--fresh',sdk,reg,ws,contract,auto);app(auto/'app',147);assert (auto/'app').read_bytes()==(first/'app').read_bytes();clean()
        for i,name in enumerate(('app','stdlib','provider')):assert cbl((auto/(name+'.cbl3')).read_bytes())==(pkgs[i][1],abi,raw[i])
        updated=assemble(a.clang,d,isa,'stdlib-wide-data',n,upgrade=True);newrow,_=pkg('stdlib',updated,fragment='obj-emit',version='1.1.0');db.write_text(row+newrow)
        new=d/'upgraded';run(*entry,'--fresh',sdk,reg,ws,contract,new);app(new/'app',148);assert b'stdlib\t1.1.0' in (new/'cao.resolved').read_bytes();clean()
        old=d/'old';run(*entry,'--replay',sdk,reg,ws,auto,old);assert (old/'app').read_bytes()==(auto/'app').read_bytes();app(old/'app',147);clean()
        obj=replace_reloc(raw[2],'wide_data_127','wide_data_0');badrow,_=pkg('provider',obj,fragment='obj-emit',version='1.1.0');db.write_text(row+newrow+badrow)
        bad=d/'failed';run(*entry,'--fresh',sdk,reg,ws,contract,bad,rc=1);assert not bad.exists();clean()
        print(t,'automatic discovery, upgrade and old lock, unused high import rejected',flush=True)
        return {'target':t,'runtime':'matching QEMU-user','named_imports':n,'provider':counts(raw[2]),'stdlib':counts(raw[1]),'native_and_manager_author_reviewed':True,'automatic_discovery':True,'upgrade_results':[147,148,147],'old_lock_exact':True,'unused_high_import_no_output':True,'private_stage_cleanup':True,'path_empty':True}
specs=[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)];specs=[s for s in specs if not a.target or s[0]==a.target]
with ThreadPoolExecutor(max_workers=len(specs)) as ex:rows=list(ex.map(verify,specs))
a.receipt.write_text(json.dumps({'schema':'cao-armrv-dynamic-tables-managed-v1','targets':rows},indent=2)+'\n');print(json.dumps(rows),flush=True)
