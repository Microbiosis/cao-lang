#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Developer emitter for the pure Cao16 streaming primitive optimizer.

The emitted Cao source is the SDK rebuild input. This script is only the
readable encoding of the finite-state machine, not a runtime dependency.
Each variable owns two neighbouring scratch cells for Cao copy/negate.
"""
from pathlib import Path
from collections import deque
import sys

out = []
p = 0
run, x, flag, _unused, accepted, delta, clear, plus, minus, byte = range(0, 30, 3)
deltas = {0: []}
q = deque([0])
steps = {"草·": 1, "草艹": -1, "曹·": 10, "操·": -10, "曹草": 16, "操草": -16}
while q:
    v = q.popleft()
    for k, n in steps.items():
        if (w := (v + n) % 256) not in deltas:
            deltas[w] = deltas[v] + [k]
            q.append(w)


def emit(*a):
    out.extend(a)


def mv(j):
    global p
    d = j - p
    for n, k in [(16, "漕·" if d > 0 else "曺·"), (8, "曹曹" if d > 0 else "操操"),
                 (1, "艹草" if d > 0 else "艹艹")]:
        emit(*([k] * (abs(d) // n)))
        d = (1 if d >= 0 else -1) * (abs(d) % n)
    p = j


def add(j, n):
    mv(j)
    emit(*deltas[n % 256])


def zero(j):
    mv(j)
    emit("··")


def setv(j, n):
    zero(j)
    add(j, n)


def loop(j, cb):
    mv(j)
    emit("？草")
    cb()
    mv(j)
    emit("？？")


def once(j, cb):
    def body():
        zero(j)
        cb()
    loop(j, body)


def write(n):
    setv(byte, n)
    emit("·艹")


def output_clear(j):
    mv(j)
    emit("嘈·")


def flushed(j):
    # j holds an unsigned positive move magnitude or modular add operand.
    def body():
        write(ord("M") if j in (plus, minus) else ord("A"))
        if j == minus:
            mv(j)
            emit("糙·")
        output_clear(j)
    loop(j, body)


def scalar():
    # The suffix after the most recent Z represents the entire scalar run.
    once(clear, lambda: write(ord("Z")))
    flushed(delta)


def moves():
    # Only one direction can be pending; direction change flushes the other.
    flushed(plus)
    flushed(minus)


def flush():
    scalar()
    moves()


def eq(j, n, cb):
    # Compare a private copy at j+1; preserve j and clear the scratch.
    mv(j)
    emit("草曹")
    add(j + 1, -n)
    setv(flag, 1)
    once(j + 1, lambda: zero(flag))
    once(flag, cb)


def inc(d):
    moves()
    add(delta, d)


def clear_op():
    moves()
    zero(delta)
    setv(clear, 1)


def move(j, opp):
    scalar()
    flushed(opp)
    add(j, 1)
    eq(j, 16, lambda: flushed(j))


def barrier(n):
    flush()
    write(n)


def end():
    flush()
    write(0xA9)
    zero(run)


def iteration():
    mv(x)
    emit("·曹")  # EOF produces zero, which is not a supported primitive.
    cases = [(ord("+"), lambda: inc(1)), (ord("-"), lambda: inc(-1)),
             (ord("Z"), clear_op), (ord(">"), lambda: move(plus, minus)),
             (ord("<"), lambda: move(minus, plus))]
    cases += [(n, lambda n=n: barrier(n)) for n in b"[],.NC"]
    cases += [(0xA8, end)]
    cases.sort()

    # Ordered destructive comparison: subtract only the difference between
    # consecutive opcode values, and stop at the first match. No re-copying
    # the original input for each case. Unknown bytes stop without success.
    def dispatch(i, prev=0):
        if i == len(cases):
            zero(run)
            return
        n, cb = cases[i]
        add(x, prev - n)
        mv(x)
        emit("草曹")
        setv(flag, 1)
        once(x + 1, lambda: zero(flag))
        setv(accepted, 1)

        def yes():
            zero(accepted)
            cb()

        once(flag, yes)
        once(accepted, lambda: dispatch(i + 1, n))

    dispatch(0)


setv(run, 1)
loop(run, iteration)
Path(sys.argv[1]).write_text("\n".join(" ".join(out[i:i+24]) for i in range(0, len(out), 24)) + "\n")
print(len(out), "Cao instructions")
