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
p.add_argument('--tool', choices=('replay','build','range','integrity','trio'), default='replay')
p.add_argument('--jobs', type=int, default=4)
p.add_argument('--suite', action='store_true', help='rebuild all five components of the static workspace path')
p.add_argument('--compiler-set', type=Path, help='directory with ARM64 and RV64 generation compilers at TARGET/g2-cao')
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
jobs = []
targets = (('arm64', 'aarch64'), ('riscv64', 'riscv64'))
tools = ('replay','build','range','integrity','trio') if a.suite else (a.tool,)
def name(tool):
    return 'cao-prel-link-trio' if tool=='trio' else 'cao-workspace-'+tool
for target, isa in targets:
    for kind in tools:
        suffix = 'trio' if kind=='trio' else 'workspace-'+kind
        src = ROOT/f'source/runtime/linux-{target}-{suffix}.cao'
        for num, (code, expected) in enumerate(split(src.read_text(), limit=800)):
            jobs.append((num, target, isa, kind, code, expected))

def rebuild(job):
    num, target, isa, kind, code, expected = job
    qemu = a.qemu_bin_dir.resolve()/f'qemu-{isa}'
    seed = (a.compiler_set.resolve()/target/'g2-cao' if a.compiler_set
            else ROOT/f'bootstrap/linux-{target}/cao')
    with tempfile.TemporaryDirectory(dir=a.output) as tmp:
        source, tool = Path(tmp)/'emit.cao', Path(tmp)/'emit'
        source.write_text(code, encoding='utf-8')
        subprocess.run([qemu, seed, source, tool], env=ENV, check=True, timeout=480)
        data = subprocess.check_output([qemu, tool], env=ENV, timeout=30)
        if data != expected:
            raise RuntimeError(f'{target} {kind} emitter segment {num} differs')
        return target, kind, data

with ThreadPoolExecutor(a.jobs) as pool:
    results = list(pool.map(rebuild, jobs))
for target,_ in targets:
    for kind in tools:
        data = b''.join(d for t, k, d in results if t == target and k == kind)
        ref = ROOT/f'native-toolchain/experimental/linux-{target}'/name(kind)
        if data != ref.read_bytes():
            raise RuntimeError(f'{target} {kind} reconstructed executable differs')
        output = a.output/f'{name(kind)}-{target}'
        output.write_bytes(data)
        output.chmod(0o755)
        print(target, kind, hashlib.sha256(data).hexdigest(), flush=True)
