#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the short x64 entry from a reconstructed workspace SDK."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

repo = Path(__file__).resolve().parents[2]
source = Path(sys.argv[1]).resolve()
def run(*args, ok=True):
    r = subprocess.run(args, env={'PATH':'/nonexistent'}, capture_output=True, timeout=90)
    assert (r.returncode == 0) == ok, (args, r.returncode, r.stderr)
    return r.stdout

def tree(path):
    return {p.relative_to(path):p.read_bytes() for p in path.rglob('*') if p.is_file()}

def digest(data):
    return sha256(data).hexdigest()

with tempfile.TemporaryDirectory(prefix='cao workspace sdk ') as tmp:
    root = Path(tmp)
    sdk = root/'isolated SDK'; sdk.mkdir()
    for name in ['cao', 'cao-workspace-range', 'cao-workspace-replay', 'cao-workspace-build', 'cao-integrity']:
        shutil.copy2(source/name, sdk/name)
    integrity=sdk/'cao-integrity'
    probe=root/'digest probe'
    for n in (0, 1, 55, 56, 63, 64, 65, 16383, 16384, 16385, 1_000_000):
        data=(bytes(range(256))*((n+255)//256))[:n]
        probe.write_bytes(data)
        assert run(integrity,'sha256',probe)==(digest(data)+'\n').encode()
    probe_link=root/'digest symlink'; probe_link.symlink_to(probe)
    for invalid in (probe_link, root, root/'missing', 'relative'):
        assert not run(integrity,'sha256',invalid,ok=False)
    entry=sdk/'cao-workspace-build'
    reg = root/'registry'; reg.mkdir()
    lic = (repo/'LICENSE').read_bytes()
    def pkg(directory, name, version, code, effects, dep=''):
        loc = reg/directory
        (loc/'fragments').mkdir(parents=True)
        blob = (code+'\n').encode()
        (loc/'fragments/part.cao').write_bytes(blob)
        (loc/'LICENSE').write_bytes(lic)
        (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{digest(lic)}\nfile\tfragment\tpart\t{digest(blob)}\n')
        (loc/'cao.deps').write_text(f'CAO-DEPS\t2\neffect\tfragment\tpart\t{effects}\n'+dep)
    pkg('base','base','1.0.0','草·','pure')
    pkg('provider','provider','1.0.0','草·？艹','write','require\tbase\t1.0.0\n')
    initial = 'CAO-REGISTRY\t1\npackage\tbase\t1.0.0\tbase\npackage\tprovider\t1.0.0\tprovider\n'
    index=reg/'cao.registry';index.write_text(initial)
    ws=root/'app.workspace'
    body='CAO-WORKSPACE\t2\nallow\twrite\nrequire\tprovider\t1.0.0\nuse\tbase\tfragment\tpart\nuse\tprovider\tfragment\tpart\n'
    ws.write_text(body)
    exact=root/'first exact'
    run(entry,'--sdk-exact',sdk,reg,ws,exact)
    assert run(exact/'app')==b'2\n'
    oracle=root/'reference.lock'
    run(repo/'linux-x64/caolib','deps-lock',reg,ws,oracle)
    assert oracle.read_bytes()==(exact/'cao.resolved').read_bytes()
    old=tree(exact)
    replay=root/'same lock'
    run(entry,'--sdk-locked',sdk,reg,ws,exact/'cao.resolved',replay)
    assert tree(replay)==old
    pkg('provider-new','provider','1.1.0','草·草·？艹','write','require\tbase\t1.0.0\n')
    index.write_text(initial+'package\tprovider\t1.1.0\tprovider-new\n')
    ws.write_text(body.replace('provider\t1.0.0','provider\t^1.0.0'))
    upgraded=root/'upgrade'
    run(entry,'--sdk-range',sdk,reg,ws,upgraded)
    assert b'package\tprovider\t1.1.0\t' in (upgraded/'cao.resolved').read_bytes()
    assert run(upgraded/'app')==b'3\n'
    run(repo/'linux-x64/caolib','deps-lock',reg,ws,root/'range-reference.lock')
    assert (root/'range-reference.lock').read_bytes()==(upgraded/'cao.resolved').read_bytes()
    replay2=root/'upgraded locked'
    run(entry,'--sdk-locked',sdk,reg,ws,upgraded/'cao.resolved',replay2)
    assert tree(replay2)==tree(upgraded)
    bad=root/'bad'
    run(entry,'--sdk-locked',sdk,reg,ws,exact/'cao.resolved',bad,ok=False)
    run(entry,'--sdk-range',sdk,reg,ws,upgraded,ok=False)
    assert tree(exact)==old and tree(upgraded)==tree(replay2)
    run(entry,'--sdk-range','relative-sdk',reg,ws,bad,ok=False)
    broken=root/'missing helper';shutil.copytree(sdk,broken)
    helper=broken/'cao-workspace-range';helper.unlink()
    run(entry,'--sdk-range',broken,reg,ws,bad,ok=False)
    helper.symlink_to(sdk/'cao-workspace-range')
    run(entry,'--sdk-range',broken,reg,ws,bad,ok=False)
    helper.unlink()
    shutil.copy2(repo/'bootstrap/linux-arm64/cao',helper)
    run(entry,'--sdk-range',broken,reg,ws,bad,ok=False)
    (broken/'cao-integrity').unlink()
    shutil.copy2(sdk/'cao-workspace-range',helper)
    run(entry,'--sdk-range',broken,reg,ws,bad,ok=False)
    ws.write_text(ws.read_text().replace('allow\twrite','allow\tpure'))
    run(entry,'--sdk-range',sdk,reg,ws,bad,ok=False)
    assert not bad.exists() and not list(root.glob('*.cao-replay.*'))
print('x64 SDK: lock exact/range/replay, 2 -> 3, byte-identical replays and caolib lock parity; eight workspace refusals, eleven digest cases and four digest refusals; no caolib available in isolated SDK.')
