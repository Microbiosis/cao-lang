#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Win64 native registry resolution / approved lock / source composition,
then native COFF build. Win64 ABI fixture on Linux is not an OS test."""
import hashlib
import os
from pathlib import Path
import subprocess as sp
import tempfile

here=Path(__file__).resolve().parent
repo=here.parents[2]
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve()
dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt'
env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
sha=lambda b:hashlib.sha256(b).hexdigest()
small=(here/'stdlib-small.cao').read_bytes().replace(b'\r\n',b'\n')
carry=(here/'stdlib-carry.cao').read_bytes().replace(b'\r\n',b'\n')
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
provider=(here/'provider-multi-ro.obj').read_bytes()
with tempfile.TemporaryDirectory(prefix='Cao resolver ') as tmp:
    d=Path(tmp).resolve();reg=d/'registry';reg.mkdir();ws=d/'workspace'
    runner=[]
    if not native:
        h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
    resolver=dist/'cao-workspace-resolve.exe'
    builder=dist/'cao-coff-workspace.exe'
    unified=dist/'cao-workspace-build.exe'
    caolib=repo/('win64/caolib.exe' if native else 'linux-x64/caolib')
    def run(exe,*args,ok=True,code=None):
        r=sp.run([*runner,exe,*args],env=env,capture_output=True,timeout=60)
        assert (r.returncode==0)==ok if code is None else r.returncode==code,(exe,args,r.returncode,r.stderr)
        return r.stdout
    def oracle(path):
        p=sp.run([caolib,'deps-lock',reg,ws,path],env=env,capture_output=True,timeout=60)
        assert p.returncode==0,p.stderr
    lic=(repo/'LICENSE').read_bytes();rows=[]
    def package(path,name,v,src=small,requires=b'',v2=False):
        p=reg/path;(p/'fragments').mkdir(parents=True);(p/'LICENSE').write_bytes(lic)
        parts=src.splitlines(keepends=True)
        parts=(b''.join(parts[:-1]),parts[-1])
        manifest=f'CAO-PACKAGE\t1\npackage\t{name}\t{v}\nlicense\t{sha(lic)}\n'
        for nm,raw in zip(('setup','call'),parts):
            (p/'fragments'/f'{nm}.cao').write_bytes(raw)
            manifest+=f'file\tfragment\t{nm}\t{sha(raw)}\n'
        (p/'cao.package').write_text(manifest,encoding='utf-8',newline='\n')
        if requires or v2:
            (p/'cao.deps').write_bytes((b'CAO-DEPS\t2\n' if v2 else b'CAO-DEPS\t1\n')+requires+(b'effect\tfragment\tsetup\tpure\neffect\tfragment\tcall\twrite\n' if v2 else b''))
        rows.append(f'package\t{name}\t{v}\t{path}\n')
        registry()
        return p
    def registry(): (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(rows),encoding='utf-8',newline='\n')
    def contents(version='^1.0.0',format2=False):
        return f'CAO-WORKSPACE\t{2 if format2 else 1}\n'+('allow\twrite\n' if format2 else '')+f'require\tapplication\t{version}\nuse\tapplication\tfragment\tsetup\nuse\tapplication\tfragment\tcall\n'
    def case(label,v,want,source,fmt=False):
        ws.write_text(contents(v,fmt),encoding='utf-8',newline='\n')
        lock=d/(label+'.resolved');old=d/(label+' oracle')
        run(resolver,'--resolve',reg,ws,lock);oracle(old)
        assert lock.read_bytes()==old.read_bytes(),(label,lock.read_bytes(),old.read_bytes())
        assert f'package\tapplication\t{want}\t'.encode() in lock.read_bytes()
        run(resolver,'--check',reg,ws,lock)
        composed=d/(label+'.cao');run(resolver,'--compose',reg,ws,lock,composed)
        assert composed.read_bytes()==source
        print(label,want,sha(lock.read_bytes()),flush=True)
        return lock,composed
    pbase=package('base','base','1.0.0')
    p1=package('app-v1','application','1.0.0',requires=b'require\tbase\t1.0.0\n',v2=True)
    package('conflict','application','1.1.0',requires=b'require\tbase\t2.0.0\n',v2=True)
    lock1,src1=case('fallback','^1.0.0','1.0.0',small)
    abi_file=d/'abi';abi_file.write_bytes(abi);obj=d/'provider.obj';obj.write_bytes(provider)
    cwb1=d/'first.cwb3';app1=d/'first.exe'
    run(builder,'--fresh',src1,abi_file,obj,cwb1,app1);run(app1,code=32)
    def build_unified(label,expected_lock,expected_provider,expected_app,code,reviewed=False):
        dep=d/(label+'.deps');prov=d/(label+'.cwb3');app=d/(label+'.exe')
        if reviewed:run(unified,'--reviewed',reg,ws,abi_file,obj,expected_lock,expected_provider,app)
        else:
            run(unified,'--fresh',reg,ws,abi_file,obj,dep,prov,app)
            assert dep.read_bytes()==expected_lock.read_bytes()
            assert prov.read_bytes()==expected_provider.read_bytes()
        assert app.read_bytes()==expected_app.read_bytes();run(app,code=code)
        return app
    build_unified('unified-first',lock1,cwb1,app1,32)
    pnew=package('app-new','application','1.0.9',carry,b'require\tbase\t~1.0.0\n',v2=True)
    lock2,src2=case('upgrade','^1.0.0','1.0.9',carry)
    run(resolver,'--check',reg,ws,lock1)
    old_src=d/'approved.cao';run(resolver,'--compose',reg,ws,lock1,old_src);assert old_src.read_bytes()==small
    cwb2=d/'next.cwb3';app2=d/'next.exe'
    run(builder,'--fresh',src2,abi_file,obj,cwb2,app2);run(app2,code=19)
    build_unified('unified-next',lock2,cwb2,app2,19)
    build_unified('unified-approved-old',lock1,cwb1,app1,32,True)
    build_unified('unified-approved-new',lock2,cwb2,app2,19,True)
    run(unified,'--replay',cwb1,d/'unified-replay.exe');run(d/'unified-replay.exe',code=32)
    assert (d/'unified-replay.exe').read_bytes()==app1.read_bytes()
    run(builder,'--replay',cwb1,d/'old.exe');run(d/'old.exe',code=32)
    case('tilde','~1.0.0','1.0.9',carry)
    package('pre','application','1.2.0-rc.1',small,b'require\tbase\t1.0.0\n',v2=True)
    package('build-z','application','1.0.9+z',small,b'require\tbase\t1.0.0\n',v2=True)
    case('prerelease-exact','1.2.0-rc.1','1.2.0-rc.1',small)
    case('build-exact','1.0.9+z','1.0.9+z',small)
    case('stable-tie','^1.0.0','1.0.9',carry)
    c2,_=case('format2','^1.0.0','1.0.9',carry,True)
    ws.write_text(contents('^1.0.0'),encoding='utf-8',newline='\n')
    absent=d/'refuse';badsrc=d/'bad-source'
    def refuse(*args):
        run(resolver,*args,ok=False);assert not absent.exists() and not badsrc.exists()
    for bad in ('^2.0.0','^01.0.0','^1.0.0-rc','1.2.0+','18446744073709551616.0.0'):
        ws.write_text(contents(bad),encoding='utf-8',newline='\n');refuse('--resolve',reg,ws,absent)
    ws.write_text(contents('^1.0.0').replace('use\tapplication','require\tapplication\t1.0.0\nuse\tapplication',1),encoding='utf-8',newline='\n')
    inter=d/'intersection';run(resolver,'--resolve',reg,ws,inter);assert b'package\tapplication\t1.0.0\t' in inter.read_bytes()
    ws.write_text(contents('^1.0.0',True).replace('allow\twrite','allow\tread'),encoding='utf-8',newline='\n')
    refuse('--resolve',reg,ws,absent)
    ws.write_text(contents('^1.0.0'),encoding='utf-8',newline='\n')
    for target in (pnew/'fragments/setup.cao',pnew/'LICENSE',pnew/'cao.deps',pnew/'cao.package'):
        original=target.read_bytes();target.write_bytes(original+b'\n')
        refuse('--check',reg,ws,lock2);refuse('--compose',reg,ws,lock2,badsrc)
        target.write_bytes(original)
    badlock=d/'bad.resolved';badlock.write_bytes(lock2.read_bytes()[:-1]+b'X')
    refuse('--check',reg,ws,badlock)
    refuse('--compose',reg,ws,badlock,badsrc)
    prior=(reg/'cao.registry').read_bytes()
    for extra in (b'package\tapplication\t3.0.0\t../bad\n',b'package\tapplication\t1.0.9\tother\n',b'package\tother\t1.0.0\tapp-new\n'):
        (reg/'cao.registry').write_bytes(prior+extra);refuse('--resolve',reg,ws,absent)
    (reg/'cao.registry').write_bytes(prior)
    package('cycle','application','1.0.99',small,b'require\tapplication\t1.0.99\n')
    ws.write_text(contents('1.0.99'),encoding='utf-8',newline='\n');refuse('--resolve',reg,ws,absent)
    ws.write_text(contents('^1.0.0'),encoding='utf-8',newline='\n')
    refuse('--resolve',reg,ws,lock2);refuse('--compose',reg,ws,lock2,src2)
    if not native:
        alias=reg/'link';alias.symlink_to(pnew,target_is_directory=True)
        (reg/'cao.registry').write_bytes(prior.replace(b'\tapp-new\n',b'\tlink\n'))
        refuse('--check',reg,ws,lock2);(reg/'cao.registry').write_bytes(prior)
    # Failure must publish no subset, and preserve previously existing files.
    ud=d/'refused-deps';up=d/'refused-provider';ua=d/'refused-app.exe'
    def unified_refuse(*args):
        run(unified,*args,ok=False)
    for occupied in (ud,up,ua):
        occupied.write_bytes(b'keep')
        unified_refuse('--fresh',reg,ws,abi_file,obj,ud,up,ua)
        assert occupied.read_bytes()==b'keep'
        assert all(not p.exists() for p in (ud,up,ua) if p!=occupied)
        occupied.unlink()
    unified_refuse('--reviewed',reg,ws,abi_file,obj,lock2,cwb1,ua)
    assert not ua.exists()
    unified_refuse('--reviewed',reg,ws,abi_file,obj,badlock,cwb2,ua)
    assert not ua.exists()
    for target in (pnew/'fragments/setup.cao',abi_file,obj):
        original=target.read_bytes();target.write_bytes(original[:-1]+b'X')
        unified_refuse('--reviewed',reg,ws,abi_file,obj,lock2,cwb2,ua)
        assert not ua.exists()
        target.write_bytes(original)
    print('unified native fresh / reviewed / replay: 5 matching apps, 8 rollback-and-refusal cases',flush=True)
    assert run(d/'old.exe',code=32)==b''
    print('native resolve/check/compose: lock parity, pinned older version after update, real COFF applications 32 -> 19, 22 refusals (+ symlink on Linux)',flush=True)
    # A single fragment larger than 4 MiB and the old native 1 MiB read
    # buffer: resolver check and standalone compose do not inherit CWB3's
    # former bound-application aggregate frame limit.
    wide=b' '*(5*1024*1024)+b'\n'+small
    large_pkg=package('large','application','4.0.0',wide)
    big_license=b'MIT\n'+b' '*(1100000-4)
    (large_pkg/'LICENSE').write_bytes(big_license)
    m=large_pkg/'cao.package';m.write_text(m.read_text().replace(sha(lic),sha(big_license)),encoding='utf-8',newline='\n')
    wide_lock,wide_src=case('wide-payload','4.0.0','4.0.0',wide)
    force=d/'wide.exe';deps=d/'wide.deps';cwb=d/'wide.cwb'
    run(unified,'--fresh',reg,ws,abi_file,obj,deps,cwb,force)
    assert deps.read_bytes()==wide_lock.read_bytes() and len(cwb.read_bytes())>len(wide) and force.read_bytes()==app1.read_bytes();run(force,code=32)
    entry=large_pkg/'fragments/setup.cao';old=entry.read_bytes()
    entry.write_bytes(b'\n'+old[1:])
    run(resolver,'--check',reg,ws,wide_lock,ok=False)
    run(resolver,'--compose',reg,ws,wide_lock,d/'bad-wide.cao',ok=False)
    assert not (d/'bad-wide.cao').exists() and wide_src.read_bytes()==wide
    entry.write_bytes(old)
    run(resolver,'--compose',reg,ws,wide_lock,wide_src,ok=False)
    assert wide_src.read_bytes()==wide
    print(f'wide native resolver {len(wide)} bytes, license {len(big_license)} bytes, exact lock/compose, stale/overwrite and wide CWB3 application executes',flush=True)
    print('Windows OS' if native else 'Linux Win64 ABI fixture, not Windows OS',flush=True)
