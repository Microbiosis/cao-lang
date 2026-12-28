#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run two successive ARM64/RISC-V64 static SDK rebuilds with an empty PATH."""
import argparse
from hashlib import sha256
import json
import platform
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess as sp
import sys

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("qemu", type=Path, nargs="?")
p.add_argument("--host-native", action="store_true", help="run directly on matching Linux ARM64/RISC-V64 without QEMU")
p.add_argument("--target", choices=("arm64", "riscv64"))
p.add_argument("output", type=Path)
a = p.parse_args()
if not __debug__:
    p.error("acceptance requires Python assertions (do not use -O)")
root = Path(__file__).resolve().parents[2]
pairs = (("arm64", "aarch64"), ("riscv64", "riscv64"))
if a.target:
    pairs = tuple(v for v in pairs if v[0] == a.target)
if a.host_native:
    if a.qemu is not None or sys.platform != "linux":
        p.error("--host-native requires matching Linux and no QEMU directory")
    pairs = tuple(v for v in pairs if v[1] == platform.machine())
    if not pairs:
        p.error("--host-native requires a matching Linux AArch64 or RISC-V64 host")
    engines = None
else:
    if a.qemu is None:
        p.error("supply a QEMU directory or --host-native")
    engines = a.qemu.resolve()
    for _, isa in pairs:
        if not (engines / f"qemu-{isa}").is_file():
            p.error(f"missing QEMU executable for {isa}")
out = a.output.resolve()
out.mkdir()
tools = (
    "cao-sdk-rebuild", "cao-workspace-replay", "cao-workspace-build",
    "cao-workspace-integrity", "cao-workspace-range", "cao-prel-link-trio",
    "cao-workspace-registry", "cao-workspace-solve", "cao-workspace-sdk", "cao-package-pack",
)

