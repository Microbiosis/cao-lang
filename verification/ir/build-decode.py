#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Reproduce the native Cao16 lexical decoder as a prefix decision tree.

This developer emitter reads the instruction semantics table, not a source
program. The distributed decoder is rebuilt directly from Cao16.
"""
import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
out = []
p = 0
run, x, flag, pending, byte = range(0, 15, 3)
steps = {"草·": 1, "草艹": -1, "曹·": 10, "操·": -10, "曹草": 16, "操草": -16}
deltas = {0: []}
q = deque([0])
while q:
    v = q.popleft()
    for k, n in steps.items():
        if (w := (v+n) % 256) not in deltas:
            deltas[w] = deltas[v] + [k]
            q.append(w)

def emit(*a):
    out.extend(a)

def mv(j):
    global p
    d = j-p
    for n, k in [(16, "漕·" if d > 0 else "曺·"), (8, "曹曹" if d > 0 else "操操"),
                 (1, "艹草" if d > 0 else "艹艹")]:
        emit(*([k]*(abs(d)//n)))
        d = (1 if d >= 0 else -1)*(abs(d)%n)
    p = j

def add(j, n):
    mv(j)
    emit(*deltas[n%256])

def zero(j):
    mv(j)
    emit("··")

def setv(j, n):
    zero(j)
    add(j, n)

def once(j, cb):
    mv(j)
    emit("？草", "··")
    cb()
    mv(j)
    emit("？？")

def write(data):
    # Known byte within a leaf; reuse it between each expanded primitive.
    if not data:
        return
    setv(byte, data[0])
    emit("·艹")
    for a, b in zip(data, data[1:]):
        add(byte, b-a)
        emit("·艹")

def insert(root, key, result):
    node = root
    for n in key:
        node = node.setdefault(n, {})
    assert not node
    node["leaf"] = result

trie = {}
for line in (ROOT/"examples/vm/opcodes.tsv").read_text().splitlines()[1:]:
    _, pair, lowering = line.split("\t")
    insert(trie, pair.encode(), lowering.encode())
insert(trie, "曹操".encode(), b"C")
for ws in b" \t\n\r":
    insert(trie, bytes([ws]), b"")
insert(trie, b"\xff", b"\xa8")

def traverse(node):
    if "leaf" in node:
        data = node["leaf"]
        write(data)
        if data == b"\xa8":
            zero(run)
        return
    mv(x)
    emit("·曹")
    cases = sorted(node.items())

    # Ordered comparisons share the already-read byte. The remaining
    # difference is compared without rereading or copying original bytes.
    def dispatch(i, prev=0):
        if i == len(cases):
            zero(run)
            return
        n, child = cases[i]
        add(x, prev-n)
        mv(x)
        emit("草曹")
        setv(flag, 1)
        once(x+1, lambda: zero(flag))
        setv(pending, 1)
        def yes():
            zero(pending)
            traverse(child)
        once(flag, yes)
        once(pending, lambda: dispatch(i+1,n))
    dispatch(0)

setv(run, 1)
mv(run)
emit("？草")
traverse(trie)
mv(run)
emit("？？")
Path(sys.argv[1]).write_text("\n".join(" ".join(out[i:i+24]) for i in range(0,len(out),24))+"\n")
print(len(out),"Cao instructions")
