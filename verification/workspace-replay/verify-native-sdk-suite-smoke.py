#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test publication with ten real native tools and a tiny Cao core fixture."""
import argparse
from pathlib import Path
import shutil, subprocess as sp
from concurrent.futures import ThreadPoolExecutor
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("qemu", type=Path)
p.add_argument("output", type=Path)
args = p.parse_args()
root = Path(__file__).resolve().parents[2]
out = args.output.resolve()
out.mkdir()
env = {'PATH':'/nonexistent'}
def test(pair):
    arch, isa = pair
    q = args.qemu.resolve()/f'qemu-{isa}'
    dist = root/'native-toolchain/experimental'/f'linux-{arch}'
    area = out/arch
    area.mkdir()
    suite = area/'prev'; suite.mkdir()
    source = area/'small-source/source'
    (source/'runtime').mkdir(parents=True)
    (source/'compiler.cao').write_text('曹··艹\n')
    previous = root/f'bootstrap/linux-{arch}/cao'
    shutil.copy2(previous, suite/'compiler')
    shutil.copy2(dist/'cao-sdk-rebuild', suite/'cao-sdk-rebuild')
    expected = area/'small-exe'
    sp.run([q, previous, source/'compiler.cao', expected], env=env, check=True)
    source_names = ('sdk-rebuild','workspace-replay','workspace-build','workspace-integrity','workspace-range','trio','workspace-registry','workspace-solve','workspace-sdk','package-pack')
    names = ("cao-sdk-rebuild", "cao-workspace-replay", "cao-workspace-build",
             "cao-workspace-integrity", "cao-workspace-range", "cao-prel-link-trio",
             "cao-workspace-registry", "cao-workspace-solve", "cao-workspace-sdk", "cao-package-pack")
    for name in source_names:
        f = f"linux-{arch}-{name}.cao"
        shutil.copyfile(root / "source/runtime" / f, source / "runtime" / f)
    new = area/'new'
    def run(dest, ok=True):
        p = sp.run([q, dist/'cao-workspace-sdk','--runner',q,'--rebuild', suite, source.parent, dest], env=env, timeout=300)
        assert (p.returncode==0)==ok,(arch,p)
    run(new)
    assert len(list(new.iterdir()))==11
    assert (new / "compiler").read_bytes() == expected.read_bytes()
    assert sp.check_output([q, new / "compiler"], env=env) == b'\x0a'
    for name in names:
        assert (new / name).read_bytes() == (dist / name).read_bytes(), (arch, name)
    # The fixture compiler product is not a compiler. Keep the actual previous
    # compiler for this lightweight second run, but switch both coordinators.
    shutil.copy2(new / "cao-sdk-rebuild", suite / "cao-sdk-rebuild")
    sp.run([q, new/"cao-workspace-sdk", '--runner', q, '--rebuild', suite, source.parent, area/'next'],
           env=env, check=True, timeout=300)
    for name in names:
        assert (new / name).read_bytes() == (area / "next" / name).read_bytes()
    run(new, False)
    (source/'runtime'/f'linux-{arch}-workspace-sdk.cao').unlink()
    bad = area/'bad'
    run(bad, False)
    assert not bad.exists() and not list(area.glob('*.cao-replay.*'))
    print(arch, '10 real helpers reproduced and trivial Cao test compiled and ran; no overwrite or partial output after last-step failure')
with ThreadPoolExecutor(2) as pool:
    list(pool.map(test,(('arm64','aarch64'),('riscv64','riscv64'))))