def verify(arch, isa):
    q = None if a.host_native else engines / f"qemu-{isa}"
    runner = () if q is None else (q,)
    child_runner = () if q is None else ("--runner", q)
    dist = root / f"native-toolchain/experimental/linux-{arch}"
    base = out / arch
    base.mkdir()
    seed = base / "seed"
    seed.mkdir()
    shutil.copy2(root / f"bootstrap/linux-{arch}/cao", seed / "compiler")
    shutil.copy2(dist / "cao-sdk-rebuild", seed / "cao-sdk-rebuild")
    g1, g2 = base / "g1", base / "g2"

    def rebuild(entry, previous, src, dest, *, ok=True):
        r = sp.run([*runner, entry, *child_runner, "--rebuild", previous, src, dest],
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
        released = root / f"bootstrap/linux-{arch}/cao" if name == "compiler" else dist / name
        assert (g2 / name).read_bytes() == released.read_bytes(), (arch, name)
    rebuild(g2 / "cao-workspace-sdk", g2, root, g2, ok=False)
    assert all((g1 / name).read_bytes() == (g2 / name).read_bytes() for name in expected)

    absent = base / "reject"
    incomplete = base / "incomplete"
    (incomplete / "source/runtime").mkdir(parents=True)
    (incomplete / "source/compiler.cao").write_text("曹··艹\n", encoding="utf-8")
    rebuild(g2 / "cao-workspace-sdk", g2, incomplete, absent, ok=False)
    assert not absent.exists() and not list(base.glob("*.cao-replay.*"))
    print(arch, "11 products identical; occupied output and incomplete source refused", flush=True)

with ThreadPoolExecutor(len(pairs)) as pool:
    list(pool.map(lambda v: verify(*v), pairs))

for arch, _ in pairs:
    base = out / arch
    (base / "g2-cao").symlink_to(base / "g2/compiler")
    for name in tools:
        (out / f"{name}-{arch}").symlink_to(base / "g2" / name)
mode_args = ["--host-native"] if a.host_native else [engines]
if a.target:
    mode_args += ["--target", a.target]
object_test = Path(__file__).with_name("verify-target-objects.py")
for fixture in ([], ["--multi-data-sections"], ["--multi-text"], ["--all-multi-text"], ["--cross-symbol"], ["--tail-branch"], ["--cross-data"], ["--data-origin"], ["--absolute-data"], ["--absolute32"], ["--function-pointer"], ["--page-address"], ["--memory-address"], ["--interleaved-address"], ["--shared-high"], ["--narrow-address"], ["--byte-pointer"], ["--provider-bundle"]):
    sp.run([sys.executable, object_test, *mode_args,
            "--rebuilt", out, "--compiler-set", out, "--sdk-entry", out,
            "--without-manager", *fixture], check=True)
sp.run([sys.executable, Path(__file__).with_name("verify-managed-provider.py"),
        *mode_args, "--suite", out], check=True)
sp.run([sys.executable, Path(__file__).with_name("verify-managed-provider.py"),
        *mode_args, "--suite", out, "--data-only"], check=True)
sp.run([sys.executable, Path(__file__).with_name("verify-managed-provider.py"),
        *mode_args, "--suite", out, "--data-only", "--multi-fragment"], check=True)
sp.run([sys.executable, Path(__file__).with_name("verify-managed-provider.py"),
        *mode_args, "--suite", out, "--large-chain"], check=True)
sp.run([sys.executable, Path(__file__).with_name("verify-managed-provider.py"),
        *mode_args, "--suite", out, "--large-chain", "--auto-large-smoke"], check=True)
sp.run([sys.executable, Path(__file__).with_name("verify-target-native-package.py"),
        *mode_args, "--suite", out, "--bound"], check=True)
if any(arch=="arm64" for arch,_ in pairs):
    adr_args = ["--host-native"] if a.host_native else [engines]
    sp.run([sys.executable, object_test, *adr_args, "--target", "arm64",
            "--rebuilt", out, "--compiler-set", out, "--sdk-entry", out,
            "--without-manager", "--adr-address"], check=True)
    sp.run([sys.executable, object_test, *adr_args, "--target", "arm64",
            "--rebuilt", out, "--compiler-set", out, "--sdk-entry", out,
            "--without-manager", "--simd-address"], check=True)
if any(arch=="riscv64" for arch,_ in pairs):
    rvc_args = ["--host-native"] if a.host_native else [engines]
    sp.run([sys.executable, object_test, *rvc_args, "--target", "riscv64",
            "--rebuilt", out, "--compiler-set", out, "--sdk-entry", out,
            "--without-manager", "--rvc"], check=True)
    sp.run([sys.executable, object_test, *rvc_args, "--target", "riscv64",
            "--rebuilt", out, "--compiler-set", out, "--sdk-entry", out,
            "--without-manager", "--relax-hints"], check=True)
for arch, _ in pairs:
    discovery_args = ["--host-native"] if a.host_native else [engines]
    sp.run([sys.executable, Path(__file__).with_name("verify-declared-objects.py"),
            *discovery_args, "--suite", out, "--target", arch], check=True)
    sp.run([sys.executable, Path(__file__).with_name("verify-declared-objects.py"),
            *discovery_args, "--suite", out, "--target", arch, "--auto-roles"], check=True)
    sp.run([sys.executable, Path(__file__).with_name("verify-locked-object-graph.py"),
            *discovery_args, "--suite", out, "--target", arch], check=True)
    sp.run([sys.executable, Path(__file__).with_name("verify-source-lock-graph.py"),
            *(["--host-native"] if a.host_native else ["--qemu-bin-dir", engines]),
            "--suite", out, "--target", arch], check=True)
receipt = {
    "schema": "cao-armrv-sdk-acceptance-v1",
    "execution": "matching-linux-host" if a.host_native else "qemu-user",
    "host_machine": platform.machine(),
    "host_kernel": platform.release(),
    "child_path": "/nonexistent",
    "physical_hardware_verified": False,
    "targets": {},
}
for arch, _ in pairs:
    generations = {}
    for gen in ("g1", "g2"):
        generations[gen] = {f.name: sha256(f.read_bytes()).hexdigest()
                            for f in sorted((out / arch / gen).iterdir())}
    assert generations["g1"] == generations["g2"]
    receipt["targets"][arch] = {
        "generations": generations, "release_products_match": True, "adr_address_upgrade_and_replay": arch=="arm64", "simd_address_upgrade_and_replay": arch=="arm64", "rvc_upgrade_and_replay": arch=="riscv64", "relax_hints_upgrade_and_replay": arch=="riscv64",
        "ordinary_bound_build": True, "multi_data_upgrade_and_replay": True, "multi_text_upgrade_and_replay": True, "all_multi_text_upgrade_and_replay": True, "cross_symbol_upgrade_and_replay": True, "tail_branch_upgrade_and_replay": True, "cross_data_upgrade_and_replay": True, "data_origin_upgrade_and_replay": True, "absolute_data_upgrade_and_replay": True, "function_pointer_upgrade_and_replay": True, "provider_bundle_upgrade_and_replay": True, "managed_provider_packages_upgrade_and_replay": True, "managed_data_only_packages_upgrade_and_replay": True, "managed_multi_fragment_packages_upgrade_and_replay": True, "managed_large_chain_upgrade_and_replay": True, "managed_declared_object_discovery": True, "managed_single_app_auto_roles": True, "managed_auto_large_chain": True, "managed_object_locked_graph_validation": True,
        "package_registry_and_bound_build": True,
    }
with (out / "receipt.json").open("x", encoding="utf-8") as f:
    json.dump(receipt, f, indent=2, sort_keys=True)
    f.write("\n")
print("SDK acceptance passed:", receipt["execution"], ", ".join(receipt["targets"]), flush=True)
