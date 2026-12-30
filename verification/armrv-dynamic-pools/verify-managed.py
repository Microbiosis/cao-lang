#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Wide loaded sections through actual native and caolib package entrypoints."""
import argparse,hashlib,json,struct,subprocess as sp,tempfile,shutil,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[2];here=Path(__file__).resolve().parent;fix=root/'verification/armrv-trio/fixtures'
sys.path.insert(0,str(here.parent/'armrv-wide-cmr1'))
from emit import source
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--clang',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--target',choices=('arm64','riscv64'));a=p.parse_args();assert __debug__
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';env={'PATH':'/nonexistent'};lic=(root/'LICENSE').read_bytes();n=8193;pad=8192
def h(b):return hashlib.sha256(b).hexdigest()
def cbl(record):
    sl,al,ol=struct.unpack_from('<III',record,12);assert record[:4]==b'CBL3' and len(record)==216+sl+al+ol
    parts=(record[216:216+sl],record[216+sl:216+sl+al],record[216+sl+al:]);assert b''.join(h(x).encode() for x in parts)==record[24:216];return parts
def bundle(*items):return b'CMR1'+struct.pack('<I',len(items))+b''.join(struct.pack('<I',len(x))+x for x in items)
def verify(spec):
    t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa);host=root/'linux-x64/caolib';dist=root/f'native-toolchain/experimental/linux-{t}'
    def run(*cmd,data=b'',rc=0):
        r=sp.run([str(x) for x in cmd],input=data,capture_output=True,env=env,timeout=2400);assert r.returncode==rc,(t,cmd,r.returncode,rc,r.stderr[:400]);return r.stdout
    with tempfile.TemporaryDirectory(prefix='cao-dynamic-pools-managed-') as td:
        d=Path(td);sdk=d/'sdk';sdk.mkdir();reg=d/'registry';reg.mkdir();ws=d/'workspace';contract=d/'abi';contract.write_bytes(abi)
        for name in ('cao-workspace-sdk','cao-workspace-build','cao-workspace-replay','cao-workspace-integrity','cao-workspace-range','cao-prel-link-trio'):shutil.copy2(dist/name,sdk/name)
        shutil.copy2(root/f'bootstrap/linux-{t}/cao',sdk/'compiler');entry=[q,sdk/'cao-workspace-sdk','--runner',q]
        def asm(name,**defs):
            out=d/(name+'.o');flags=[] if t=='arm64' else ['-march=rv64im','-mabi=lp64']
            f=here/('data.S' if name.startswith('data') else 'provider.S')
            sp.run([a.clang,f'--target={isa}-linux-gnu',*flags,*[f'-D{k}={v}' for k,v in defs.items()],'-c',f,'-o',out],check=True,capture_output=True);return out.read_bytes()
        def pkg(name,raw,deps=(),fragment='emit',version='1.0.0'):
            folder=name+'-'+version.replace('.','-');p=reg/folder;(p/'fragments').mkdir(parents=True);(p/'LICENSE').write_bytes(lic);src=source(raw);(p/'fragments'/(fragment+'.cao')).write_bytes(src)
            (p/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\nfile\tfragment\t{fragment}\t{h(src)}\n')
            if deps:(p/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t^1.0.0\n' for x in deps))
            return f'package\t{name}\t{version}\t{folder}\n',src
        def app(exe,want):assert run(q,exe,data=struct.pack('<HH',9,10))==struct.pack('<H',want)
        def clean():assert not any('.cao-replay.' in x.name or x.name.startswith('.caolib-') for x in d.iterdir())
        raw=[(fix/f'{tag}-{k}.o').read_bytes() for k in ('app-direct','stdlib')]+[asm('local',SIZE=n,PAD=pad)]
        pkgs=[pkg('app',raw[0],('stdlib','provider')),pkg('stdlib',raw[1]),pkg('provider',raw[2])]
        (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(x[0] for x in pkgs));ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\temit\nuse\tstdlib\tfragment\temit\nuse\tprovider\tfragment\temit\n')
        first=d/'first';run(*entry,'--fresh',sdk,reg,ws,contract,first);app(first/'app',86);clean()
        records=[first/(x+'.cbl3') for x in ('app','stdlib','provider')];assert [cbl(x.read_bytes()) for x in records]==list(zip([x[1] for x in pkgs],[abi]*3,raw))
        replay=d/'replay';run(*entry,'--replay',sdk,reg,ws,first,replay);assert (first/'app').read_bytes()==(replay/'app').read_bytes();clean()
        dep=d/'dep';run(host,'deps-lock',reg,ws,dep);assert dep.read_bytes()==(first/'cao.resolved').read_bytes()
        for mint in (True,False):
            out=d/('author' if mint else 'reviewed');tail=('--armrv-author',f'linux-{t}',contract) if mint else ('--armrv-objects',f'linux-{t}',*records)
            run(host,'deps-exe',reg,ws,dep,root,out,*tail,'--runner',q);app(out,86);assert out.read_bytes()==(first/'app').read_bytes();clean()
        print(t,'wide local native + manager and reviewed locks',flush=True)
        reg=d/'auto-registry';reg.mkdir();cross=asm('cross',SIZE=n,PAD=pad,CROSS_DATA=1);data=asm('data',SIZE=n)
        pkgs=[pkg('app',raw[0],('stdlib','provider'),'emit'),pkg('stdlib',raw[1],fragment='obj-emit'),pkg('provider',cross,('data',),'obj-emit'),pkg('data',data,fragment='obj-emit')]
        db=reg/'cao.registry';row='CAO-REGISTRY\t1\n'+''.join(x[0] for x in pkgs);db.write_text(row);ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\temit\n')
        auto=d/'auto';run(*entry,'--fresh',sdk,reg,ws,contract,auto);app(auto/'app',86);assert (auto/'app').read_bytes()==(first/'app').read_bytes();clean()
        src,aa,pl=cbl((auto/'provider.cbl3').read_bytes());assert aa==abi and pl==bundle(cross,data) and src[:4]==b'CMS1' and len(src)==8+2*68
        for i,sc in enumerate(x[1] for x in pkgs[2:]):assert struct.unpack_from('<I',src,8+68*i)[0]==len(sc) and src[12+68*i:76+68*i].decode()==h(sc)
        updated=asm('data_new',SIZE=n,RO_VALUE=8);newrow,_=pkg('data',updated,fragment='obj-emit',version='1.1.0');db.write_text(row+newrow)
        new=d/'upgraded';run(*entry,'--fresh',sdk,reg,ws,contract,new);app(new/'app',87);assert b'data\t1.1.0' in (new/'cao.resolved').read_bytes();clean()
        old=d/'old';run(*entry,'--replay',sdk,reg,ws,auto,old);assert (old/'app').read_bytes()==(auto/'app').read_bytes();app(old/'app',86);clean()
        small=asm('data_small',SIZE=4096);badrow,_=pkg('data',small,fragment='obj-emit',version='1.2.0');db.write_text(row+newrow+badrow)
        bad=d/'failed';run(*entry,'--fresh',sdk,reg,ws,contract,bad,rc=1);assert not bad.exists();clean()
        print(t,'wide cross-object discovery, upgrade + old lock, extent refusal',flush=True)
        return {'target':t,'runtime':'matching QEMU-user','each_data_pool_bytes':n,'loaded_code_padding_bytes':pad,'raw_object_bytes':len(raw[2]),'cross_cmr1_bytes':len(pl),'native_and_manager_author_reviewed':True,'cms1_exact':True,'automatic_discovery':True,'upgrade_results':[86,87,86],'old_lock_exact':True,'extent_failure_no_output':True,'private_stage_cleanup':True,'path_empty':True}
specs=[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)];specs=[s for s in specs if not a.target or s[0]==a.target]
with ThreadPoolExecutor(max_workers=len(specs)) as ex:rows=list(ex.map(verify,specs))
a.receipt.write_text(json.dumps({'schema':'cao-armrv-dynamic-pools-managed-v1','targets':rows},indent=2)+'\n');print(json.dumps(rows),flush=True)
