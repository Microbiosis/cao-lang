#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Full registry -> new lock -> native build with real fallback and stale refusal."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
for name in ('manager', 'solver', 'sdk'):
    parser.add_argument(name, type=lambda p: Path(p).resolve())
parser.add_argument('scanner', nargs='?', type=lambda p: Path(p).resolve())
parser.add_argument('--runner', type=lambda p: Path(p).resolve())
parser.add_argument('--wrong-solver', type=lambda p: Path(p).resolve())
cfg = parser.parse_args()
manager, solver, sdk, scanner = cfg.manager, cfg.solver, cfg.sdk, cfg.scanner
env = {'PATH': '/nonexistent'}
launcher = [cfg.runner] if cfg.runner else []
workspace_profile = ['--native-workspace', sdk]
if cfg.runner:
    workspace_profile += ['--native-lock-runner', cfg.runner]
def with_solver(path):
    return workspace_profile + ['--native-solver', path] + (['--native-registry', scanner] if scanner else [])
profile = with_solver(solver)
def call(*args, ok=True):
    p = subprocess.run([*launcher, manager, *args], capture_output=True, env=env, timeout=150)
    assert (p.returncode == 0) == ok, (args, p.returncode, p.stderr)
    return p
def run(exe):
    return subprocess.check_output([*launcher, exe], env=env, timeout=10)

