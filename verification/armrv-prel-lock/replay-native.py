# SPDX-License-Identifier: MIT
"""Rebuild the CPL1 tools from their distributed Cao source under matching QEMU."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
TARGETS = {"arm64": ("aarch64", "1fa7c2d4de0d3b9811aa0e193558ae50b7e1f6c73149568e454312dc743cb4bb"),
           "riscv64": ("riscv64", "ec6ac6cad86302cc4b5d87792e05444b1e06d88d84e4aca397f0b76d1db4bd48")}
DELTA = {"草·": 1, "草艹": -1, "曹·": 10, "操·": -10, "曹草": 16, "操草": -16}
ENV = {"PATH": "/nonexistent"}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def split(source, limit=250):
    tokens = ''.join(source.split())
    if len(tokens) % 2 or not tokens.endswith('·艹'):
        raise ValueError("expected whole two-character instructions ending in output")
    current, expected, prefix, code = 0, bytearray(), '', []
    for i in range(0, len(tokens), 2):
        token = tokens[i:i+2]
        code.append(token)
        if token != '·艹':
            current = (current + DELTA[token]) % 256
            continue
        expected.append(current)
        if len(expected) == limit:
            yield prefix + ''.join(code), bytes(expected)
            prefix = '曹草' * (current // 16) + '草·' * (current % 16)
            code, expected = [], bytearray()
    if code:
        yield prefix + ''.join(code), bytes(expected)

def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)

def replay(arch, cache, jobs, bound=False, pair=False, trio=False):
    isa, expected = TARGETS[arch]
    qemu = Path(os.environ.get('QEMU_BIN_DIR', '/usr/bin')).resolve() / ('qemu-' + isa)
    seed = ROOT / 'bootstrap' / ('linux-' + arch) / 'cao'
    tool_name = 'cao-prel-compose-bound' if bound else 'cao-prel-compose-locked'
    source_name = 'bound-lock' if bound else 'prel-lock'
    if pair:
        tool_name, source_name = 'cao-prel-link-pair', 'pair'
    if trio:
        tool_name, source_name = 'cao-prel-link-trio', 'trio'
    source = ROOT / 'source' / 'runtime' / f'linux-{arch}-{source_name}.cao'
    existing = ROOT / 'native-toolchain' / 'experimental' / ('linux-' + arch) / tool_name
    if bound or pair or trio:
        expected = sha(existing.read_bytes())
    root = cache / arch / (sha(seed.read_bytes() + source.read_bytes() + Path(__file__).read_bytes() + qemu.read_bytes()))
    root.mkdir(parents=True, exist_ok=True)
    def build(job):
        i, (text, oracle) = job
        dst = root / f'{i:03d}.bin'
        if dst.is_file() and dst.read_bytes() == oracle:
            print(arch, i, 'verified cached', len(oracle), flush=True)
            return dst.read_bytes()
        with tempfile.TemporaryDirectory(dir=root) as d:
            inp, out = Path(d) / 'emit.cao', Path(d) / 'emit'
            inp.write_text(text, encoding='utf-8')
            subprocess.run([qemu, seed, inp, out], env=ENV, check=True, timeout=240)
            data = subprocess.check_output([qemu, out], env=ENV, timeout=30)
            require(data == oracle, (arch, i, sha(data), sha(oracle)))
            ready = Path(d) / 'checked'
            ready.write_bytes(data)
            ready.replace(dst)
        print(arch, i, 'rebuilt', len(data), flush=True)
        return data
    with ThreadPoolExecutor(jobs) as pool:
        tool = b''.join(pool.map(build, enumerate(split(source.read_text(encoding='utf-8')))))
    require(sha(tool) == expected, (arch, sha(tool), expected))
    require(existing.read_bytes() == tool, (arch, "mismatch against distribution"))
    out = cache / f'{arch}-{tool_name}'
    out.write_bytes(tool)
    out.chmod(0o755)
    print(arch, 'target-compiler replay exact:', sha(tool), flush=True)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('arch', choices=TARGETS)
    parser.add_argument('--cache', required=True, type=Path)
    parser.add_argument('--jobs', type=int, default=4)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--trio', action='store_true', help='rebuild the three-object CBL3 linker')
    mode.add_argument('--pair', action='store_true', help='rebuild the cross-object CBL2 linker')
    mode.add_argument('--bound', action='store_true', help='rebuild the newer bounded CBL1 tool')
    args = parser.parse_args()
    replay(args.arch, args.cache.resolve(), args.jobs, args.bound, args.pair, args.trio)
