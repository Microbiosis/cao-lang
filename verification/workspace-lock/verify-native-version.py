#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Cross-check CVR3 numerics and real caolib backtracking."""
import argparse
import itertools
import pathlib
import random
import shutil
import subprocess
import tempfile
import sys

p = argparse.ArgumentParser()
p.add_argument("checker", type=pathlib.Path)
p.add_argument("manager", type=pathlib.Path)
p.add_argument("writer", type=pathlib.Path)
p.add_argument("--runner", type=pathlib.Path)
a = p.parse_args()
runner = [a.runner.resolve()] if a.runner else []
checker = a.checker.resolve()
cli = [*runner, a.manager.resolve()]
env = {"PATH": "/nonexistent"}

def run(argv, data=None):
    return subprocess.run(argv, input=data, env=env, capture_output=True, timeout=60)

def frame(prefix, v, floor):
    left = "".join(f"{n:016x}" for n in v)
    right = "".join(f"{n:016x}" for n in floor)
    return bytes([prefix, *[int(x, 16)+1 for pair in zip(left, right) for x in pair]])

def batch(rows):
    return b"CVR3" + bytes([len(rows)]) + b"".join(rows) + b"\xa5"

def check(data, expected):
    got = run([*runner, checker], data)
    assert got.returncode == 0 and got.stdout == expected, (data, got.returncode, got.stdout)

rng = random.Random(2837)
versions = [(0,0,0),(0,0,1),(0,1,0),(0,1,1),(1,0,0),(1,1,1),
            (1,2**64-1,2**64-1),(2**64-1,0,0),(2**64-1,2**64-1,2**64-1)]
pairs = list(itertools.product(versions, repeat=2))
for _ in range(100):
    # An equal first component ensures the comparison tests later components.
    x = tuple(rng.choices([0,1,15,16,255,256,65536,(1<<64)-1], k=3))
    y = x[:1] + tuple(rng.choices([0,15,16,65536,(1<<64)-1], k=2))
    pairs.append((x,y))
queries, decisions = [], []
for x,y in pairs:
    for prefix in (1,2,3):
        queries.append(frame(prefix,x,y))
        decisions.append(0xa8 if x[:prefix] == y[:prefix] and x >= y else 0xd0)
def exact(lhs, rhs):
    assert len(lhs)<=65 and len(rhs)<=65
    return bytes([4, *[ch for pair in zip(lhs.ljust(65,b"\1"),rhs.ljust(65,b"\1")) for ch in pair]])
text_versions = [b"1.0.0", b"1.0.0+linux", b"1.0.0+windows", b"1.0.0-rc.1",
                 b"1.0.0-rc.10", b"1.0.0-rc.1+debug", b"1.0.0-rc.1+prod",
                 b"1.0.0+"+b"a"*59, b"1.0.0+"+b"a"*58+b"b"]
for x,y in itertools.product(text_versions,repeat=2):
    queries.append(exact(x,y))
    decisions.append(0xa8 if x==y else 0xd0)
# Interleave comparison types, reusing the same tape.
shuffle = list(zip(queries,decisions))
rng.shuffle(shuffle)
queries,decisions = map(list,zip(*shuffle))
for i in range(0,len(queries),64):
    check(batch(queries[i:i+64]),bytes(decisions[i:i+64])+b"\xa7")
sample = batch([frame(1,(1,0,0),(1,0,0))])
for i in range(len(sample)):
    r = run([*runner,checker], sample[:i])
    assert r.returncode == 0 and not r.stdout.endswith(b"\xa7")
for offset, value in ((4,0),(4,65),(5,0),(5,5),(6,17),(101,255),(102,0)):
    r = run([*runner,checker],sample[:offset]+bytes([value])+sample[offset+1:])
    assert r.returncode == 0 and not r.stdout.endswith(b"\xa7")
late = batch([queries[0],queries[-1]])
check(late[:-1]+b"\x00", bytes((decisions[0],decisions[-1])))
for i in range(1,66):
    raw = b"1.0.0+" + b"a"*59
    q = exact(raw,raw)
    n = min(2*i,130)
    broken = q[:n]+b"\0"+q[n+1:]
    assert not run([*runner,checker],batch([broken])).stdout.endswith(b"\xa7")
print(f"{len(queries)} decisions in 64-row batches; incomplete, malformed and late-failed frames have no completion receipt")

suffix = ["--native-version-gate", checker, "--native-lock-writer", a.writer.resolve()]
if runner:
    suffix += ["--native-lock-runner", *runner]

def invoke(*args, ok=True, needle=None):
    result = run([*cli, *args])
    assert (result.returncode == 0) == ok, (args, result.stderr)
    if needle:
        assert needle in result.stderr, (needle, result.stderr)
    return result

