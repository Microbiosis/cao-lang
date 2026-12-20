#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Rebuild both Linux target replay tools from their Cao emitters."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import runpy
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
split = runpy.run_path(str(ROOT/'verification/armrv-prel-lock/replay-native.py'))['split']
ENV = {'PATH': '/nonexistent'}
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('qemu_bin_dir', type=Path)
p.add_argument('output', type=Path)
p.add_argument('--tool', choices=('replay','build','range'), default='replay')
p.add_argument('--jobs', type=int, default=4)
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
jobs = []
for target, isa in (('arm64', 'aarch64'), ('riscv64', 'riscv64')):
    src = ROOT/f'source/runtime/linux-{target}-workspace-{a.tool}.cao'
    for num, (code, expected) in enumerate(split(src.read_text(), limit=800)):
        jobs.append((num, target, isa, code, expected))

def rebuild(job):
    num, target, isa, code, expected = job
    qemu = a.qemu_bin_dir.resolve()/f'qemu-{isa}'
    seed = ROOT/f'bootstrap/linux-{target}/cao'
    with tempfile.TemporaryDirectory(dir=a.output) as tmp:
        source, tool = Path(tmp)/'emit.cao', Path(tmp)/'emit'
        source.write_text(code, encoding='utf-8')
        subprocess.run([qemu, seed, source, tool], env=ENV, check=True, timeout=480)
        data = subprocess.check_output([qemu, tool], env=ENV, timeout=30)
        if data != expected:
            raise RuntimeError(f'{target} emitter segment {num} differs')
        return target, data

with ThreadPoolExecutor(a.jobs) as pool:
    results = list(pool.map(rebuild, jobs))
for target in ('arm64', 'riscv64'):
    data = b''.join(d for t, d in results if t == target)
    ref = ROOT/f'native-toolchain/experimental/linux-{target}/cao-workspace-{a.tool}'
    if data != ref.read_bytes():
        raise RuntimeError(f'{target} reconstructed executable differs')
    output = a.output/f'cao-workspace-{a.tool}-{target}'
    output.write_bytes(data)
    output.chmod(0o755)
    print(target, hashlib.sha256(data).hexdigest(), flush=True)
