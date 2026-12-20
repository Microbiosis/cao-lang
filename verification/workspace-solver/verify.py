#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent exhaustive oracle for the bounded native workspace solver."""
import itertools
import random
import struct
import subprocess
import sys
from pathlib import Path

exe = Path(sys.argv[1]).resolve()
launcher = [Path(sys.argv[2]).resolve()] if len(sys.argv) > 2 else []
reference = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else None

def frame(n, roots, rows, uses=0):
    return b'CDP1' + struct.pack('<BBHH', n, len(rows), roots, uses) + b''.join(
        struct.pack('<BH', owner, sum(1 << s for s in req))
        + struct.pack('<' + 'I' * n, *(req.get(s, 0) for s in range(n)))
        for owner, req in rows)

def run(raw):
    p = subprocess.run([*launcher, exe], input=raw, capture_output=True,
                       env={'PATH': '/nonexistent'}, timeout=5)
    assert not p.stderr, p.stderr
    if reference:
        expected = subprocess.run([reference], input=raw, capture_output=True,
                                  env={'PATH':'/nonexistent'}, timeout=5)
        assert (p.returncode,p.stdout)==(expected.returncode,expected.stdout), raw
    return p.returncode, p.stdout

def oracle(n, roots, rows, uses):
    options = [[i for i, (owner, _) in enumerate(rows) if owner == s] + [255] for s in range(n)]
    answers = set()
    for chosen in itertools.product(*options):
        active = {s for s in range(n) if roots >> s & 1}
        todo = set(active)
        graph = {}
        while todo:
            s = todo.pop()
            i = chosen[s]
            if i == 255:
                break
            req = rows[i][1]
            if any(chosen[t] == 255 or not (mask >> chosen[t] & 1) for t, mask in req.items()):
                break
            graph[s] = set(req)
            todo.update(graph[s] - active)
            active.update(graph[s])
        else:
            if any(s not in active for s in range(n) if uses >> s & 1):
                continue
            if active != {s for s in range(n) if chosen[s] != 255}:
                continue
            while graph:
                leaves = {s for s, dep in graph.items() if not dep}
                if not leaves:
                    break
                graph = {s: dep - leaves for s, dep in graph.items() if s not in leaves}
            if not graph:
                answers.add(bytes(chosen))
    return answers

# alpha 2.4 needs beta >=2; root also includes gamma, which requires beta 1.
# Input candidates are already ordered by version preference.
conflict = [(0, {1: 1 << 2}), (0, {1: 1 << 3}), (1, {}), (1, {}), (2, {1: 1 << 3})]
data = frame(3, 5, conflict)
assert run(data) == (0, b'\xa7\x01\x03\x04')
assert run(frame(3, 1, conflict)) == (0, b'\xa7\x00\x02\xff')
# A high candidate creates a cycle; fallback is acyclic.
assert run(frame(2, 1, [(0, {1: 4}), (0, {}), (1, {0: 1})])) == (0, b'\xa7\x01\xff')
assert run(frame(1, 1, [(0, {0: 1})])) == (2, b'')
assert run(frame(2, 1, [(0, {}), (0, {1: 4}), (1, {})], 2)) == (0, b'\xa7\x01\x02')
assert run(frame(2, 1, [(0, {1: 0})])) == (2, b'')
assert run(frame(16, 65535, [(s, {}) for s in range(16)] * 2)) == (0, bytes([167, *range(16)]))
bad = [data[:i] for i in range(len(data))]
bad += [data+b'\0', b'BAD!'+data[4:], data[:4]+b'\0'+data[5:],
        data[:5]+b'\x21'+data[6:], data[:6]+b'\x08\0'+data[8:],
        frame(2, 1, [(0, {1: 1})]), frame(2, 1, [(2, {})])]
for raw in bad:
    assert run(raw) == (1, b''), raw
r = random.Random(990021)
yes = no = 0
for _ in range(400):
    n = r.randint(1, 5)
    owners = [s for s in range(n) for _ in range(r.randint(1, 3))]
    r.shuffle(owners)
    rows = []
    for owner in owners:
        requirements = {}
        for s in range(n):
            if r.random() < 0.26:
                requirements[s] = sum(1 << i for i, o in enumerate(owners)
                                      if o == s and r.random() < 0.65)
        rows.append((owner, requirements))
    roots = r.randint(1, (1 << n)-1)
    uses = 0 if r.random() < 0.6 else r.randint(0, (1 << n)-1)
    answers = oracle(n, roots, rows, uses)
    raw = frame(n, roots, rows, uses)
    status, out = run(raw)
    if answers:
        yes += 1
        assert status == 0 and out[:1] == b'\xa7' and out[1:] in answers, (raw, status, out, answers)
    else:
        no += 1
        assert (status, out) == (2, b''), raw
# 16 slots and two choices per slot; late cycle forces bounded exhaustion.
budget_case = [(s, {s: (1 << 30) | (1 << 31)} if s == 15 else {})
               for s in range(16) for _ in range(2)]
assert run(frame(16, 65535, budget_case)) == (3, b'')
print(f'Native solver, blank PATH: 400 exhaustive oracle frames ({yes} satisfiable, {no} unsatisfiable), '
      f'{len(bad)} malformed frames, deterministic version fallback, cycle fallback, max dimensions and budget refusal.')
