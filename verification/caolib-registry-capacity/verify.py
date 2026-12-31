#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual installed source packages, manager lock/build/exe and audit."""
import argparse, hashlib, json, os, shutil, subprocess, tempfile, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[2]
p = argparse.ArgumentParser()
p.add_argument('managers', type=Path)
p.add_argument('qemu', type=Path)
p.add_argument('receipt', type=Path)
p.add_argument('--baseline-managers',type=Path,required=True)
p.add_argument('--native-profile',type=Path)
p.add_argument('--scanners',type=Path)
p.add_argument('--baseline-scanners',type=Path)
a = p.parse_args()
assert __debug__
env = {'PATH': '/nonexistent'}
sha = lambda data: hashlib.sha256(data).hexdigest()
def run(*cmd, fail=False):
    start = time.monotonic()
    r = subprocess.run([str(x) for x in cmd], env=env, capture_output=True, timeout=300)
    assert (r.returncode != 0) == fail, (cmd, r.returncode, r.stderr[:500])
    return r.stdout, r.stderr, round((time.monotonic()-start)*1000, 3)
def task(spec):
    name, isa = spec
    q = [a.qemu.resolve()/('qemu-'+isa)] if isa else []
    new = [*q, a.managers.resolve()/('caolib-'+name)]
    old = [*q, a.baseline_managers.resolve()/('caolib-'+name)]
    with tempfile.TemporaryDirectory(prefix='caolib-actual-registry-') as tmp:
        d=Path(tmp); reg=d/'registry'; reg.mkdir(); idx=reg/'cao.registry'
        license=(ROOT/'LICENSE').read_bytes()
        def make(name, ver, path, code):
            pkg=reg/path; (pkg/'fragments').mkdir(parents=True)
            (pkg/'LICENSE').write_bytes(license)
            (pkg/'fragments/emit.cao').write_bytes(code)
            (pkg/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{ver}\nlicense\t{sha(license)}\nfile\tfragment\temit\t{sha(code)}\n')
            return f'package\t{name}\t{ver}\t{path}\n'
        base=make('app','1.0.0','app','？艹\n'.encode())
        rows=[make('provider',f'1.0.{i}',f'version-{i:04d}-'+'x'*45,
                   ('草·'*((i%255)+1)+'\n').encode()) for i in range(1,1024)]
        ws=d/'app.workspace'; ws.write_text('CAO-WORKSPACE\t1\nrequire\tprovider\t^1.0.0\nrequire\tapp\t1.0.0\nuse\tprovider\tfragment\temit\nuse\tapp\tfragment\temit\n')
        profiles=[]
        for count in (128,129,1024):
            body=('CAO-REGISTRY\t1\n'+base+''.join(rows[:count-1])).encode()
            idx.write_bytes(body)
            lock=d/f'new-{count}.lock'; oldlock=d/f'old-{count}.lock'
            _,_,ms=run(*new,'deps-lock',reg,ws,lock)
            out=lock.read_bytes(); assert f'package\tprovider\t1.0.{count-1}\t'.encode() in out
            _,_,old_ms=run(*old,'deps-lock',reg,ws,oldlock,fail=count>128)
            if count==128: assert oldlock.read_bytes()==out
            else: assert not oldlock.exists()
            run(*new,'deps-check',reg,ws,lock)
            src=d/f'app-{count}.cao'; run(*new,'deps-build',reg,ws,lock,src)
            expected=('草·'*(((count-1)%255)+1)+'\n？艹\n').encode()
            assert src.read_bytes()==expected
            # The manager invokes its host-matching Cao compiler in the real SDK.
            exe=d/f'app-{count}'; run(*new,'deps-exe',reg,ws,lock,ROOT,exe,*(['--runner',q[0]] if q else []))
            val,_,_=run(*q,exe); assert val==f'{((count-1)%255)+1}\n'.encode()
            profiles.append({'rows':count,'bytes':len(body),'provider':f'1.0.{count-1}','prior_refused':count>128,'output':val.decode().strip(),'lock_sha256':sha(out),'image_sha256':sha(exe.read_bytes()),'elapsed_ms':ms,'prior_elapsed_ms':old_ms})
        assert len(body)>65536
        bad=d/'bad.lock'
        for tag,data in [
            ('duplicate-identity',body+rows[0].encode().replace(b'version-0001-',b'other-0001-')),
            ('duplicate-path',body+rows[0].encode().replace(b'1.0.1\t',b'2.0.1\t')),
            ('truncated',body[:-1]),
            ('nul',body+b'\0\n'),
            ('bad-version',body+rows[0].encode().replace(b'1.0.1\t',b'1.00.1\t').replace(b'version-0001-',b'other-0001-')),
            ('unsafe-path',body+b'package\tother\t1.0.0\t../outside\n')]:
            idx.write_bytes(data); run(*new,'deps-lock',reg,ws,bad,fail=True); assert not bad.exists(),tag
        idx.unlink(); dest=d/'registry-copy'; dest.write_bytes(body); idx.symlink_to(dest)
        run(*new,'deps-lock',reg,ws,bad,fail=True); assert not bad.exists()
        idx.unlink(); idx.write_bytes(body)
        run(*new,'deps-exe',reg,ws,lock,ROOT,exe,*(['--runner',q[0]] if q else []),fail=True)
        assert sha(exe.read_bytes())==profiles[-1]['image_sha256']
        # Audit accepts identical identities and preserves conflict distinctions.
        idx.write_bytes(body+rows[0].encode())
        out,_,_=run(*new,'registry-audit',reg)
        assert b'registrations=1025\tunique=1024\tduplicates=1\tconflicts=0' in out
        idx.write_bytes(body+rows[0].encode().replace(b'1.0.1\t',b'2.0.1\t'))
        _,err,_=run(*new,'registry-audit',reg,fail=True); assert b'RegistryPathConflict' in err
        # Distinguish matching identity/different payload from identical rows.
        conflict=make('provider','1.0.1','conflicting-copy','操？\n'.encode())
        idx.write_bytes(body+conflict.encode())
        report,err,_=run(*new,'registry-audit',reg,fail=True)
        assert b'conflict\tprovider\t1.0.1\t' in report and b'ConflictingPackageCopies' in err
        if not q:
            idx.write_bytes(body+rows[0].encode()); clean=d/'clean'
            run(*new,'registry-dedup',reg,clean)
            assert len((clean/'cao.registry').read_bytes().splitlines())==1025
            run(*new,'deps-check',clean,ws,lock)
            run(*new,'registry-dedup',reg,clean,fail=True)
        gate_tests = None
        if a.native_profile:
            profile=a.native_profile.resolve()
            assert a.scanners and a.baseline_scanners
            scanner=a.scanners.resolve()/name
            baseflags=['--native-workspace',profile,*(['--native-lock-runner',q[0]] if q else [])]
            flags=[*baseflags,'--native-registry',scanner]
            oldflags=[*baseflags,'--native-registry',a.baseline_scanners.resolve()/name]
            gate_profiles=[]
            for count in (128,129,1024):
                current=('CAO-REGISTRY\t1\n'+base+''.join(rows[:count-1])).encode()
                idx.write_bytes(current)
                gate_lock=d/f'gate-{count}.lock'; prior_lock=d/f'prior-gate-{count}.lock'
                run(*new,'deps-lock',reg,ws,gate_lock,*flags)
                assert gate_lock.read_bytes()==(d/f'new-{count}.lock').read_bytes()
                run(*new,'deps-lock',reg,ws,prior_lock,*oldflags,fail=count>128)
                if count==128: assert prior_lock.read_bytes()==gate_lock.read_bytes()
                else: assert not prior_lock.exists()
                run(*new,'deps-check',reg,ws,gate_lock,*flags)
                gate_src=d/f'gate-{count}.cao'; run(*new,'deps-build',reg,ws,gate_lock,gate_src,*flags)
                assert gate_src.read_bytes()==(d/f'app-{count}.cao').read_bytes()
                gate_exe=d/f'gate-app-{count}'; run(*new,'deps-exe',reg,ws,gate_lock,ROOT,gate_exe,*flags)
                assert run(*q,gate_exe)[0]==f'{((count-1)%255)+1}\n'.encode()
                gate_profiles.append({'rows':count,'old_gate_refused':count>128,'lock_source_executable':True})
            idx.write_bytes(body+rows[0].encode())
            run(*new,'deps-lock',reg,ws,bad,*flags,fail=True); assert not bad.exists()
            gate_tests={'profiles':gate_profiles,'duplicate_refused':True,'scanner_sha256':sha(scanner.read_bytes()),'previous_scanner_sha256':sha((a.baseline_scanners.resolve()/name).read_bytes())}
        print(name,profiles,flush=True)
        return {'target':name,'profiles':profiles,'strict_negative':8,'audit_duplicate':True,'audit_path_conflict':True,'audit_payload_conflict':True,'dedup':not q,'native_gate':gate_tests,'runtime':'QEMU-user' if q else 'native Linux x64'}
with ThreadPoolExecutor(max_workers=3) as pool:
    results=list(pool.map(task,[('x64',None),('arm64','aarch64'),('riscv64','riscv64')]))
a.receipt.write_text(json.dumps({'schema':'cao-caolib-registry-capacity-v1','targets':results},indent=2)+'\n')
