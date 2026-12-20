#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
bundle,solver,replay,cao=(Path(p).resolve() for p in sys.argv[1:5])
driver=Path(sys.argv[5]).resolve() if len(sys.argv)>5 else None
bins=bundle/'bin'; sdk=bundle/'workspace-sdk'
manager=bins/'caolib-x64'; integrity=bins/'cao-integrity'
flags=('--native-workspace',sdk,'--native-solver',bins/'cao-workspace-solve','--native-registry',bins/'cao-workspace-registry')
def run(*args,ok=True):
    p=subprocess.run(args,env={'PATH':'/nonexistent'},capture_output=True,timeout=45)
    assert (p.returncode==0)==ok,(args,p.returncode,p.stderr)
    return p.stdout
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp); reg=root/'registry'
    shutil.copytree(sdk/'examples/locked-lib',reg)
    ws=reg/'demo.workspace'
    (reg/'demo.resolved').unlink()
    original=reg/'example-value'
    def version(name,ver,requires):
        provider=reg/name;shutil.copytree(original,provider)
        p=provider/'cao.package'
        p.write_bytes(p.read_bytes().replace(b'1.0.0',ver.encode(),1))
        (provider/'cao.deps').write_bytes(b'CAO-DEPS\t1\n'+requires)
        with (reg/'cao.registry').open('ab') as f:
            f.write(f'package\texample-value\t{ver}\t{name}\n'.encode())
    version('value-new','1.1.0',b'require\tcao-source\t2.0.0\n')
    version('value-patch','1.0.9',b'require\tcao-source\t~1.0.0\n')
    base=ws.read_bytes()
    def checked(key,contents,ver):
        ws.write_bytes(contents)
        out,oracle,app=(root/(key+x) for x in ('','-oracle','-app'))
        run(solver,replay,integrity,reg,ws,out)
        run(manager,'deps-lock',reg,ws,oracle,*flags)
        lock=out/'cao.resolved'
        assert lock.read_bytes()==oracle.read_bytes()
        assert b'package\texample-value\t'+ver+b'\t' in lock.read_bytes()
        plan=out/'plan';run(replay,cao,integrity,plan/'build.csp',plan,app)
        assert run(app)==b'*'
        if driver:
            built=root/(key+'-single')
            run(driver,'--range',replay,cao,integrity,reg,ws,solver,built)
            assert sorted(p.name for p in built.iterdir())==['app','cao.resolved','plan']
            assert (built/'cao.resolved').read_bytes()==lock.read_bytes()
            normal=root/(key+'-oracle-app')
            run(manager,'deps-exe',reg,ws,oracle,sdk,normal,*flags)
            assert (built/'app').read_bytes()==app.read_bytes()==normal.read_bytes() and run(built/'app')==b'*'
            assert {p.name:p.read_bytes() for p in (built/'plan').iterdir()}=={p.name:p.read_bytes() for p in plan.iterdir()}
        return out
    cr=base.replace(b'example-value\t1.0.0',b'example-value\t^1.0.0')
    done=checked('caret',cr,b'1.0.9')
    tilde=base.replace(b'example-value\t1.0.0',b'example-value\t~1.0.0')
    checked('tilde',tilde,b'1.0.9')
    both=cr.replace(b'use\texample-value',b'require\texample-value\t1.0.0\nuse\texample-value')
    checked('both',both,b'1.0.0')
    for content in (cr.replace(b'^1.0.0',b'^2.0.0'),cr.replace(b'^1.0.0',b'^1.0.0-rc'),cr.replace(b'^1.0.0',b'^01.0.0')):
        ws.write_bytes(content);run(solver,replay,integrity,reg,ws,root/'bad',ok=False)
    ws.write_bytes(cr)
    run(solver,replay,integrity,reg,ws,done,ok=False)
    if driver:
        built=root/'caret-single'
        before={p.relative_to(built):p.read_bytes() for p in built.rglob('*') if p.is_file()}
        def invoke(out,s=solver,c=cao):
            run(driver,'--range',replay,c,integrity,reg,ws,s,out,ok=False)
        invoke(built)
        assert before=={p.relative_to(built):p.read_bytes() for p in built.rglob('*') if p.is_file()}
        invoke(root/'bad',s='/bin/true')
        invoke(root/'bad',s='relative')
        invoke(root/'bad',c='/bin/true')
        dangling=root/'dangling';dangling.symlink_to(root/'bad')
        invoke(dangling);assert dangling.is_symlink()
        ws.write_bytes(cr.replace(b'^1.0.0',b'^2.0.0'))
        invoke(root/'bad')
        ws.write_bytes(cr)
        standard=reg/'cao-source/cao.deps'
        manifests=[reg/k/'cao.deps' for k in ('example-value','value-new','value-patch')]
        saved=[p.read_bytes() for p in manifests]
        standard.write_bytes(b'CAO-DEPS\t2\neffect\tfragment\temit-cell\twrite\n')
        for path,data in zip(manifests,saved):
            path.write_bytes(data.replace(b'CAO-DEPS\t1',b'CAO-DEPS\t2')+b'effect\tfragment\tset\tpure\n')
        v2=cr.replace(b'CAO-WORKSPACE\t1',b'CAO-WORKSPACE\t2\nallow\twrite')
        checked('format2',v2,b'1.0.9')
        ws.write_bytes(v2.replace(b'allow\twrite',b'allow\tread'))
        invoke(root/'bad')
        standard.unlink()
        for path,data in zip(manifests,saved):
            path.write_bytes(data)
        ws.write_bytes(cr)
    version('value-prerc','1.2.0-rc.2',b'require\tcao-source\t1.0.0\n')
    version('value-prehigher','1.9.0-rc.10',b'require\tcao-source\t1.0.0\n')
    version('value-build-z','1.2.0+z',b'require\tcao-source\t1.0.0\n')
    version('value-build-a','1.2.0+a.01',b'require\tcao-source\t1.0.0\n')
    checked('exact-pre',base.replace(b'example-value\t1.0.0',b'example-value\t1.2.0-rc.2'),b'1.2.0-rc.2')
    checked('exact-build',base.replace(b'example-value\t1.0.0',b'example-value\t1.2.0+z'),b'1.2.0+z')
    checked('range-build-tie',cr,b'1.2.0+a.01')
    version('value-build-first-but-conflict','1.2.0+0',b'require\tcao-source\t2.0.0\n')
    checked('range-build-backtrack',cr,b'1.2.0+a.01')
    if driver:
        ws.write_bytes(base.replace(b'example-value\t1.0.0',b'example-value\t1.2.0'))
        invoke(root/'bad')
    version('value-stable','1.2.0',b'require\tcao-source\t1.0.0\n')
    checked('range-prefers-plain',cr,b'1.2.0')
    version('value-pre-and-build','1.3.0-alpha.0+ci.x',b'require\tcao-source\t1.0.0\n')
    checked('exact-pre-and-build',base.replace(b'example-value\t1.0.0',b'example-value\t1.3.0-alpha.0+ci.x'),b'1.3.0-alpha.0+ci.x')
    dep=reg/'source-tag'
    shutil.copytree(reg/'cao-source',dep)
    pkg=dep/'cao.package'
    pkg.write_bytes(pkg.read_bytes().replace(b'1.0.0',b'1.4.0-beta+ci',1))
    with (reg/'cao.registry').open('ab') as f:
        f.write(b'package\tcao-source\t1.4.0-beta+ci\tsource-tag\n')
    version('value-with-tagged-dep','1.0.4',b'require\tcao-source\t1.4.0-beta+ci\n')
    transitive=checked('transitive-exact-tag',base.replace(b'example-value\t1.0.0',b'example-value\t1.0.4'),b'1.0.4')
    assert b'package\tcao-source\t1.4.0-beta+ci\t' in (transitive/'cao.resolved').read_bytes()
    ws.write_bytes(cr)
    registry=reg/'cao.registry'
    prior=registry.read_bytes()
    for malformed in (b'1.2.0-01',b'1.2.0+',b'1.2.0-a..b',b'1.2.0-a+b+c',b'1.2.0+z_1',b'18446744073709551616.0.0'):
        registry.write_bytes(prior+b'package\texample-value\t'+malformed+b'\tbad\n')
        run(solver,replay,integrity,reg,ws,root/'bad',ok=False)
        if driver: invoke(root/'bad')
    registry.write_bytes(prior)
    # Ranges must not silently prefer a higher prerelease even when its core matches.
    checked('prerelease-filter',tilde,b'1.0.9')
    version('value-invalid','1.2.0-01',b'')
    run(solver,replay,integrity,reg,ws,root/'bad',ok=False)
    if driver:
        invoke(root/'bad')
        shutil.rmtree(reg)
        assert run((root/'caret-single')/'app')==b'*'
    assert not (root/'bad').exists() and not list(root.glob('*.cao-replay.*'))
print('Native stable SemVer ^ and ~ resolution, transitive range, fallback from conflicting higher version, intersected constraints, tagged exact pins, stable range filtering, build-metadata tie/backtracking, caolib lock identity, app output *.')

if driver: print('Native single invocation --range: twelve matching builds including format 2 and transitive tagged exact pin; 15 refusals incl. malformed tags, app runs without registry.')
