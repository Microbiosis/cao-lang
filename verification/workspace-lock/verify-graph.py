#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
import argparse
from pathlib import Path
import random
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser()
p.add_argument("graph", type=Path)
p.add_argument("manager", type=Path)
p.add_argument("writer", type=Path)
p.add_argument("version", type=Path)
p.add_argument("--runner", type=Path)
a = p.parse_args()
runner = [a.runner.resolve()] if a.runner else []
graph = a.graph.resolve()
cli = [*runner, a.manager.resolve()]
env = {"PATH": "/nonexistent"}

def run(cmd, data=None):
    return subprocess.run(cmd, input=data, capture_output=True, env=env, timeout=45)

N=48
def encode(edges):
    n = len(edges)
    return b"CDG2" + bytes(1 + int(i<n and j<n and edges[i][j])
                           for i in range(N) for j in range(N)) + b"\xa5"

def survivors(edges):
    live = set(range(len(edges)))
    while True:
        pending = {i for i in live if any(edges[i][j] for j in live)}
        if pending == live:
            return bytes(2 if i in live else 1 for i in range(N)) + b"\xa7"
        live = pending

rng = random.Random(184)
cases=0
for n in (1,2,3,4,10,24,48):
    cases_in = []
    for density in (3, 11, 32):
        for _ in range(4):
            cases_in.append([[rng.randrange(density)==0 for _ in range(n)] for _ in range(n)])
    chain = [[j==i+1 for j in range(n)] for i in range(n)]
    cases_in.extend([chain, [list(row) for row in zip(*chain)]])
    ring = [row.copy() for row in chain]
    ring[-1][0] = True
    cases_in.append(ring)
    for edges in cases_in:
        r = run([*runner,graph],encode(edges))
        assert (r.returncode,r.stdout)==(0,survivors(edges)),r
        cases+=1
data=encode([[False]*N for _ in range(N)])
for i in list(range(12)) + [N, N*N//2, len(data)-1,len(data)-2]:
    r=run([*runner,graph],data[:i])
    assert r.returncode==0 and not r.stdout
for offset,byte in ((0,0),(3,49),(5,3),(6,0),(N*N+3,255),(N*N+4,1)):
    r=run([*runner,graph],data[:offset]+bytes([byte])+data[offset+1:])
    assert r.returncode==0 and not r.stdout
print(f"{cases} full fixed-point oracle comparisons through 48 nodes; malformed and incomplete frames rejected")
suffix=["--native-graph-gate",graph,"--native-version-gate",a.version.resolve(),
        "--native-lock-writer",a.writer.resolve()]
if runner:
    suffix+=["--native-lock-runner",*runner]

def invoke(*args, ok=True, expected=None):
    r=run([*cli,*args])
    assert (r.returncode==0)==ok,(args,r.stderr)
    if expected:
        assert expected in r.stderr,r.stderr
    return r

with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp)
    sdk=Path(__file__).resolve().parents[2]
    reg=["CAO-REGISTRY\t1"]
    packages=[("alpha","2.4.0","leaf","^1.0.0",2),("alpha","2.3.0","base","1.0.0",1),
              ("leaf","1.0.0","alpha","^2.0.0",0),("base","1.0.0",None,None,0)]
    for i,(name,ver,dep,require,count) in enumerate(packages):
        pkg=d/f"pkg{i}"
        (pkg/"fragments").mkdir(parents=True)
        shutil.copyfile(sdk/"LICENSE",pkg/"LICENSE")
        (pkg/"fragments"/"part.cao").write_text("草·"*count+"？艹\n",encoding="utf-8")
        src=pkg/"index"
        src.write_text(f"CAO-INDEX\t1\npackage\t{name}\t{ver}\nfile\tfragment\tpart\n")
        invoke("pack",pkg,src,pkg/"cao.package")
        if dep:
            (pkg/"cao.deps").write_text(f"CAO-DEPS\t1\nrequire\t{dep}\t{require}\n")
        reg.append(f"package\t{name}\t{ver}\t{pkg.name}")
    (d/"cao.registry").write_text("\n".join(reg)+"\n")
    w,lock,old,app,blocked=(d/n for n in ("workspace","lock","old","app","blocked"))
    template="CAO-WORKSPACE\t1\nrequire\talpha\t{}\nuse\talpha\tfragment\tpart\n"
    w.write_text(template.format("^2.0.0"))
    invoke("deps-lock",d,w,lock,*suffix)
    invoke("deps-lock",d,w,old)
    assert b"package\talpha\t2.3.0\t" in lock.read_bytes() and lock.read_bytes()==old.read_bytes()
    invoke("deps-exe",d,w,lock,sdk,app,*(["--runner",*runner] if runner else []),*suffix)
    assert run([*runner,app]).stdout==b"1\n"
    if not runner:
        fake=d/"bad-helper"
        fake.write_text("#!/bin/sh\nprintf '\\003\\003'\n")
        fake.chmod(0o700)
        invoke("deps-lock",d,w,blocked,*[fake if x==graph else x for x in suffix],ok=False,expected=b"BadNativeGraphReceipt")
        assert not blocked.exists()
    w.write_text(template.format("2.4.0"))
    invoke("deps-lock",d,w,blocked,*suffix,ok=False,expected=b"DependencyCycle")
    assert not blocked.exists() and not list(d.glob(".caolib-graph-*"))
print("Native peel rejected a cyclic highest version, selected the acyclic alternative, and ran its app; forced cycle left no lock.")
