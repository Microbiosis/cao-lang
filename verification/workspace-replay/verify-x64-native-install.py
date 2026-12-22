#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Pinned native install -> registry -> resolve/build/locked replay."""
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
    r=subprocess.run(args,env={'PATH':'/nonexistent'},capture_output=True,timeout=120)
    assert (r.returncode==0)==ok,(args,r.returncode,r.stderr)
    return r.stdout
def tree(path):return {str(p.relative_to(path)):p.read_bytes() for p in path.rglob('*') if p.is_file()}
def digest(data):return sha256(data).hexdigest()

with tempfile.TemporaryDirectory(prefix='cao native install ') as tmp:
    root=Path(tmp); sdk=[]
    for src,label in [(g1,'G1 SDK'),(g2,'G2 SDK')]:
        out=root/label;out.mkdir();sdk.append(out)
        for n in names:shutil.copy2(src/n,out/n)
    a,b=sdk;assert tree(a)==tree(b)
    source_root=root/'untrusted source';source_root.mkdir()
    reg=root/'registry';reg.mkdir()
    lic=(repo/'LICENSE').read_bytes()
    def pack(sdk,pkg):
        run(sdk/'cao-workspace-build','--sdk-pack',sdk,pkg,pkg/'cao.index',pkg/'cao.package')
    def pins(sdk,pkg):
        def sha(p):
            ref=run(sdk/'cao-integrity','sha256',p).decode().strip()
            assert ref==digest(p.read_bytes())
            return ref
        return sha(pkg/'cao.package'),sha(pkg/'cao.deps') if (pkg/'cao.deps').exists() else '-'
    def install(sdk,pkg,dest,m,d,ok=True):
        return run(sdk/'cao-workspace-build','--sdk-install',sdk,pkg,dest,m,d,ok=ok)
    def mkpkg(dirname,name,version,code,deps=None):
        p=source_root/dirname;(p/'fragments').mkdir(parents=True)
        (p/'LICENSE').write_bytes(lic)
        (p/'fragments/part.cao').write_text(code+'\n')
        (p/'cao.index').write_text(f'CAO-INDEX\t1\npackage\t{name}\t{version}\nfile\tfragment\tpart\n')
        if deps is not None:(p/'cao.deps').write_text(deps)
        pack(a,p);return p
    def verified_install(p,name):
        m,d=pins(a,p);dest=reg/name;mirror=root/(name+' mirror')
        install(a,p,dest,m,d);install(b,p,mirror,m,d)
        assert tree(dest)==tree(mirror)
        expected={k:v for k,v in tree(p).items() if k!='cao.index'}
        assert tree(dest)==expected
        assert {x.name for x in dest.iterdir() if x.is_dir()}=={'fragments','tools','examples'}
        return dest,m,d
    base=mkpkg('base-src','base','1.0.0','草·','CAO-DEPS\t2\neffect\tfragment\tpart\tpure\n')
    provider=mkpkg('provider-src','provider','1.0.0','草·？艹','CAO-DEPS\t2\neffect\tfragment\tpart\twrite\nrequire\tbase\t1.0.0\n')
    baseloc,_,_=verified_install(base,'base')
    loc,m,d=verified_install(provider,'provider')
    initial='CAO-REGISTRY\t1\npackage\tbase\t1.0.0\tbase\npackage\tprovider\t1.0.0\tprovider\n'
    (reg/'cao.registry').write_text(initial)
    ws=root/'workspace'
    body='CAO-WORKSPACE\t2\nallow\twrite\nrequire\tprovider\t^1.0.0\nuse\tbase\tfragment\tpart\nuse\tprovider\tfragment\tpart\n'
    ws.write_text(body)
    # Build only installed data, even when authoring source has been modified.
    (provider/'fragments/part.cao').write_text('操？\n')
    bad=root/'absent'
    install(b,provider,bad,m,d,ok=False);assert not bad.exists()
    old=root/'original';run(a/'cao-workspace-build','--sdk-range',a,reg,ws,old)
    assert run(old/'app')==b'2\n'
    newp=mkpkg('provider-next-src','provider','1.1.0','草·草·？艹','CAO-DEPS\t2\neffect\tfragment\tpart\twrite\nrequire\tbase\t1.0.0\n')
    nextloc,nm,nd=verified_install(newp,'provider-next')
    (reg/'cao.registry').write_text(initial+'package\tprovider\t1.1.0\tprovider-next\n')
    new=root/'new';run(b/'cao-workspace-build','--sdk-range',b,reg,ws,new)
    assert run(new/'app')==b'3\n'
    old_again=root/'old replay';run(b/'cao-workspace-build','--sdk-locked',b,reg,ws,old/'cao.resolved',old_again)
    assert tree(old)==tree(old_again)
    new_again=root/'new replay';run(a/'cao-workspace-build','--sdk-locked',a,reg,ws,new/'cao.resolved',new_again)
    assert tree(new)==tree(new_again)
    # Dependencies/effect policy is not covered by CAO-PACKAGE 1; a distinct
    # reviewed digest is essential, and resolver's workspace lock also pins it.
    assert (nextloc/'cao.deps').read_bytes()==(newp/'cao.deps').read_bytes()
    (nextloc/'cao.deps').write_text('CAO-DEPS\t2\neffect\tfragment\tpart\tpure\n')
    run(b/'cao-workspace-build','--sdk-locked',b,reg,ws,new/'cao.resolved',bad,ok=False)
    assert not bad.exists()
    (nextloc/'cao.deps').write_bytes((newp/'cao.deps').read_bytes())
    print('Pinned native install with deps → registry/resolve → app 2→3; original authoring source changed independently; locked replay byte identical, stale source/deps refused.',flush=True)
    # Plain package, all three source kinds and no deps. Compare with
    # independent caolib install oracle for the no-deps case only.
    plain=source_root/'plain';(plain/'fragments').mkdir(parents=True)
    for kind in ('tools','examples'):(plain/kind).mkdir()
    (plain/'LICENSE').write_bytes(lic)
    (plain/'cao.index').write_text('CAO-INDEX\t1\npackage\tplain\t2.3.4-rc.1+build.007\nfile\tfragment\tpart\nfile\ttool\tpart\nfile\texample\tpart\n')
    (plain/'fragments/part.cao').write_text('草·\n')
    (plain/'tools/part.cao').write_text('？草 ？？ 曹操\n')
    (plain/'examples/part.cao').write_text('槽·\n')
    (plain/'unlisted').write_text('not installed')
    pack(b,plain);pm,pd=pins(b,plain);assert pd=='-'
    plain_dest=root/'plain installed'
    install(a,plain,plain_dest,pm,pd)
    oracle=root/'oracle installed';run(repo/'linux-x64/caolib','install',plain,oracle)
    assert tree(oracle)==tree(plain_dest)
    assert not (plain_dest/'unlisted').exists() and not (plain_dest/'cao.index').exists()
    manifest=(plain/'cao.package').read_bytes()
    fragment=(plain/'fragments/part.cao').read_bytes()
    refusals=0
    def reject(p=plain,ma=pm,de='-',dest=bad,s=a):
        global refusals
        install(s,p,dest,ma,de,ok=False)
        if dest==bad:assert not bad.exists() and not bad.is_symlink()
        refusals+=1
    reject(ma='0'*64);reject(ma=pm+'0');reject(de='0'*64)
    # Re-pin malformed manifest deliberately; data validation must still refuse.
    for invalid in (manifest[:-1],manifest.replace(b'CAO-PACKAGE',b'BAD-PACKAGE'),
                    manifest.replace(b'2.3.4-rc.1+build.007',b'2.03.4'),
                    manifest.replace(b'fragment\tpart',b'fragment\t../part'),
                    manifest+manifest.splitlines(keepends=True)[3],
                    manifest.replace(b'fragment\tpart',b'other\tpart'),
                    manifest.replace(digest(fragment).encode(),b'0'*64),
                    manifest.split(b'file\t')[0],manifest+b'\x00\n',
                    manifest+b' '*65536):
        (plain/'cao.package').write_bytes(invalid);reject(ma=digest(invalid))
    (plain/'cao.package').write_bytes(manifest)
    (plain/'LICENSE').write_bytes(b'tampered');reject()
    (plain/'LICENSE').write_bytes(lic)
    for invalid in (b'wrong', '草 ·'.encode(),'？草'.encode(),b'\xef\xbb\xbf'+fragment,b' '*262145):
        (plain/'fragments/part.cao').write_bytes(invalid)
        changed=manifest.replace(digest(fragment).encode(),digest(invalid).encode())
        (plain/'cao.package').write_bytes(changed)
        reject(ma=digest(changed))
    (plain/'fragments/part.cao').write_bytes(fragment);(plain/'cao.package').write_bytes(manifest)
    f=plain/'fragments/part.cao';f.unlink();reject()
    f.symlink_to(base/'fragments/part.cao');reject()
    f.unlink();f.write_bytes(fragment)
    tools=plain/'tools';oldtools=plain/'actual-tools';tools.rename(oldtools);tools.symlink_to(oldtools,target_is_directory=True);reject()
    tools.unlink();oldtools.rename(tools)
    # Exact deps pin and syntax checks, including unknown and duplicate effect
    # entries, forbidden labels on a range, and symlink despite absent pin.
    deps=plain/'cao.deps'
    valid=b'CAO-DEPS\t2\neffect\tfragment\tpart\tpure\nrequire\tbase\t^1.0.0\n'
    deps.write_bytes(valid);reject()
    reject(de='0'*64)
    for invalid in (b'INVALID\n',b'CAO-DEPS\t1\neffect\tfragment\tpart\tpure\n',
                    b'CAO-DEPS\t2\neffect\tfragment\tnope\tpure\n',
                    b'CAO-DEPS\t2\neffect\tfragment\tpart\twrite,write\n',
                    b'CAO-DEPS\t2\neffect\tfragment\tpart\tpure\neffect\tfragment\tpart\twrite\n',
                    b'CAO-DEPS\t1\nrequire\tbase\t^1.0.0-rc.1\n',
                    b'CAO-DEPS\t1\nrequire\t../base\t1.0.0\n',valid[:-1]):
        deps.write_bytes(invalid);reject(de=digest(invalid))
    deps.unlink();deps.symlink_to(base/'cao.deps');reject();reject(de=digest((base/'cao.deps').read_bytes()));deps.unlink()
    occupied=root/'occupied';occupied.mkdir();(occupied/'sentinel').write_text('keep')
    reject(dest=occupied);assert tree(occupied)=={'sentinel':b'keep'}
    link=root/'dangling';link.symlink_to(root/'target absent');reject(dest=link);assert link.is_symlink() and not link.exists()
    wrong=root/'wrong SDK';shutil.copytree(a,wrong);(wrong/'cao-package-pack').unlink();reject(s=wrong)
    (wrong/'cao-package-pack').symlink_to(a/'cao-package-pack');reject(s=wrong)
    (wrong/'cao-package-pack').unlink();shutil.copy2(a/'cao-package-pack',wrong/'cao-package-pack')
    (wrong/'cao-integrity').unlink();shutil.copy2(repo/'bootstrap/linux-arm64/cao',wrong/'cao-integrity');reject(s=wrong)
    dest=root/'racing install'
    def race(s):
        r=subprocess.run([s/'cao-workspace-build','--sdk-install',s,plain,dest,pm,'-'],env={'PATH':'/nonexistent'},capture_output=True,timeout=120)
        return r.returncode
    with ThreadPoolExecutor(2) as pool:codes=list(pool.map(race,sdk))
    assert sorted(codes)==[0,1] and tree(dest)==tree(plain_dest)
    assert not list(root.rglob('*.cao-replay.*'))
    print(f'Plain three-kind install byte-identical to caolib oracle; {refusals} explicit refusals and atomic concurrent placement.',flush=True)
