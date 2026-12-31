#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
import argparse
from pathlib import Path
import random
import struct
import time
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
    return subprocess.run(cmd, input=data, capture_output=True, env=env, timeout=600)

def raw_frame(rows, peeled):
    return b"CDG3" + struct.pack(">II", len(rows), peeled) + b"".join(
        b"\x01" + b"".join(b"\x02" + struct.pack(">I", j) for j in row) + b"\x03"
        for row in rows) + b"\xa5"

def oracle(rows):
    # Independent simultaneous leaf removal, not the manager's reverse index.
    live = set(range(len(rows)))
    order = []
    while True:
        pending = {i for i in live if any(j in live for j in rows[i])}
        order.extend(sorted(live - pending))
        if pending == live:
            break
        live = pending
    peeled = len(order)
    order.extend(sorted(live))
    ranks = {i: rank for rank, i in enumerate(order)}
    return [[ranks[j] for j in rows[i]] for i in order], peeled

def encode(rows):
    reordered, peeled = oracle(rows)
    return raw_frame(reordered, peeled), bytes((1 if peeled == len(rows) else 2, 0xa7))

rng = random.Random(184)
cases=0
for n in (1,2,3,4,10,24,48,49,128):
    cases_in = []
    for density in (3, 11, 32):
        for _ in range(4):
            cases_in.append([[j for j in range(n) if rng.randrange(density)==0] for _ in range(n)])
    chain = [[i+1] if i+1<n else [] for i in range(n)]
    cases_in.extend([chain, [[i-1] if i else [] for i in range(n)]])
    ring = [row.copy() for row in chain]
    ring[-1] = [0]
    cases_in.append(ring)
    for rows in cases_in:
        data, want = encode(rows)
        r = run([*runner,graph],data)
        assert (r.returncode,r.stdout)==(0,want),r
        cases+=1
large=[]
for n in (256,1024,4096):
    rows = [[j for j in (i-1,i-5,i-17,i-31) if j>=0] for i in range(n)]
    for cycle in (False,True):
        if cycle: rows[0]=[0]
        data,want=encode(rows)
        start=time.monotonic()
        r=run([*runner,graph],data)
        assert (r.returncode,r.stdout)==(0,want),r
        large.append((n,sum(map(len,rows)),len(data),cycle,round(time.monotonic()-start,3)))
        print(large[-1],flush=True)
# Independent exhaustive graph/partition/order checks for three vertices.
# All 512 graphs; every candidate cut on one randomized permutation per graph.
for mask in range(512):
    rows=[[j for j in range(3) if mask & (1<<(i*3+j))] for i in range(3)]
    order=list(range(3));rng.shuffle(order)
    rank={i:j for j,i in enumerate(order)}
    rankrows=[[rank[j] for j in rows[i]] for i in order]
    expected_peel=oracle(rows)[1]
    for peeled in range(4):
        valid=all(all(j<i for j in row) if i<peeled else any(j>=peeled for j in row)
                  for i,row in enumerate(rankrows))
        if valid: assert peeled==expected_peel
        # Full 2048-process check only on x64; QEMU cases tested above/below.
        if not runner:
            r=run([graph],raw_frame(rankrows,peeled))
            assert r.returncode==0 and r.stdout==(bytes((1 if peeled==3 else 2,0xa7)) if valid else b""),r
data=raw_frame([[],[0],[0,1]],3)
bad=[data[:i] for i in range(len(data))]
bad += [data[:offset]+bytes([byte])+data[offset+1:] for offset,byte in
        ((0,0),(3,50),(7,0),(11,4),(12,4),(13,2),(15,4),(20,4),(len(data)-1,0))]
# Explicit false certificates: wrong order, false residual, false DAG, invalid rank.
bad += [raw_frame([[1],[]],2),raw_frame([[0]],1),raw_frame([[]],0),
        raw_frame([[],[0]],1),raw_frame([[],[2]],2),raw_frame([[0xffffffff]],0),
        raw_frame([],0), data+b"x", b"CDG2"+bytes([1])*2304+b"\xa5"]
for frame in bad:
    r=run([*runner,graph],frame)
    assert r.returncode==0 and not r.stdout,(frame.hex(),r.stdout.hex())
print(f"{cases} oracle comparisons, {len(large)} large sparse graphs, {len(bad)} malformed/false proofs rejected; exhaustive small partitions: {not runner}",flush=True)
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
print("Native graph certificate rejected a cyclic highest version, selected the acyclic alternative, and ran its app; forced cycle left no lock.")
