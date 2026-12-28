#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Public ARM64 SDK fresh/upgrade/old-lock test for literal data loads."""
import argparse,hashlib,json,shutil,struct,subprocess,sys,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('qemu',type=Path)
p.add_argument('--sdk',type=Path,required=True,help='target-native reconstructed SDK directory (compiler + helpers)')
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args()
assert __debug__
q=a.qemu.resolve()/'qemu-aarch64'
sdk=a.sdk.resolve()
roles=('app','stdlib','provider')
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
def h(b):return hashlib.sha256(b).hexdigest()
def run(exe,*args,data=b'',rc=0):
    r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=3600)
    assert r.returncode==rc,(r.args,r.returncode,r.stderr[:200])
    return r.stdout
def tree(p):return {str(x.relative_to(p)):x.read_bytes() for x in p.rglob('*') if x.is_file()}
def upgrade(raw):
    b=bytearray(raw);sh=struct.unpack_from('<Q',b,40)[0]
    n,st=struct.unpack_from('<HH',b,60)
    hdr=[struct.unpack_from('<IIQQQQIIQQ',b,sh+64*i) for i in range(n)]
    names=b[hdr[st][4]:hdr[st][4]+hdr[st][5]]
    ro=next(x for x in hdr if names[x[0]:].split(b'\0')[0]==b'.rodata')
    assert struct.unpack_from('<I',b,ro[4])[0]==23
    struct.pack_into('<I',b,ro[4],24);return bytes(b)
with tempfile.TemporaryDirectory(prefix='cao-literal-sdk-') as t:
    d=Path(t); reg=d/'registry';reg.mkdir();workspace=d/'workspace';contract=d/'abi';contract.write_bytes(abi)
    lic=(root/'LICENSE').read_bytes(); rows='CAO-REGISTRY\t1\n'
    objects=[(here/'fixtures'/f'arm-{role}-literal-address.o').read_bytes() for role in roles]
    sources={}
    def package(folder,role,version,raw):
        pkg=reg/folder;(pkg/'fragments').mkdir(parents=True)
        (pkg/'LICENSE').write_bytes(lic)
        # A compact equivalent Cao object emitter reduces QEMU compile time.
        # All bytes in the object lock are checked against the original
        # assembler fixture after the public target-native build.
        obj=d/'temp.o';obj.write_bytes(raw);source=pkg/'fragments/emit.cao'
        subprocess.run([sys.executable,root/'verification/armrv-pair/emit.py','--packed',obj,source],check=True)
        src=source.read_bytes();sources[(role,version)]=src
        (pkg/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\ttrio-{role}\t{version}\nlicense\t{h(lic)}\nfile\tfragment\temit\t{h(src)}\n')
        deps={'app':[('stdlib','1.0.0'),('provider','^1.0.0')],'stdlib':[],'provider':[('stdlib','1.0.0')]}[role]
        if deps:(pkg/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\ttrio-{name}\t{v}\n' for name,v in deps))
        return f'package\ttrio-{role}\t{version}\t{folder}\n'
    for role,raw in zip(roles,objects):rows+=package('trio-'+role,role,'1.0.0',raw)
    registry=reg/'cao.registry';registry.write_text(rows)
    workspace.write_text('CAO-WORKSPACE\t1\nrequire\ttrio-app\t^1.0.0\n'+''.join(f'use\ttrio-{role}\tfragment\temit\n' for role in roles))
    stage=d/'sdk';stage.mkdir()
    for name in ('compiler','cao-workspace-sdk','cao-workspace-build','cao-workspace-integrity','cao-workspace-replay','cao-workspace-range','cao-prel-link-trio'):
        shutil.copy2(sdk/name,stage/name)
    entry=stage/'cao-workspace-sdk';link=stage/'cao-prel-link-trio'
    prefix=('--runner',q)
    records={}
    def check(bundle,version,raws,bias):
        assert b'package\ttrio-provider\t'+version.encode()+b'\t' in (bundle/'cao.resolved').read_bytes()
        lock_bytes=[]
        for i,(role,raw) in enumerate(zip(roles,raws)):
            src=sources[(role,version if role=='provider' else '1.0.0')]
            assert run(link,'--author-'+role,data=struct.pack('<4sIII',b'CBI3',len(src),len(abi),len(raw))+src+abi+raw)==(bundle/f'{role}.cbl3').read_bytes()
            lock_bytes.append((bundle/f'{role}.cbl3').read_bytes())
        assert run(link,data=b''.join(lock_bytes))==(bundle/'app').read_bytes()
        assert run(bundle/'app',data=struct.pack('<HH',9,10))==struct.pack('<H',bias+19)
        assert run(bundle/'app',data=struct.pack('<HH',65535,1),rc=6)==b''
        records[version]={'app':h((bundle/'app').read_bytes()),'locks':{r:h(x) for r,x in zip(roles,lock_bytes)},'source_sizes':{role:len(sources[(role,version if role=='provider' else '1.0.0')]) for role in roles}}
    old=d/'old'
    run(entry,*prefix,'--fresh',stage,reg,workspace,contract,old)
    check(old,'1.0.0',objects,59);old_tree=tree(old)
    print('fresh 1.0.0, original object and locks exact, 78',flush=True)
    newer=upgrade(objects[2]);rows+=package('provider-next','provider','1.1.0',newer);registry.write_text(rows)
    updated=d/'updated'
    run(entry,*prefix,'--fresh',stage,reg,workspace,contract,updated)
    check(updated,'1.1.0',objects[:2]+[newer],60)
    assert tree(old)==old_tree and (updated/'app').read_bytes()!=(old/'app').read_bytes()
    print('fresh 1.1.0, upgraded provider and locks exact, 79',flush=True)
    again=d/'again'
    run(entry,*prefix,'--build-locked',stage,reg,workspace,old,contract,again)
    check(again,'1.0.0',objects,59);assert tree(again)==old_tree
    print('approved old dependency lock rebuilt, exact old image 78',flush=True)
    replay=d/'replay'
    run(entry,*prefix,'--replay',stage,reg,workspace,updated,replay)
    assert tree(replay)=={k:v for k,v in tree(updated).items() if not k.endswith('.cbl3')}
    print('new object lock replay exact',flush=True)
    bad=d/'bad'; stale=d/'stale';stale.mkdir()
    (stale/'cao.resolved').write_bytes((old/'cao.resolved').read_bytes()[:-1]+b'X')
    run(entry,*prefix,'--build-locked',stage,reg,workspace,stale,contract,bad,rc=1)
    assert not bad.exists() and tree(old)==old_tree
    result={'schema':'cao-arm64-literal-load-public-sdk-v1','runtime':'QEMU-user','empty_path':True,'sdk_products':{x.name:h(x.read_bytes()) for x in stage.iterdir()},'records':records,'first_upgrade_old':[78,79,78],'old_dependency_lock_exact':True,'new_object_lock_replay_exact':True,'stale_approval_refused':True,'physical_hardware_verified':False}
a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
