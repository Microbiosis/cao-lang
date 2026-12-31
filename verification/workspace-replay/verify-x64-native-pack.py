#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native authoring -> resolve -> fresh build/replay, with no caolib in either SDK."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

repo=Path(__file__).resolve().parents[2]
g1,g2=map(lambda s:Path(s).resolve(),sys.argv[1:])
names=('cao','cao-workspace-range','cao-workspace-replay','cao-workspace-build','cao-integrity','cao-package-pack')
def run(*args,ok=True):
    r=subprocess.run(args,env={'PATH':'/nonexistent'},capture_output=True,timeout=120)
    assert (r.returncode==0)==ok,(args,r.returncode,r.stderr)
    return r.stdout
def digest(s):return sha256(s).hexdigest()
def tree(path):return {p.relative_to(path):p.read_bytes() for p in path.rglob('*') if p.is_file()}
with tempfile.TemporaryDirectory(prefix='cao native pack ') as ts:
    root=Path(ts); sdks=[]
    for src,name in [(g1,'generation 1'),(g2,'generation 2')]:
        sdk=root/name;sdk.mkdir();sdks.append(sdk)
        for n in names:shutil.copy2(src/n,sdk/n)
    a,b=sdks
    assert tree(a)==tree(b)
    def pack(sdk,pkg,index,dest,ok=True):
        return run(sdk/'cao-workspace-build','--sdk-pack',sdk,pkg,index,dest,ok=ok)
    reg=root/'registry';reg.mkdir()
    license=(repo/'LICENSE').read_bytes()
    oracle=root/'oracle.package'
    def newpkg(dirname,name,version,code,dep='',effects='pure'):
        loc=reg/dirname;(loc/'fragments').mkdir(parents=True)
        (loc/'LICENSE').write_bytes(license)
        (loc/'fragments/part.cao').write_text(code+'\n')
        (loc/'cao.index').write_text(f'CAO-INDEX\t1\npackage\t{name}\t{version}\nfile\tfragment\tpart\n')
        (loc/'cao.deps').write_text(f'CAO-DEPS\t2\neffect\tfragment\tpart\t{effects}\n'+dep)
        return loc
    def verify_manifest(loc):
        dest=loc/'cao.package';idx=loc/'cao.index'
        pack(a,loc,idx,dest)
        other=loc/'generation2.package'
        pack(b,loc,idx,other)
        assert dest.read_bytes()==other.read_bytes()
        # caolib is an independent development oracle only, not copied into either SDK.
        if oracle.exists():oracle.unlink()
        run(repo/'linux-x64/caolib','pack',loc,idx,oracle)
        assert dest.read_bytes()==oracle.read_bytes()
        return dest.read_bytes()
    base=newpkg('base','base','1.0.0','草·')
    provider=newpkg('provider','provider','1.0.0','草·？艹','require\tbase\t1.0.0\n','write')
    base_manifest=verify_manifest(base);old_provider=verify_manifest(provider)
    index=reg/'cao.registry'
    initial='CAO-REGISTRY\t1\npackage\tbase\t1.0.0\tbase\npackage\tprovider\t1.0.0\tprovider\n'
    index.write_text(initial)
    ws=root/'app.workspace'
    body='CAO-WORKSPACE\t2\nallow\twrite\nrequire\tprovider\t^1.0.0\nuse\tbase\tfragment\tpart\nuse\tprovider\tfragment\tpart\n'
    ws.write_text(body)
    first=root/'initial';run(a/'cao-workspace-build','--sdk-range',a,reg,ws,first)
    assert run(first/'app')==b'2\n'
    replay=root/'initial replay';run(b/'cao-workspace-build','--sdk-locked',b,reg,ws,first/'cao.resolved',replay)
    assert tree(replay)==tree(first)
    upgraded=newpkg('provider-next','provider','1.1.0','草·草·？艹','require\tbase\t1.0.0\n','write')
    verify_manifest(upgraded)
    index.write_text(initial+'package\tprovider\t1.1.0\tprovider-next\n')
    nextout=root/'new';run(b/'cao-workspace-build','--sdk-range',b,reg,ws,nextout)
    assert run(nextout/'app')==b'3\n'
    again=root/'new replay';run(a/'cao-workspace-build','--sdk-locked',a,reg,ws,nextout/'cao.resolved',again)
    assert tree(again)==tree(nextout)
    assert b'package\tprovider\t1.1.0\t' in (nextout/'cao.resolved').read_bytes()
    lock_oracle=root/'oracle.lock';run(repo/'linux-x64/caolib','deps-lock',reg,ws,lock_oracle)
    assert lock_oracle.read_bytes()==(nextout/'cao.resolved').read_bytes()
    # Old reviewed version still builds; a live changed fragment cannot be
    # accepted using either its old manifest or an old workspace lock.
    oldreplay=root/'old replay';run(b/'cao-workspace-build','--sdk-locked',b,reg,ws,first/'cao.resolved',oldreplay)
    assert tree(oldreplay)==tree(first)
    (provider/'fragments/part.cao').write_text('草·草·草·？艹\n')
    bad=root/'absent'
    run(b/'cao-workspace-build','--sdk-locked',b,reg,ws,first/'cao.resolved',bad,ok=False)
    assert not bad.exists() and (provider/'cao.package').read_bytes()==old_provider
    print('Native pack → range/resolve → app 2 → 3; old approved version pinned, stale fragment rejected, byte-identical replay.',flush=True)
    # Positive source grammar, entry order and SemVer labels. Source is
    # explicitly valid at every token boundary; the oracle checks byte parity.
    mixed=newpkg('mixed','mixed','2.3.4-rc.1+build.007','草·')
    (mixed/'tools').mkdir();(mixed/'examples').mkdir()
    ops='草· 草艹 艹草 艹艹 ？草 ？？ ·草 ·艹 ？艹 ·· 曹操 曹· 操· 曹草 操草 曹？ 操？ 曹曹 操操 草曹 草操 艹曹 艹操 ·曹 ·操 ？曹 ？操 屮· 槽· 䒑· 糙· 嘈· 襙· 曺· 漕· 艚· 螬·'
    (mixed/'tools/part.cao').write_bytes((ops+'\r\n').encode())
    # Source exactly 256 KiB, including permitted layout.
    initial_code='草·'.encode()
    (mixed/'examples/part.cao').write_bytes(initial_code+b' '*(262144-len(initial_code)))
    good_index=b'CAO-INDEX\t1\npackage\tmixed\t2.3.4-rc.1+build.007\nfile\texample\tpart\nfile\tfragment\tpart\nfile\ttool\tpart\n'
    (mixed/'cao.index').write_bytes(good_index)
    canonical=verify_manifest(mixed)
    assert canonical.splitlines()[3].startswith(b'file\texample\tpart\t') and canonical.splitlines()[5].startswith(b'file\ttool\tpart\t')
    good_source=(mixed/'fragments/part.cao').read_bytes()
    good_license=(mixed/'LICENSE').read_bytes()
    refusals=0
    def refuse(pkg=mixed,idx=None,dest=bad,sdk=b):
        global refusals
        pack(sdk,pkg,idx or pkg/'cao.index',dest,ok=False)
        if dest==bad:assert not dest.exists() and not dest.is_symlink()
        refusals+=1
    for data in (
        good_index[:-1],good_index.replace(b'CAO-INDEX',b'BAD-INDEX'),good_index.replace(b'\n',b'\r\n'),
        good_index.replace(b'mixed',b'Mixed'),good_index.replace(b'mixed',b'../escape'),
        good_index.replace(b'mixed',b'a'*65),
        good_index.replace(b'2.3.4-rc.1+build.007',b'2.3'),
        good_index.replace(b'2.3.4-rc.1+build.007',b'2.03.4'),
        good_index.replace(b'2.3.4-rc.1+build.007',b'2.3.4-01'),
        good_index.replace(b'2.3.4-rc.1+build.007',b'2.3.4+'),
        good_index.replace(b'2.3.4-rc.1+build.007',b'18446744073709551616.0.0'),
        good_index+b'file\ttool\tpart\n',good_index.replace(b'example',b'other'),
        good_index.replace(b'fragment\tpart',b'fragment\t../part'),
        good_index.replace(b'tool\tpart',b'tool\tmissing'),
        good_index.split(b'file\t')[0],good_index+b'\x00\n',good_index+b' '*65536,
    ):
        (mixed/'cao.index').write_bytes(data);refuse()
    (mixed/'cao.index').write_bytes(good_index)
    for code in (b'',b' \t\r\n','草 ·'.encode(),'？草'.encode(),'？？'.encode(),
                 b'\xef\xbb\xbf'+good_source,b'\x00'+good_source):
        (mixed/'fragments/part.cao').write_bytes(code);refuse()
    (mixed/'fragments/part.cao').write_bytes(good_source+b' '*(262145-len(good_source)))
    wide=root/'past-old-fragment.package';pack(b,mixed,mixed/'cao.index',wide)
    assert digest((mixed/'fragments/part.cao').read_bytes()).encode() in wide.read_bytes()
    (mixed/'fragments/part.cao').write_bytes(good_source)
    for lic in (b'',):
        (mixed/'LICENSE').write_bytes(lic);refuse()
    (mixed/'LICENSE').write_bytes(b'A'*65537)
    large_lic=root/'past-old-license.package';pack(b,mixed,mixed/'cao.index',large_lic)
    assert digest((mixed/'LICENSE').read_bytes()).encode() in large_lic.read_bytes()
    (mixed/'LICENSE').write_bytes(good_license)
    # regular file and directory checks; a path alias must not be followed.
    frag=mixed/'fragments/part.cao';frag.unlink();frag.symlink_to(base/'fragments/part.cao');refuse()
    frag.unlink();frag.write_bytes(good_source)
    d=mixed/'tools';old=mixed/'real-tools';d.rename(old);d.symlink_to(old,target_is_directory=True);refuse()
    d.unlink();old.rename(d)
    symlink=root/'index-link';symlink.symlink_to(mixed/'cao.index');refuse(idx=symlink)
    empty_dest=root/'dangling';empty_dest.symlink_to(root/'missing-target');refuse(dest=empty_dest)
    assert empty_dest.is_symlink() and not (root/'missing-target').exists()
    refuse(dest=mixed/'cao.package')
    assert (mixed/'cao.package').read_bytes()==canonical
    missing=root/'missing helper';shutil.copytree(b,missing)
    (missing/'cao-package-pack').unlink();refuse(sdk=missing)
    (missing/'cao-package-pack').symlink_to(b/'cao-package-pack');refuse(sdk=missing)
    (missing/'cao-package-pack').unlink();shutil.copy2(b/'cao-package-pack',missing/'cao-package-pack')
    (missing/'cao-integrity').unlink();refuse(sdk=missing)
    shutil.copy2(repo/'bootstrap/linux-arm64/cao',missing/'cao-integrity');refuse(sdk=missing)
    # Boundary: both 128 and 129 sources succeed; a late duplicate fails.
    maxpkg=newpkg('maxpkg','maxpkg','1.0.0','草·')
    head='CAO-INDEX\t1\npackage\tmaxpkg\t1.0.0\n'
    rows=[]
    for i in range(129):
        name=f'row-{i:03}'
        (maxpkg/'fragments'/f'{name}.cao').write_bytes(good_source)
        rows.append(f'file\tfragment\t{name}\n')
    (maxpkg/'cao.index').write_text(head+''.join(rows[:128]))
    verify_manifest(maxpkg)
    (maxpkg/'cao.index').write_text(head+''.join(rows))
    wide=root/'wide.package';pack(b,maxpkg,maxpkg/'cao.index',wide)
    assert wide.read_bytes().count(b'file\tfragment\t')==129
    (maxpkg/'cao.index').write_text(head+''.join(rows)+rows[-1]);refuse(pkg=maxpkg)
    # No-overwrite publication under a real race.
    dest=root/'race'
    def competing(sdk):
        r=subprocess.run([sdk/'cao-workspace-build','--sdk-pack',sdk,mixed,mixed/'cao.index',dest],
                         env={'PATH':'/nonexistent'},capture_output=True,timeout=120)
        return r.returncode
    with ThreadPoolExecutor(2) as pool:returns=list(pool.map(competing,sdks))
    assert sorted(returns)==[0,1] and dest.read_bytes()==canonical
    assert not list(root.rglob('*.cao-replay.*'))
    print(f'Manifest parity for 5 package authorings, complete token set/mixed kinds, SemVer, 128/129 entries, malformed metadata; {refusals} explicit refusals; concurrent publication only one winner.',flush=True)
