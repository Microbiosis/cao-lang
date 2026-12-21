#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify real ARM64/RV64 package builds with reconstructed solver and registry."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("qemu_dir", type=Path)
p.add_argument("workspace_sdk", type=Path)
p.add_argument("rebuilt", type=Path, help="directory of same-target registry and solver outputs")
p.add_argument("g2", type=Path, help="directory containing {arm64,riscv64}/g2-cao")
a = p.parse_args()
test = Path(__file__).resolve().with_name("workspace.py")
root = test.parents[2]
sdk = a.workspace_sdk.resolve()

def verify(target):
    arch, isa, other = target
    runner = a.qemu_dir.resolve() / f"qemu-{isa}"
    rebuilt = a.rebuilt.resolve()
    distro = root / f"native-toolchain/experimental/linux-{arch}"
    manager = root / f"linux-{arch}/caolib"
    if not (sdk / f"bootstrap/linux-{arch}/cao").read_bytes() == (
            a.g2.resolve() / arch / "g2-cao").read_bytes():
        raise ValueError(f"{arch}: workspace SDK compiler differs from the verified generation")
    for name in ("cao-workspace-solve", "cao-workspace-registry"):
        candidate = rebuilt / f"{name}-{arch}"
        if candidate.read_bytes() != (distro / name).read_bytes():
            raise ValueError(f"{arch}: {name} does not match the distributed binary")
    out = subprocess.check_output([
        sys.executable, test, manager, rebuilt / f"cao-workspace-solve-{arch}", sdk,
        rebuilt / f"cao-workspace-registry-{arch}", "--runner", runner,
        "--wrong-solver", rebuilt / f"cao-workspace-solve-{other}",
    ], timeout=1200)
    return arch + "\n" + out.decode()

with ThreadPoolExecutor(2) as pool:
    for line in pool.map(verify, [("arm64", "aarch64", "riscv64"), ("riscv64", "riscv64", "arm64")]):
        print(line, end="", flush=True)
