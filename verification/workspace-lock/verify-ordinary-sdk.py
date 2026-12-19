#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise regular source dependencies and matching ELF or Windows PE output."""
import argparse
from pathlib import Path
import shutil
import os
import struct
import subprocess
import tempfile

p = argparse.ArgumentParser()
p.add_argument("manager", type=Path)
p.add_argument("target", choices=("linux-x64", "linux-arm64", "linux-riscv64", "win64"))
p.add_argument("helpers", type=Path)
p.add_argument("--runner", type=Path)
p.add_argument("--native-compose", action="store_true")
p.add_argument("--profile", type=Path)
a = p.parse_args()
native_windows = os.name == "nt"
is_win_output = a.target == "win64"
cross_win = is_win_output and not native_windows
if native_windows and not is_win_output:
    p.error("use win64 for the Windows manager")
if a.runner and is_win_output:
    p.error("runner is for Linux ARM/RV")
host_target = "linux-x64" if cross_win else a.target
ext = ".exe" if is_win_output else ""
base_suffix = "win64.exe" if native_windows else host_target[6:]

root = Path(__file__).resolve().parents[2]
helpers = a.helpers.resolve()
host = [a.runner.resolve()] if a.runner else []
cli = [*host, a.manager.resolve()]
suffix = ["--native-effects", helpers / f"effects-{base_suffix}",
          "--native-lock-writer", helpers / f"v2-{host_target}{ext if native_windows else ''}"]
compare = ["--native-lock-compare", helpers / f"compare-{base_suffix}"]
if host:
    suffix += ["--native-lock-runner", *host]
native = ["--native-compose", helpers / f"compose-{base_suffix}"] if a.native_compose else []
env = ({"PATH": r"C:\nonexistent", "SystemRoot": os.environ["SystemRoot"]} if native_windows else {"PATH": "/nonexistent"})

def invoke(*args, ok=True, expected=None):
    r = subprocess.run([*cli, *args], env=env, capture_output=True, timeout=120)
    assert (r.returncode == 0) == ok, (args, r.returncode, r.stderr)
    if expected:
        assert expected in r.stderr, r.stderr
    return r

