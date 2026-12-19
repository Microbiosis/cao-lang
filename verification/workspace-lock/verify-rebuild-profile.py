#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Two-generation Linux x64 Cao replay plus 28 native workspace tools.

This is an acceptance harness. It does not implement any workspace tool
or replace the existing prebuilt caolib host.
"""
import argparse
import concurrent.futures
import hashlib
from pathlib import Path
import shutil
import subprocess

p = argparse.ArgumentParser()
p.add_argument("bundle", type=Path, help="extracted candidate, containing bin/ and workspace-sdk/")
p.add_argument("new_output", type=Path)
p.add_argument("--jobs", type=int, default=4)
p.add_argument("--qemu-arm64", type=Path)
p.add_argument("--qemu-riscv64", type=Path)
p.add_argument("--stages", type=Path, help="optional already-rebuilt Linux x64 G1/G2; compared to G0")
a = p.parse_args()
sdk = a.bundle.resolve()
root = Path(__file__).resolve().parents[2]
out = a.new_output.resolve()
out.mkdir()
targets = ("linux-x64", "linux-arm64", "linux-riscv64", "win64")
tools = {
    "lock-write": "lock-write", "lock-compare": "lock-compare",
    "effects": "effects-check", "versions": "version-match", "graph": "graph-peel",
    "compose": "compose", "deps-scan": "deps-scan",
}
env = {"PATH": "/nonexistent"}
bootstrap = root / "bootstrap" / "linux-x64" / "cao"
compiler = root / "source" / "compiler.cao"

def run(*args, check=True):
    return subprocess.run(args, env=env, check=check, capture_output=True, timeout=1200)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def same(left, right):
    if left.read_bytes() != right.read_bytes():
        raise ValueError(f"binary mismatch: {left} != {right}")

if a.stages:
    g1, g2 = (a.stages.resolve() / name for name in ("G1", "G2"))
else:
    g1, g2 = (out / name for name in ("G1", "G2"))
    run(bootstrap, "linux-x64", compiler, g1)
    run(g1, "linux-x64", compiler, g2)
same(bootstrap, g1)
same(g1, g2)
print(f"x64 G0 = G1 = G2 SHA256 {digest(g2)}", flush=True)

def emit(target, name):
    ext = ".exe" if target == "win64" else ""
    relative = Path("native-workspace") / target / (name + ext)
    dest = out / relative
    dest.parent.mkdir(parents=True, exist_ok=True)
    run(g1, target, root / "source" / "tools" / f"workspace-{tools[name]}.cao", dest)
    same(dest, sdk / "workspace-sdk" / relative)
    return f"{target}/{name}: {digest(dest)}"
with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
    jobs = [pool.submit(emit,t,n) for t in targets for n in tools]
    for job in concurrent.futures.as_completed(jobs):
        print(job.result(), flush=True)

demo = sdk / "workspace-sdk" / "examples" / "locked-lib"
for target, short, runner in (("linux-x64", "x64", None), ("linux-arm64", "arm64", a.qemu_arm64),
                              ("linux-riscv64", "riscv64", a.qemu_riscv64), ("win64", "x64", None)):
    if runner is None and target in ("linux-arm64", "linux-riscv64"):
        print(f"{target}: matching runtime not requested, byte comparison only", flush=True)
        continue
    exten = ".exe" if target == "win64" else ""
    host = "linux-x64" if target == "win64" else target
    seed = out / "bootstrap" / host / "cao"
    seed.parent.mkdir(parents=True, exist_ok=True)
    if not seed.exists():
        shutil.copy2(g2 if host == "linux-x64" else sdk / "workspace-sdk" / "bootstrap" / host / "cao", seed)
    manager = sdk / "bin" / f"caolib-{short}"
    prefix = [runner.resolve()] if runner else []
    if runner is not None:
        native_scan = out / f"native-deps-scan-{target}"
        run(*prefix, seed, target, root / "source" / "tools" / "workspace-deps-scan.cao", native_scan)
        same(native_scan, out / "native-workspace" / target / "deps-scan")
        print(f"{target}: matching seed also rebuilt deps-scan byte for byte under QEMU", flush=True)
    flags = ["--native-workspace", out]
    if runner:
        flags += ["--native-lock-runner", runner.resolve()]
    lock = out / f"demo-{target}.resolved"
    app = out / ("demo-" + target + exten)
    run(*prefix, manager, "deps-lock", demo, demo / "demo.workspace", lock, *flags)
    same(lock, demo / "demo.resolved")
    run(*prefix, manager, "deps-exe", demo, demo / "demo.workspace", lock, out, app,
        *(["--target", "win64"] if target == "win64" else []), *flags)
    if target == "win64":
        image = app.read_bytes()
        start = int.from_bytes(image[60:64], "little")
        assert image[:2] == b"MZ" and image[start:start+6] == b"PE\0\0\x64\x86"
        print("win64: fresh lock and PE cross-build passed; Windows was not run", flush=True)
    else:
        assert run(*prefix, app).stdout == b"*"
        print(f"{target}: fresh lock and library app emitted '*'", flush=True)
    wrong_lock = out / f"old-{target}.resolved"
    lock_bytes = lock.read_bytes()
    wrong_lock.write_bytes(lock_bytes[:-2] + (b"0" if lock_bytes[-2:-1] != b"0" else b"1") + b"\n")
    blocked = out / ("blocked-" + target + exten)
    r = run(*prefix, manager, "deps-exe", demo, demo / "demo.workspace", wrong_lock, out, blocked,
            *(["--target", "win64"] if target == "win64" else []), *flags, check=False)
    assert r.returncode != 0 and b"DependencyLockMismatch" in r.stderr and not blocked.exists(), r.stderr
print("All replayed targets rejected a stale lock without publishing an executable.")