with tempfile.TemporaryDirectory() as d:
    root = Path(d)
    registry = root/'registry'
    demo = sdk/'examples/locked-lib'
    if demo.is_dir():
        shutil.copytree(demo, registry)
    else:
        # Keep the test reproducible with a source-built profile only.
        repo = Path(__file__).resolve().parents[2]
        for name, item, source in (('cao-source', 'emit-cell', '·艹\n'),
                                   ('example-value', 'set', '草·'*42+'\n')):
            loc = registry/name
            (loc/'fragments').mkdir(parents=True)
            shutil.copyfile(repo/'LICENSE', loc/'LICENSE')
            (loc/'fragments'/f'{item}.cao').write_text(source)
            (loc/'cao.index').write_text(
                f'CAO-INDEX\t1\npackage\t{name}\t1.0.0\nfile\tfragment\t{item}\n')
            call('pack', loc, loc/'cao.index', loc/'cao.package')
        (registry/'example-value/cao.deps').write_text(
            'CAO-DEPS\t1\nrequire\tcao-source\t1.0.0\n')
        (registry/'cao.registry').write_text(
            'CAO-REGISTRY\t1\npackage\tcao-source\t1.0.0\tcao-source\n'
            'package\texample-value\t1.0.0\texample-value\n')
        (registry/'demo.workspace').write_text(
            'CAO-WORKSPACE\t1\nrequire\texample-value\t1.0.0\n'
            'use\texample-value\tfragment\tset\nuse\tcao-source\tfragment\temit-cell\n')
    names = registry/'cao.registry'
    workspace = registry/'demo.workspace'
    workspace.write_bytes(workspace.read_bytes().replace(
        b'require\texample-value\t1.0.0', b'require\texample-value\t^1.0.0'))
    low = registry/'example-value'
    high = registry/'higher'
    shutil.copytree(low, high)
    (high/'cao.package').unlink()
    index = high/'cao.index'
    index.write_bytes(index.read_bytes().replace(b'1.0.0', b'1.1.0'))
    # This is a genuine registry dependency conflict, not a forged lock.
    (high/'cao.deps').write_bytes(b'CAO-DEPS\t1\nrequire\tcao-source\t~2.0.0\n')
    call('pack', high, index, high/'cao.package')
    names.write_bytes(names.read_bytes() + b'package\texample-value\t1.1.0\thigher\n')
    a, b, app = (root/n for n in ('native.lock','ordinary.lock','app'))
    call('deps-lock', registry, workspace, a, *profile)
    call('deps-lock', registry, workspace, b)
    assert a.read_bytes() == b.read_bytes()
    assert b'package\texample-value\t1.0.0\t' in a.read_bytes()
    call('deps-exe', registry, workspace, a, sdk, app, *profile)
    assert run(app) == b'*'
    frag = low/'fragments/set.cao'
    frag.write_bytes(frag.read_bytes() + '草·\n'.encode())
    call('pack', low, low/'cao.index', low/'new.package')
    (low/'new.package').replace(low/'cao.package')
    stale = root/'stale'
    p = call('deps-exe', registry, workspace, a, sdk, stale, *profile, ok=False)
    assert b'LockedManifestMismatch' in p.stderr and not stale.exists(), p.stderr
    c, changed = root/'rel.lock', root/'changed'
    call('deps-lock', registry, workspace, c, *profile)
    call('deps-exe', registry, workspace, c, sdk, changed, *profile)
    assert run(changed) == b'+'
    missing = root/'missing.lock'
    call('deps-lock', registry, workspace, missing, *with_solver(root/'absent-solver'), ok=False)
    if cfg.wrong_solver:
        p = call('deps-lock', registry, workspace, missing, *with_solver(cfg.wrong_solver), ok=False)
        assert b'WrongNativeTarget' in p.stderr, p.stderr
    assert not missing.exists()
    unsat = root/'unsat.lock'
    workspace.write_bytes(workspace.read_bytes().replace(b'^1.0.0',b'1.1.0'))
    call('deps-lock', registry, workspace, unsat, *profile, ok=False)
    assert not unsat.exists()
    assert not list(root.glob('.caolib-solve-*'))
    (low/'cao.deps').write_bytes(b'CAO-DEPS\t2\nrequire\tcao-source\t1.0.0\neffect\tfragment\tset\tpure\n')
    (registry/'cao-source/cao.deps').write_bytes(b'CAO-DEPS\t2\neffect\tfragment\temit-cell\twrite\n')
    strict_body = workspace.read_bytes().split(b'\n', 1)[1].replace(b'1.1.0', b'^1.0.0')
    workspace.write_bytes(b'CAO-WORKSPACE\t2\nallow\tpure\n' + strict_body)
    denied, allowed, strict_app = root/'denied', root/'allowed', root/'strict-app'
    p = call('deps-lock', registry, workspace, denied, *profile, ok=False)
    assert b'requires write' in p.stderr, p.stderr
    assert not denied.exists()
    workspace.write_bytes(b'CAO-WORKSPACE\t2\nallow\twrite\n' + strict_body)
    call('deps-lock', registry, workspace, allowed, *profile)
    call('deps-exe', registry, workspace, allowed, sdk, strict_app, *profile)
    assert run(strict_app) == b'+'
    if scanner:
        start = names.read_bytes()
        bad = root/'bad-registry'
        call('deps-lock', registry, workspace, bad, *profile[:-1], root/'absent-scanner', ok=False)
        assert not bad.exists()
        for replacement, expected in (
            (start+b'package\textra\t1.0.0\tfifth\tcolumn\n', b'NativeBuildFailed'),
            (start+b'package\textra\tbad\tother\n', b'NativeBuildFailed'),
            (start+b'package\textra\t1.0.0\t../escape\n', b'NativeBuildFailed'),
            (start+start.splitlines(keepends=True)[-1], b'NativeBuildFailed'),
        ):
            names.write_bytes(replacement)
            p = call('deps-lock', registry, workspace, bad, *profile, ok=False)
            assert expected in p.stderr and not bad.exists(), p.stderr
        names.write_bytes(start)
        # Two distinct build labels of the same prerelease are exact identities.
        # Put debug first in file order; an exact prod pin must still choose prod.
        for tag in ('debug', 'prod'):
            path = registry/tag
            shutil.copytree(low, path)
            (path/'cao.package').unlink()
            version = f'1.2.3-rc.2+{tag}'
            index = path/'cao.index'
            index.write_bytes(index.read_bytes().replace(b'1.0.0', version.encode()))
            call('pack', path, index, path/'cao.package')
            names.write_bytes(names.read_bytes() +
                              f'package\texample-value\t{version}\t{tag}\n'.encode())
        raw = workspace.read_bytes()
        workspace.write_bytes(raw.replace(b'^1.0.0', b'1.2.3-rc.2+prod'))
        prod_native, prod_default, prod_app = (root/n for n in ('prod-native','prod-default','prod-app'))
        call('deps-lock', registry, workspace, prod_native, *profile)
        call('deps-lock', registry, workspace, prod_default)
        assert prod_native.read_bytes()==prod_default.read_bytes()
        assert b'package\texample-value\t1.2.3-rc.2+prod\t' in prod_native.read_bytes()
        call('deps-exe', registry, workspace, prod_native, sdk, prod_app, *profile)
        assert run(prod_app)==b'+'
        workspace.write_bytes(raw.replace(b'^1.0.0', b'^1.0.0-beta'))
        con_error = call('deps-lock', registry, workspace, bad, *profile, ok=False)
        assert b'NativeBuildFailed' in con_error.stderr and not bad.exists()
        workspace.write_bytes(raw)
        deps = low/'cao.deps'
        old_deps = deps.read_bytes()
        deps.write_bytes(old_deps.replace(b'1.0.0', b'~1.0.0+test'))
        con_error = call('deps-lock', registry, workspace, bad, *profile, ok=False)
        assert b'NativeBuildFailed' in con_error.stderr and not bad.exists()
        deps.write_bytes(old_deps)
        print('Native constraint parser rejects prerelease ranges in workspace and build metadata in transitive ranges.')
        print('Native parsed prerelease/build identity selects exact +prod over +debug and runs the application.')
        assert not list(root.glob('.caolib-registry-*'))
        print('Native registry route rejects absent scanner, malformed rows, invalid version/path and duplicates before lock publication.')
    print('Strict effects: native selection retains write denial and permits it only with the workspace allowance.')
print('Original registry under blank PATH: 1.1.0 rejected, 1.0.0 selected; byte-identical lock, app *,'
      ' stale lock refused, renewed output +; absent solver and unsatisfiable graph do not publish a lock.')