with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    for name, corpus, needed in (("base", "草·" + " " * 266 + "\n", "pure"), ("provider", "草·？艹\n", "write")):
        package = d / name
        (package / "fragments").mkdir(parents=True)
        shutil.copyfile(root / "LICENSE", package / "LICENSE")
        (package / "fragments" / "part.cao").write_bytes(corpus.encode("utf-8"))
        index = package / "index"
        index.write_text(f"CAO-INDEX\t1\npackage\t{name}\t1.0.0\nfile\tfragment\tpart\n", newline="\n")
        invoke("pack", package, index, package / "cao.package")
        meta = f"CAO-DEPS\t2\neffect\tfragment\tpart\t{needed}\n"
        if name == "provider":
            meta += "require\tbase\t1.0.0\n"
        (package / "cao.deps").write_text(meta, newline="\n")
    (d / "cao.registry").write_text("CAO-REGISTRY\t1\npackage\tbase\t1.0.0\tbase\n"
                                    "package\tprovider\t1.0.0\tprovider\n", newline="\n")
    workspace = d / "workspace"
    uses = "require\tprovider\t1.0.0\nuse\tbase\tfragment\tpart\nuse\tprovider\tfragment\tpart\n"
    sdk = d / "sdk"
    profile = []
    if a.profile:
        # Copy to a disposable directory for wrong-arch/missing-step tests.
        shutil.copytree(a.profile.resolve() / "native-workspace", sdk / "native-workspace")
        profile = ["--native-workspace", sdk, *(["--native-lock-runner", *host] if host else [])]
    name = "cao.exe" if native_windows else "cao"
    tool = sdk / "bootstrap" / host_target / name
    tool.parent.mkdir(parents=True)
    compiler = (a.profile.resolve() if a.profile else root) / "bootstrap" / host_target / name
    shutil.copy2(compiler, tool)
    for strict in (False, True):
        workspace.write_text(("CAO-WORKSPACE\t2\nallow\twrite\n" if strict else "CAO-WORKSPACE\t1\n") + uses, newline="\n")
        lock = d / f"lock-{strict}"
        invoke("deps-lock", d, workspace, lock, *(profile or suffix))
        if profile:
            default_lock = d / f"default-lock-{strict}"
            invoke("deps-lock", d, workspace, default_lock)
            assert lock.read_bytes() == default_lock.read_bytes()
            invoke("deps-check", d, workspace, lock, *profile)
            vendor = d / f"vendor-{strict}"
            invoke("deps-vendor", d, workspace, lock, vendor, *profile)
            assert (vendor / "cao.resolved").read_bytes() == lock.read_bytes()
            invoke("deps-check", vendor, vendor / "cao.workspace", vendor / "cao.resolved", *profile)
            if strict:
                disallowed = d / "disallowed"
                disallowed.write_text("CAO-WORKSPACE\t2\nallow\tpure\n" + uses, newline="\n")
                rejected = d / "rejected"
                invoke("deps-lock", d, disallowed, rejected, *profile,
                       ok=False, expected=b"EffectNotAllowed")
                assert not rejected.exists()
        check_suffix = profile or [*native, *suffix[:2], *compare, *suffix[2:]]
        dest = d / f"app-{strict}{ext}"
        def build(path, runner=host, ok=True, expected=None):
            invoke("deps-exe", d, workspace, lock, sdk, path,
                   *(["--runner", *runner] if runner and not profile else ["--target", "win64"] if cross_win else []), *check_suffix, ok=ok, expected=expected)
        build(dest)
        if is_win_output:
            payload = dest.read_bytes()
            pe = struct.unpack_from("<I",payload,60)[0]
            assert payload[:2] == b"MZ" and payload[pe:pe+6] == b"PE\0\0\x64\x86"
            assert struct.unpack_from("<H",payload,pe+24)[0] == 0x20b
        if not cross_win:
            assert subprocess.check_output([*host, dest], env=env) == b"2\n"
        source = d / f"composed-{strict}.cao"
        invoke("deps-build", d, workspace, lock, source, *check_suffix)
        reference = d / f"reference-{strict}.cao"
        invoke("deps-build", d, workspace, lock, reference, *([] if profile else check_suffix[len(native):]))
        assert source.read_bytes() == reference.read_bytes()
        if native and not native_windows:
            bad = [native[0], "relative-compose", *check_suffix[2:]]
            broken = d / f"broken-{strict}.cao"
            invoke("deps-build", d, workspace, lock, broken, *bad, ok=False,
                   expected=b"TrustedComposerMustBeAbsolute")
            assert not broken.exists()
            if not host:
                helper = d / "short-reply"
                helper.write_text("#!/bin/sh\nprintf bad\n")
                helper.chmod(0o700)
                broken_native = [native[0], helper, *check_suffix[2:]]
                invoke("deps-build", d, workspace, lock, broken, *broken_native,
                       ok=False, expected=b"BadNativeComposeReceipt")
                assert not broken.exists()
                assert not list(d.glob(".caolib-compose-*"))
        control = d / f"control-{strict}{ext}"
        subprocess.run([*host, compiler, a.target, source, control], env=env, check=True, timeout=120)
        assert dest.read_bytes() == control.read_bytes()
        build(dest, ok=False, expected=b"PathAlreadyExists")
        assert dest.read_bytes() == control.read_bytes()
        blocked = d / f"blocked{ext}"
        raw = lock.read_bytes()
        lock.write_bytes(raw[:-2] + (b"0" if raw[-2:-1] != b"0" else b"1") + raw[-1:])
        build(blocked, ok=False, expected=b"DependencyLockMismatch")
        assert not blocked.exists()
        lock.write_bytes(raw)
        tool.unlink()
        build(blocked, ok=False, expected=b"FileNotFound")
        assert not blocked.exists()
        foreign = "linux-arm64" if host_target == "linux-x64" else "linux-x64"
        shutil.copy2(root / "bootstrap" / foreign / "cao", tool)
        build(blocked, ok=False, expected=b"WrongNativeTarget")
        assert not blocked.exists()
        shutil.copy2(compiler, tool)
        if not is_win_output and not profile:
            build(blocked, runner=[Path("relative-runner")], ok=False, expected=b"TrustedRunnerMustBeAbsolute")
        elif is_win_output:
            bad_dest = d / "no-extension"
            build(bad_dest, ok=False, expected=b"OutputMustBeExe")
            assert not bad_dest.exists()
            if cross_win:
                invoke("deps-exe", d, workspace, lock, sdk, blocked, "--target", "win32",
                       *check_suffix, ok=False, expected=b"WrongNativeTarget")
        if profile:
            native_dir = sdk / "native-workspace" / host_target
            scanner = native_dir / ("deps-scan.exe" if native_windows else "deps-scan")
            scanner_saved = scanner.with_suffix(".saved")
            scanner.rename(scanner_saved)
            build(blocked, ok=False, expected=b"FileNotFound")
            assert not blocked.exists()
            shutil.copy2(native_dir / ("compose.exe" if native_windows else "compose"), scanner)
            build(blocked, ok=False, expected=b"BadDependencyManifest")
            assert not blocked.exists()
            scanner.unlink()
            scanner_saved.rename(scanner)
            deps_path = d / "provider" / "cao.deps"
            valid_deps = deps_path.read_bytes()
            bad_manifest_lock = d / f"bad-manifest-{strict}.resolved"
            for malformed in (valid_deps[:-1], valid_deps + b"require\tbase\t1.0.0\textra\n",
                              valid_deps.replace(b"CAO-DEPS\t2", b"CAO-DEPS\t1")):
                deps_path.write_bytes(malformed)
                invoke("deps-lock", d, workspace, bad_manifest_lock, *profile, ok=False,
                       expected=b"BadDependencyManifest")
                assert not bad_manifest_lock.exists()
            deps_path.write_bytes(valid_deps)
            assert not list(d.glob(".caolib-deps-scan-*"))
            composer = native_dir / ("compose.exe" if native_windows else "compose")
            saved = composer.with_suffix(".saved")
            composer.rename(saved)
            build(blocked, ok=False, expected=b"FileNotFound")
            assert not blocked.exists()
            shutil.copy2(root / "bootstrap" / ("linux-arm64" if host_target != "linux-arm64" else "linux-x64") / "cao", composer)
            build(blocked, ok=False, expected=b"WrongNativeTarget")
            assert not blocked.exists()
            composer.unlink()
            saved.rename(composer)
            bad = d / "profile-relative.cao"
            invoke("deps-build", d, workspace, lock, bad, "--native-workspace",
                   "relative", ok=False, expected=b"TrustedWorkspaceProfileMustBeAbsolute")
            assert not bad.exists()
            invoke("deps-build", d, workspace, lock, bad, *profile,
                   "--native-lock-writer", helpers / f"v2-{host_target}", ok=False,
                   expected=b"caolib 2.0.0")
            assert not bad.exists()
        assert not blocked.exists()
        assert not list(d.glob(".caolib-build-*"))
        assert not list(d.glob(".caolib-lock-writer-*"))
    if cross_win:
        print("win64: both ordinary and strict transitive source builds emitted valid PE32+ AMD64; direct compiler bytes match. No Windows execution.")
    else:
        print(a.target, "ordinary and strict transitive source packages ran, stdout=2; direct compiler bytes match.")
    print("Stale locks, occupied destination, missing/wrong-target compiler and invalid runner or destination refused.")

if a.native_compose:
    print("Native composition: >255-byte fragment and explicit order matched the standard source and executable byte for byte.")

if a.profile:
    print("One native-workspace option passed lock authoring, replay, source assembly and executable build; missing/wrong-arch helper, policy violation and conflicting options refused.")
