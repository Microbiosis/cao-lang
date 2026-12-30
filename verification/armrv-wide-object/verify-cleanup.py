#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Discovery cache cleanup on success and late invalid classification."""
import argparse,json,shutil,subprocess as sp,tempfile,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from fixtures import h,members
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'armrv-wide-cmr1'))
from emit import source
root=Path(__file__).resolve().parents[2];fix=root/'verification/armrv-trio/fixtures'
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();assert __debug__
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';env={'PATH':'/nonexistent'};lic=(root/'LICENSE').read_bytes()
def verify(spec):
    t,isa,tag=spec;q=a.qemu.resolve()/('qemu-'+isa);dist=root/f'native-toolchain/experimental/linux-{t}'
    with tempfile.TemporaryDirectory(prefix='cao-object-cleanup-') as td:
        d=Path(td);sdk=d/'sdk';sdk.mkdir();reg=d/'reg';reg.mkdir();ws=d/'ws';contract=d/'abi';contract.write_bytes(abi)
        for name in ('cao-workspace-sdk','cao-workspace-build','cao-workspace-replay','cao-workspace-integrity','cao-workspace-range','cao-prel-link-trio'):shutil.copy2(dist/name,sdk/name)
        shutil.copy2(root/f'bootstrap/linux-{t}/cao',sdk/'compiler')
        entry=[q,sdk/'cao-workspace-sdk','--runner',q,'--fresh',sdk,reg,ws,contract]
        names=('app','stdlib','provider','aaa-helper','zzz-last')
        app=(fix/f'{tag}-app-direct.o').read_bytes();std=(fix/f'{tag}-stdlib.o').read_bytes();provider,helper,leaf=members((fix/f'{tag}-provider-bundle-3.cmr').read_bytes())
        def pkg(name,raw,deps=(),fragment='obj-emit'):
            dst=reg/name;(dst/'fragments').mkdir(parents=True,exist_ok=True);(dst/'LICENSE').write_bytes(lic);src=source(raw);(dst/'fragments'/(fragment+'.cao')).write_bytes(src)
            (dst/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\t{fragment}\t{h(src)}\n')
            if deps:(dst/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t1.0.0\n' for x in deps))
        for n,obj,deps in zip(names,(app,std,provider,helper,leaf),(('stdlib','provider'),(),('aaa-helper',),('zzz-last',),())):pkg(n,obj,deps,'emit' if n=='app' else 'obj-emit')
        (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{x}\t1.0.0\t{x}\n' for x in names))
        ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\temit\n')
        success=d/'success';r=sp.run([*entry,success],env=env,capture_output=True,timeout=1200);assert r.returncode==0,(t,r.stderr)
        assert (success/'app').is_file() and not list(d.glob('*.cao-replay.*'))
        # Last discovered fragment is malformed despite a freshly valid package
        # hash, so earlier classification cache files must be removed.
        pkg('zzz-last',b'X'*64)
        failed=d/'refused';r=sp.run([*entry,failed],env=env,capture_output=True,timeout=1200);assert r.returncode!=0 and not failed.exists() and not list(d.glob('*.cao-replay.*')),(t,r.returncode,r.stderr,list(d.iterdir()))
        return {'target':t,'native_private_stage_removed_after_success':True,'native_private_stage_removed_after_late_invalid_object':True,'failed_destination_absent':True}
with ThreadPoolExecutor(max_workers=2) as ex:rows=list(ex.map(verify,[('arm64','aarch64','arm'),('riscv64','riscv64','rv')]))
a.receipt.write_text(json.dumps({'schema':'cao-wide-object-cleanup-v1','targets':rows},indent=2)+'\n');print(json.dumps(rows),flush=True)
