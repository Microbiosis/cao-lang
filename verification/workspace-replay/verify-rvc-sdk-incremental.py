#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Rebuild the ten RV64 SDK helpers in two target-native generations.

The unchanged compiler is inherited from the separately accepted full
native dual rebuild. This is an incremental check, not a rerun of that
compiler's self-hosting test.
"""
import argparse, hashlib, json, shutil, subprocess, sys
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("qemu_dir", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--profile", choices=("rvc", "relax-hints", "fp-address"), default="rvc",
               help="select the applicable fixed-layout RV64 relocation profile")
p.add_argument("--prior-manifest",type=Path,help="exact manifest of the immediate accepted parent (for later SDK profiles)")
p.add_argument("--helpers-only", action="store_true",
               help="only build and attest the two SDK helper generations")
a = p.parse_args()
assert __debug__
here = Path(__file__).resolve().parent
root = here.parents[1]
q = a.qemu_dir.resolve() / "qemu-riscv64"
out = a.output.resolve()
out.mkdir()
dist = root / "native-toolchain/experimental/linux-riscv64"
src = root / "source/runtime"
compiler = root / "bootstrap/linux-riscv64/cao"
baseline_path = here / "armrv-wide-dual-rebuild.json"
baseline = json.loads(baseline_path.read_text())["targets"]["riscv64"]["generations"]
def h(f): return hashlib.sha256(f.read_bytes()).hexdigest()
assert h(compiler) == baseline["g1"]["compiler"] == baseline["g2"]["compiler"]
helpers = ["sdk-rebuild", "trio", "workspace-replay", "workspace-build",
           "workspace-integrity", "workspace-range", "workspace-registry",
           "workspace-solve", "workspace-sdk", "package-pack"]
gens = {}
for gen in (1, 2):
    stage = out / f"g{gen}"
    stage.mkdir()
    shutil.copy2(compiler, stage / "compiler")
    previous = dist if gen == 1 else out / "g1"
    for helper in helpers:
        name = "cao-prel-link-trio" if helper == "trio" else "cao-" + helper
        target = stage / name
        subprocess.run([q, previous / "cao-sdk-rebuild", "--emit-native",
                        src / f"linux-riscv64-{helper}.cao", target],
                       env={"PATH": "/nonexistent"}, check=True, timeout=120)
        assert target.read_bytes() == (dist / name).read_bytes()
    gens[f"g{gen}"] = {f.name: h(f) for f in stage.iterdir()}
assert gens["g1"] == gens["g2"]
prior=baseline["g2"]
if a.prior_manifest:
    entries={name.removeprefix("./"): digest for digest,name in (line.split(None,1) for line in a.prior_manifest.read_text().splitlines())}
    prior={name:entries[f"native-toolchain/experimental/linux-riscv64/{name}"] for name in gens["g2"] if name!="compiler"}
    prior["compiler"]=entries["bootstrap/linux-riscv64/cao"]
assert {k for k,v in gens["g2"].items() if v != prior[k]} == {"cao-prel-link-trio"}
receipt = {"schema": f"cao-riscv64-{a.profile}-incremental-v1", "runtime": "QEMU-user",
           "path_empty": True, "physical_hardware_verified": False,
           "compiler_reused_from_prior_full_native_dual_rebuild": True,
           "baseline_receipt_sha256": h(baseline_path),
           "compiler_source_sha256": h(root / "source/compiler.cao"),
           "helper_generations_rebuilt": 20, "release_products_match": True,
           "generations": gens}
if a.prior_manifest:receipt["immediate_parent_manifest_sha256"]=h(a.prior_manifest)
if not a.helpers_only:
    (out / "riscv64").mkdir()
    (out / "riscv64/g2-cao").symlink_to(out / "g2/compiler")
    for f in (out / "g2").glob("cao-*"):
        (out / (f.name + "-riscv64")).symlink_to(f)
    subprocess.run([sys.executable, here / "verify-target-objects.py",
                    "--target", "riscv64", "--"+a.profile, "--without-manager",
                    "--rebuilt", out, "--compiler-set", out, "--sdk-entry", out,
                    q.parent], check=True)
    receipt[f"managed_{a.profile.replace('-', '_')}_upgrade_and_old_replay"] = True
(out / "receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True)+"\n")
print(json.dumps(receipt))
