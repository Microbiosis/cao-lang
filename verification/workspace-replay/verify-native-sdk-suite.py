#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run two successive ARM64/RISC-V64 static SDK rebuilds with an empty PATH."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess as sp
import sys

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("qemu", type=Path)
p.add_argument("output", type=Path)
a = p.parse_args()
root = Path(__file__).resolve().parents[2]
engines = a.qemu.resolve()
out = a.output.resolve()
out.mkdir()
tools = (
    "cao-sdk-rebuild", "cao-workspace-replay", "cao-workspace-build",
    "cao-workspace-integrity", "cao-workspace-range", "cao-prel-link-trio",
    "cao-workspace-registry", "cao-workspace-solve", "cao-workspace-sdk", "cao-package-pack",
)

def verify(arch, isa):
    q = engines / f"qemu-{isa}"
    dist = root / f"native-toolchain/experimental/linux-{arch}"
    base = out / arch
    base.mkdir()
    seed = base / "seed"
    seed.mkdir()
    shutil.copy2(root / f"bootstrap/linux-{arch}/cao", seed / "compiler")
    shutil.copy2(dist / "cao-sdk-rebuild", seed / "cao-sdk-rebuild")
    g1, g2 = base / "g1", base / "g2"

    def rebuild(entry, previous, src, dest, *, ok=True):
        r = sp.run([q, entry, "--runner", q, "--rebuild", previous, src, dest],
                   env={"PATH": "/nonexistent"}, timeout=1800, capture_output=True)
        assert (r.returncode == 0) == ok, (r.args, r.returncode, r.stderr)

    rebuild(dist / "cao-workspace-sdk", seed, root, g1)
    shutil.rmtree(seed)
    print(arch, "G1 reconstructed, initial seeds removed", flush=True)
    rebuild(g1 / "cao-workspace-sdk", g1, root, g2)
    expected = {"compiler", *tools}
    assert {f.name for f in g1.iterdir()} == {f.name for f in g2.iterdir()} == expected
    for name in expected:
        assert (g1 / name).read_bytes() == (g2 / name).read_bytes(), (arch, name)
        if name != "compiler":
            assert (g2 / name).read_bytes() == (dist / name).read_bytes(), (arch, name)
    rebuild(g2 / "cao-workspace-sdk", g2, root, g2, ok=False)
    assert all((g1 / name).read_bytes() == (g2 / name).read_bytes() for name in expected)

    absent = base / "reject"
    incomplete = base / "incomplete"
    (incomplete / "source/runtime").mkdir(parents=True)
    (incomplete / "source/compiler.cao").write_text("曹··艹\n", encoding="utf-8")
    rebuild(g2 / "cao-workspace-sdk", g2, incomplete, absent, ok=False)
    assert not absent.exists() and not list(base.glob("*.cao-replay.*"))
    print(arch, "11 products identical; occupied output and incomplete source refused", flush=True)

with ThreadPoolExecutor(2) as pool:
    list(pool.map(lambda v: verify(*v), (("arm64", "aarch64"), ("riscv64", "riscv64"))))

for arch in ("arm64", "riscv64"):
    base = out / arch
    (base / "g2-cao").symlink_to(base / "g2/compiler")
    for name in tools:
        (out / f"{name}-{arch}").symlink_to(base / "g2" / name)
sp.run([sys.executable, Path(__file__).with_name("verify-target-objects.py"),
        engines, "--rebuilt", out, "--compiler-set", out, "--sdk-entry", out,
        "--without-manager"], check=True)
sp.run([sys.executable, Path(__file__).with_name("verify-target-native-package.py"),
        engines, "--suite", out, "--bound"], check=True)
