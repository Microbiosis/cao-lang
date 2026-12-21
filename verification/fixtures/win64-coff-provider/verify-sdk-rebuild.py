# SPDX-License-Identifier: MIT
"""Check two generations of the bounded Windows COFF SDK from Cao source."""
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
repo = here.parents[2]
native = os.name == "nt"
if platform.machine().lower() not in {"amd64", "x86_64"}:
    raise SystemExit("x86-64 host required")
if not native and not sys.platform.startswith("linux"):
    raise SystemExit("use Windows x64 or the Linux x86-64 fixture harness")
empty = {"PATH": ""}
if native:
    # Preserve Windows loader context, not any development tools.
    for key in ("SystemRoot", "WINDIR", "TEMP", "TMP"):
        if key in os.environ:
            empty[key] = os.environ[key]
tool_rel = Path("native-toolchain/experimental/win64")
ship = repo / tool_rel
names = (
    "cao-coff-provider", "cao-coff-pe-link", "cao-coff-build",
    "cao-coff-build-locked", "cao-coff-lock-author", "cao-coff-build-stdlib",
)
source = repo / "source/compiler.cao"
seed = repo / "bootstrap/win64/cao.exe"

def equal(actual, expected):
    if actual.read_bytes() != expected.read_bytes():
        raise RuntimeError(f"byte mismatch: {actual.name} and {expected.name}")

with tempfile.TemporaryDirectory(prefix="Cao Windows SDK ") as tmp:
    root = Path(tmp).resolve()
    runner = []
    if not native:
        harness = root / "pe-runner"
        subprocess.run(["cc", "-O2", "-fPIE", "-pie", here / "pe-abi-harness.c", "-o", harness], check=True)
        runner = [harness]

    def invoke(exe, *args, **kwargs):
        return subprocess.run([*runner, exe, *args], env=empty, check=True, timeout=900, **kwargs)

    previous = seed
    reference = ship
    for generation in ("G1", "G2"):
        sdk = root / generation
        compiler = sdk / "bootstrap/win64/cao.exe"
        compiler.parent.mkdir(parents=True)
        tools = sdk / tool_rel
        tools.mkdir(parents=True)
        invoke(previous, "win64", source, compiler)
        equal(compiler, seed)
        for name in names:
            tool_source = repo / "source/runtime" / (name.replace("cao-", "win64-", 1) + ".cao")
            emitter = sdk / (name + "-emitter.exe")
            invoke(compiler, "win64", tool_source, emitter)
            binary = tools / (name + ".exe")
            with binary.open("xb") as out:
                invoke(emitter, stdout=out)
            equal(binary, reference / binary.name)
        previous, reference = compiler, tools
        print(f"{generation}: compiler and all {len(names)} COFF tools match", flush=True)

    g2 = root / "G2"
    # Existing manager runs the public build path. In Linux mode it uses
    # its Linux bootstrap for the separate provider-source-bundle route.
    if not native:
        host_seed = g2 / "bootstrap/linux-x64/cao"
        host_seed.parent.mkdir()
        shutil.copy2(repo / "bootstrap/linux-x64/cao", host_seed)
    report = g2 / "sixteen.exe"
    invoke(previous, "win64", repo / "examples/sixteen.cao", report)
    if invoke(report, capture_output=True).stdout.strip() != b"20":
        raise RuntimeError("G2-compiled application returned unexpected output")
    subprocess.run(
        [sys.executable, here / "verify-workspace.py"],
        env={**empty, "PATH": os.environ.get("PATH", ""), "CAO_WIN64_TEST_SDK": str(g2)},
        check=True, timeout=900,
    )
    print("PASS:", "Windows x64 OS" if native else "Linux Win64 ABI fixture harness; not Windows OS")
    print("Existing caolib is not rebuilt; not a full Windows SDK closure.")
