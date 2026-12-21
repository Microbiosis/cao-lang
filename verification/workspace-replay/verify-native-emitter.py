#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify direct target-native emission against the installed workspace tools."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess as sp
import time

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("qemu", type=Path)
p.add_argument("output", type=Path)
a = p.parse_args()
root = Path(__file__).resolve().parents[2]
out = a.output.resolve()
out.mkdir()
suite = {
    "sdk-rebuild": "cao-sdk-rebuild", "workspace-replay": "cao-workspace-replay",
    "workspace-build": "cao-workspace-build", "workspace-integrity": "cao-workspace-integrity",
    "workspace-range": "cao-workspace-range", "trio": "cao-prel-link-trio",
    "workspace-registry": "cao-workspace-registry", "workspace-solve": "cao-workspace-solve",
    "workspace-sdk": "cao-workspace-sdk",
}

def verify(arch, isa):
    q = a.qemu.resolve() / f"qemu-{isa}"
    d = root / f"native-toolchain/experimental/linux-{arch}"
    dest = out / arch
    dest.mkdir()

    def source(kind, arch=arch):
        return root / f"source/runtime/linux-{arch}-{kind}.cao"

    def emit(src, output, *, ok=True):
        r = sp.run([q, d / "cao-sdk-rebuild", "--emit-native", src, output],
                   env={"PATH": "/nonexistent"}, capture_output=True, timeout=90)
        assert (r.returncode == 0) == ok, (r.args, r.returncode, r.stderr)

    start = time.monotonic()
    for kind, name in suite.items():
        emit(source(kind), dest / name)
        assert (dest / name).read_bytes() == (d / name).read_bytes(), (arch, name)
    print(arch, "9 real tools reproduced in", round(time.monotonic() - start, 2), "seconds", flush=True)
    bad = dest / "bad.cao"
    absent = dest / "refused"
    other = "riscv64" if arch == "arm64" else "arm64"
    emit(source("sdk-rebuild", other), absent, ok=False)
    exact = source("sdk-rebuild").read_bytes()
    for data in [b"", "草 ·\n".encode(), exact + "草·\n".encode()]:
        bad.write_bytes(data)
        emit(bad, absent, ok=False)
        assert not absent.exists()
    occupied = dest / "preserve"
    occupied.write_bytes(b"unchanged")
    emit(source("sdk-rebuild"), occupied, ok=False)
    assert occupied.read_bytes() == b"unchanged"
    occupied.unlink()
    occupied.symlink_to(absent)
    emit(source("sdk-rebuild"), occupied, ok=False)
    assert occupied.is_symlink() and not absent.exists()
    assert not list(dest.glob("*.cao-replay.*"))
    print(arch, "six invalid sources or destinations refused", flush=True)

with ThreadPoolExecutor(2) as pool:
    list(pool.map(lambda pair: verify(*pair), (("arm64", "aarch64"), ("riscv64", "riscv64"))))