with tempfile.TemporaryDirectory() as tmp:
    d = pathlib.Path(tmp)
    reg = ["CAO-REGISTRY\t1"]
    rows = [
        ("alpha","2.4.0","^2.0.0"), ("alpha","2.3.0","^1.7.0"),
        ("alpha","2.9.0-rc.1","^1.7.0"), ("leaf","1.7.4",None),
        ("alpha","3.0.0-rc.1+debug","1.7.4"), ("alpha","3.0.0-rc.1+prod","1.7.4"),
        ("leaf","1.8.0",None), ("leaf","2.0.0",None),
    ]
    for i,(name,version,req) in enumerate(rows):
        pkg = d / f"pkg{i}"
        (pkg / "fragments").mkdir(parents=True)
        shutil.copyfile(pathlib.Path(__file__).resolve().parents[2] / "LICENSE",pkg/"LICENSE")
        count = 3 if version.endswith("+prod") else 2 if version.endswith("+debug") else 1
        (pkg/"fragments"/"part.cao").write_text("草·"*count+"？艹\n",encoding="utf-8")
        index = pkg/"index"
        index.write_text(f"CAO-INDEX\t1\npackage\t{name}\t{version}\nfile\tfragment\tpart\n")
        invoke("pack",pkg,index,pkg/"cao.package")
        if req:
            (pkg/"cao.deps").write_text(f"CAO-DEPS\t1\nrequire\tleaf\t{req}\n")
        reg.append(f"package\t{name}\t{version}\t{pkg.name}")
    (d/"cao.registry").write_text("\n".join(reg)+"\n")
    w = d/"workspace"
    w.write_text("CAO-WORKSPACE\t1\nrequire\talpha\t^2.1.0\nrequire\tleaf\t~1.7.0\nuse\talpha\tfragment\tpart\n")
    actual, baseline, no = d/"native", d/"baseline", d/"blocked"
    if not runner:
        wrapper = d / "counting-checker"
        trace = d / "counts"
        wrapper.write_text(f"#!{sys.executable}\n" + (
            "import subprocess, sys\n"
            "data = sys.stdin.buffer.read()\n"
            f"with open({str(trace)!r}, 'ab') as log: log.write(bytes([data[4]]))\n"
            f"r = subprocess.run([{str(checker)!r}], input=data, capture_output=True, check=True)\n"
            "sys.stdout.buffer.write(r.stdout)\n"))
        wrapper.chmod(0o700)
        instrumented = [wrapper if x==checker else x for x in suffix]
        invoke("deps-lock",d,w,actual,*instrumented)
        counts = list(trace.read_bytes())
        assert max(counts)>1
        print(f"Actual dependency lock: {sum(counts)} comparisons across {len(counts)} checker starts, batches {counts}.")
        # A trusted executable that omits the final batch receipt is rejected.
        wrapper.write_text(f"#!{sys.executable}\nimport sys\nsys.stdout.buffer.write(b'\\xa8'*sys.stdin.buffer.read()[4])\n")
        invoke("deps-lock",d,w,no,*instrumented,ok=False,needle=b"BadNativeVersionReceipt")
        assert not no.exists()
    else:
        invoke("deps-lock",d,w,actual,*suffix)
    invoke("deps-lock",d,w,baseline)
    assert actual.read_bytes()==baseline.read_bytes()
    assert b"package\talpha\t2.3.0\t" in actual.read_bytes()
    assert b"package\tleaf\t1.7.4\t" in actual.read_bytes()
    invoke("deps-check",d,w,actual,*suffix)
    invoke("deps-build",d,w,actual,d/"app.cao",*suffix)
    exe = d/"app"
    sdk = pathlib.Path(__file__).resolve().parents[2]
    invoke("deps-exe",d,w,actual,sdk,exe,*(["--runner",*runner] if runner else []),*suffix)
    finished = run([*runner,exe])
    assert finished.returncode == 0 and finished.stdout == b"1\n", finished
    print("Locked dependency range built and ran an executable under empty PATH.")
    invoke("deps-lock",d,w,no,*[d/"missing" if x==checker else x for x in suffix],ok=False)
    assert not no.exists() and not list(d.glob(".caolib-version-*"))
    exact_ws, exact_lock, exact_default = d/"exact-workspace", d/"exact-lock", d/"exact-default"
    exact_ws.write_text("CAO-WORKSPACE\t1\nrequire\talpha\t3.0.0-rc.1+prod\nuse\talpha\tfragment\tpart\n")
    invoke("deps-lock",d,exact_ws,exact_lock,*suffix)
    invoke("deps-lock",d,exact_ws,exact_default)
    assert exact_lock.read_bytes()==exact_default.read_bytes()
    assert b"package\talpha\t3.0.0-rc.1+prod\t" in exact_lock.read_bytes()
    invoke("deps-check",d,exact_ws,exact_lock,*suffix)
    exact_exe = d/"exact-app"
    invoke("deps-exe",d,exact_ws,exact_lock,sdk,exact_exe,
           *(["--runner",*runner] if runner else []),*suffix)
    exact_result = run([*runner,exact_exe])
    assert exact_result.returncode == 0 and exact_result.stdout == b"3\n", exact_result
    print("Exact prerelease + build metadata picks +prod, not +debug; exact leaf 1.7.4, app stdout 3.")
    print("Resolver backtracked 2.4.0 -> 2.3.0 and selected leaf 1.7.4; pinned lock matches Zig baseline.")
