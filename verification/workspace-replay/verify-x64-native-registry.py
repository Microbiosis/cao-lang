#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""One native registry/build transaction from pinned local packages."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

repo=Path(__file__).resolve().parents[2]
g1,g2=map(lambda p:Path(p).resolve(),sys.argv[1:])
names=('cao','cao-workspace-range','cao-workspace-replay','cao-workspace-build','cao-integrity','cao-package-pack')
def run(*args,ok=True):
    r=subprocess.run(args,env={'PATH':'/nonexistent'},capture_output=True,timeout=180)
    assert (r.returncode==0)==ok,(args,r.returncode,r.stderr)
    return r.stdout
def tree(path):return {str(p.relative_to(path)):p.read_bytes() for p in path.rglob('*') if p.is_file()}
def digest(data):return sha256(data).hexdigest()
with tempfile.TemporaryDirectory(prefix='cao native registry ') as tmp:
    root=Path(tmp);sdk=[]
    for src,name in [(g1,'generation 1'),(g2,'generation 2')]:
        d=root/name;d.mkdir();sdk.append(d)
        for n in names:shutil.copy2(src/n,d/n)
    a,b=sdk;assert tree(a)==tree(b)
    source=root/'sources';source.mkdir()
    lic=(repo/'LICENSE').read_bytes()
    def pkg(dirname,name,version,code,deps):
        p=source/dirname;(p/'fragments').mkdir(parents=True)
        (p/'LICENSE').write_bytes(lic);(p/'fragments/part.cao').write_text(code+'\n')
        (p/'cao.index').write_text(f'CAO-INDEX\t1\npackage\t{name}\t{version}\nfile\tfragment\tpart\n')
        if deps is not None:(p/'cao.deps').write_text(deps)
        run(a/'cao-workspace-build','--sdk-pack',a,p,p/'cao.index',p/'cao.package')
        def sha(file):
            s=run(b/'cao-integrity','sha256',file).decode().strip()
            assert s==digest(file.read_bytes());return s
        return (p,sha(p/'cao.package'),sha(p/'cao.deps') if (p/'cao.deps').exists() else '-')
    base=pkg('base','base','1.0.0','草·','CAO-DEPS\t2\neffect\tfragment\tpart\tpure\n')
    provider=pkg('provider','provider','1.0.0','草·？艹','CAO-DEPS\t2\neffect\tfragment\tpart\twrite\nrequire\tbase\t1.0.0\n')
    nextp=pkg('next','provider','1.1.0','草·草·？艹','CAO-DEPS\t2\neffect\tfragment\tpart\twrite\nrequire\tbase\t1.0.0\n')
    ws=root/'workspace';body='CAO-WORKSPACE\t2\nallow\twrite\nrequire\tprovider\t^1.0.0\nuse\tbase\tfragment\tpart\nuse\tprovider\tfragment\tpart\n'
    ws.write_text(body)
    def registry(sdk,dest,*triples,ok=True):
        return run(sdk/'cao-workspace-build','--sdk-registry',sdk,dest,*triples,ok=ok)
    def build(sdk,ws,dest,*triples,ok=True):
        return run(sdk/'cao-workspace-build','--sdk-registry-build',sdk,ws,dest,*triples,ok=ok)
    first=root/'initial';first2=root/'initial G2'
    inputs=base+provider
    build(a,ws,first,*inputs);build(b,ws,first2,*inputs)
    assert tree(first)==tree(first2)
    assert run(first/'build/app')==b'2\n'
    assert (first/'workspace').read_bytes()==ws.read_bytes()
    expected='CAO-REGISTRY\t1\npackage\tbase\t1.0.0\tpkg-000\npackage\tprovider\t1.0.0\tpkg-001\n'
    assert (first/'registry/cao.registry').read_text()==expected
    for i,p in enumerate((base,provider)):
        assert tree(first/'registry'/f'pkg-{i:03}')=={k:v for k,v in tree(p[0]).items() if k!='cao.index'}
    registry_only=root/'standalone';registry(b,registry_only,*inputs)
    assert tree(registry_only)==tree(first/'registry')
    new=root/'new';all_inputs=inputs+nextp
    build(b,ws,new,*all_inputs)
    assert run(new/'build/app')==b'3\n'
    assert (new/'registry/cao.registry').read_text()==expected+'package\tprovider\t1.1.0\tpkg-002\n'
    assert b'package\tprovider\t1.1.0\t' in (new/'build/cao.resolved').read_bytes()
    # The original and upgraded bundles are self-contained. No source package
    # or live input workspace path is needed for the approved replay.
    original=tree(first);updated=tree(new)
    ws.write_text('changed input workspace\n')
    (provider[0]/'fragments/part.cao').write_text('草艹\n')
    old_replay=root/'old replay';new_replay=root/'new replay'
    run(b/'cao-workspace-build','--sdk-locked',b,first/'registry',first/'workspace',first/'build/cao.resolved',old_replay)
    run(a/'cao-workspace-build','--sdk-locked',a,new/'registry',new/'workspace',new/'build/cao.resolved',new_replay)
    assert tree(old_replay)==tree(first/'build') and tree(new_replay)==tree(new/'build')
    assert tree(first)==original and tree(new)==updated
    ws.write_text(body)
    bad=root/'absent';refused=0
    def reject_build(*p,w=ws,dest=bad,s=b):
        global refused
        build(s,w,dest,*p,ok=False);refused+=1
        if dest==bad:assert not dest.exists() and not dest.is_symlink()
    reject_build(*inputs) # stale original source
    (provider[0]/'fragments/part.cao').write_bytes((first/'registry/pkg-001/fragments/part.cao').read_bytes())
    # Duplicate, wrong approval, malformed input, missing dependency,
    # source and workspace symlink, wrong helper, occupied destination.
    reject_build(*(inputs+base))
    reject_build(*(base+(provider[0],'0'*64,provider[2])))
    reject_build(*(base+(provider[0],provider[1],'0'*64)))
    reject_build(*base)
    reject_build(*provider) # dependency absent
    reject_build(*inputs[:-1])
    reject_build(*(inputs*25)) # repeated identities, not an argument-count quota
    (root/'invalid.workspace').write_text('bad\n')
    reject_build(*inputs,w=root/'invalid.workspace')
    disallowed=root/'pure.workspace';disallowed.write_text(body.replace('allow\twrite','allow\tpure'))
    reject_build(*inputs,w=disallowed)
    symlink=root/'ws link';symlink.symlink_to(ws);reject_build(*inputs,w=symlink)
    alias=root/'pkg link';alias.symlink_to(base[0],target_is_directory=True)
    reject_build(*( (alias,base[1],base[2])+provider ))
    occupied=root/'occupied';occupied.mkdir();(occupied/'keep').write_text('keep')
    reject_build(*inputs,dest=occupied);assert tree(occupied)=={'keep':b'keep'}
    dangling=root/'dangling';dangling.symlink_to(root/'not-created');reject_build(*inputs,dest=dangling);assert dangling.is_symlink() and not dangling.exists()
    broken=root/'bad SDK';shutil.copytree(b,broken)
    (broken/'cao-workspace-range').unlink();reject_build(*inputs,s=broken)
    (broken/'cao-package-pack').unlink();reject_build(*inputs,s=broken)
    # Registry-only entry must also clean failed partial installs.
    for triples in (inputs+base,base+(provider[0],'0'*64,provider[2])):
        registry(b,bad,*triples,ok=False)
        assert not bad.exists();refused+=1
    # Same destination racing from two complete native SDKs: only one wins.
    dest=root/'race'
    def race(s):
        r=subprocess.run([s/'cao-workspace-build','--sdk-registry-build',s,ws,dest,*inputs],env={'PATH':'/nonexistent'},capture_output=True,timeout=180)
        return r.returncode
    with ThreadPoolExecutor(2) as pool:codes=list(pool.map(race,sdk))
    assert sorted(codes)==[0,1] and tree(dest)==original
    assert not list(root.rglob('*.cao-replay.*'))
    # Independent caolib development oracle only, outside actual SDK path.
    oracle=root/'oracle.lock'
    run(repo/'linux-x64/caolib','deps-lock',new/'registry',new/'workspace',oracle)
    assert oracle.read_bytes()==(new/'build/cao.resolved').read_bytes()
    print(f'One-command native local registry/install/resolve/lock/build 2→3, dual-generation identical, standalone registry identical, locked replay from bundled snapshot; {refused} refusals and one concurrent winner.',flush=True)
