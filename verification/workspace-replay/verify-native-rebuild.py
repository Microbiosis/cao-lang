#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Drive tests of the native rebuilding tool (Python never splits emitter files)."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess as sp

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("qemu", type=Path)
p.add_argument("g2", type=Path, help="directory containing {arm64,riscv64}/g2-cao")
p.add_argument("output", type=Path, help="new directory")
p.add_argument("--jobs", type=int, default=6)
a = p.parse_args()
root = Path(__file__).resolve().parents[2]
a.output.mkdir()
out = a.output.resolve()
targets = dict(arm64="aarch64", riscv64="riscv64")
def prepare(arch, isa):
    jobs = []
    q = a.qemu.resolve() / f"qemu-{isa}"
    exe = root / f"native-toolchain/experimental/linux-{arch}/cao-sdk-rebuild"
    compiler = a.g2.resolve() / arch / "g2-cao"
    source = root / f"source/runtime/linux-{arch}-sdk-rebuild.cao"
    rebuilt = out / f"cao-sdk-rebuild-{arch}"
    def run(driver, seed, src, destination, good=True, q=q):
        r = sp.run([q, driver, "--runner", q, seed, src, destination],
                   env={"PATH": "/nonexistent"}, timeout=1800, capture_output=True)
        assert (r.returncode == 0) == good, (r.args, r.stderr)
    run(exe, compiler, source, rebuilt)
    assert rebuilt.read_bytes() == exe.read_bytes()
    other = "riscv64" if arch == "arm64" else "arm64"
    negative = out / f"reject-{arch}"
    run(rebuilt, a.g2.resolve()/other/"g2-cao", source, negative, good=False)
    invalid = out / f"bad-source-{arch}.cao"
    other_source = source.with_name(f"linux-{other}-sdk-rebuild.cao")
    invalid.write_bytes(b"".join(other_source.read_bytes().splitlines(keepends=True)[:64]))
    run(rebuilt, compiler, invalid, negative, good=False)
    invalid.write_bytes(b"".join(source.read_bytes().splitlines(keepends=True)[:64]) + "草·\n".encode())
    run(rebuilt, compiler, invalid, negative, good=False)
    invalid.write_bytes("草 ·\n".encode())
    run(rebuilt, compiler, invalid, negative, good=False)
    run(rebuilt, compiler, source, rebuilt, good=False)
    assert not negative.exists() and rebuilt.read_bytes() == exe.read_bytes()
    invalid.unlink()
    assert not list(out.glob(f"*-{arch}.cao-replay.*"))
    print(arch, "coordinator rebuilt itself; five refusal tests passed", flush=True)
    for part in ("workspace-replay", "workspace-build", "workspace-range", "workspace-integrity", "trio"):
        name = "cao-prel-link-trio" if part == "trio" else f"cao-{part}"
        target = out / f"{name}-{arch}"
        original = exe.with_name(name)
        srcfile = source.with_name(f"linux-{arch}-{part}.cao")
        jobs.append((run, rebuilt, compiler, srcfile, target, original))
    return jobs

def build(job):
    run, driver, compiler, source, dest, reference = job
    run(driver, compiler, source, dest)
    assert dest.read_bytes() == reference.read_bytes()
    return dest.name

with ThreadPoolExecutor(a.jobs) as pool:
    jobs = [job for group in pool.map(lambda target: prepare(*target), targets.items()) for job in group]
    for result in pool.map(build, jobs):
        print(result, "byte identical", flush=True)
assert not list(out.glob("*.cao-replay.*"))
