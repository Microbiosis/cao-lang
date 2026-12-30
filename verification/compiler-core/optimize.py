#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Optimize straight-line byte-tape operations in the self-host compiler.

Developer-only source transform. Every edit is within an arithmetic/reset or
pointer-movement run. Facts are conservative across control flow and I/O;
no compiler instruction, target ABI, or external runtime dependency is added.
"""
import argparse
from collections import Counter
from heapq import heappop, heappush
from pathlib import Path
import re

ARITH = {'草·': 1, '草艹': -1, '曹·': 10, '操·': -10, '曹草': 16, '操草': -16}
MOVE = {'艹草': 1, '艹艹': -1, '曹曹': 8, '操操': -8, '漕·': 16, '曺·': -16}
RESET = {'··': 0, '曹？': 255, '操？': 1}


def expanded_cost(ops, weights):
    # The fixed self-host image is limited by expanded primitives, not glyphs.
    return (sum(abs(weights[o]) if o in weights else (1 if o == '··' else 2)
                for o in ops), len(ops), sum(len(o.encode()) for o in ops))


def cost(ops, weights):
    # Native lowering folds additive runs, but a reset is still a separate
    # operation. Minimize actual folded operations before primitive count.
    if weights is ARITH:
        last = -1
        for i,o in enumerate(ops):
            if o in RESET: last=i
        if last >= 0:
            value = (RESET[ops[last]]+sum(ARITH[o] for o in ops[last+1:])) % 256
            folded = 1 + (value != 0)
        else:
            folded = int(sum(ARITH[o] for o in ops)%256 != 0)
    else:
        folded = 0; run = 0; direction = 0
        for o in ops:
            d = weights[o]; sign = 1 if d>0 else -1
            if sign != direction:
                folded += (run+15)//16; run=0; direction=sign
            run += abs(d)
        folded += (run+15)//16
    return (folded,)+expanded_cost(ops, weights)


def delta_paths():
    best = {0: ((0, 0, 0), ())}
    queue = [((0, 0, 0), (), 0)]
    while queue:
        c, p, x = heappop(queue)
        if best[x] != (c, p):
            continue
        for op, n in ARITH.items():
            y = (x+n) % 256
            r = p+(op,)
            cr = expanded_cost(r, ARITH)
            if y not in best or (cr, r) < best[y]:
                best[y] = (cr, r)
                heappush(queue, (cr, r, y))
    assert len(best) == 256
    return {k: p for k, (c, p) in best.items()}


def optimize(source):
    matches = list(re.finditer(r'\S+', source))
    tokens = [m.group() for m in matches]
    delta = delta_paths()
    known = {v: min(((op,)+delta[(v-n) % 256] for op, n in RESET.items()),
                    key=lambda p: cost(p, ARITH)) for v in range(256)}
    stats = Counter()
    replacements, facts = [], {}
    i = cell = 0
    while i < len(tokens):
        op = tokens[i]
        d = ARITH if op in ARITH or op in RESET else MOVE if op in MOVE else None
        if d is None:
            # These effects are explicit in CAO16. All other operations,
            # including both loop markers, conservatively forget the tape.
            if op in ('·艹', '？艹'):
                pass
            elif op in ('·操', '？操'):
                cell += 1
            elif op in ('嘈·', '？曹'):
                facts[cell] = 0
            elif op in ('·草', '·曹'):
                facts.pop(cell, None)
            elif op == '螬·':
                for k in range(3):
                    facts[cell+k] = 0
            elif op == '艹曹':
                if cell in facts and cell+1 in facts:
                    facts[cell+1] = (facts[cell]+facts[cell+1]) % 256
                else:
                    facts.pop(cell+1, None)
                facts[cell] = 0
            else:
                facts.clear()
                cell = 0
            i += 1
            continue
        j, v, last_reset = i, 0, False
        while j < len(tokens) and (tokens[j] in d or d is ARITH and tokens[j] in RESET):
            if tokens[j] in RESET:
                last_reset, v = True, RESET[tokens[j]]
            else:
                v += d[tokens[j]]
            j += 1
        if d is ARITH:
            if last_reset:
                end = v % 256
                p = min((known[end], delta[(end-facts[cell]) % 256]), key=lambda pp: cost(pp, ARITH)) if cell in facts else known[end]
            elif cell in facts:
                end = (facts[cell]+v) % 256
                p = min((known[end], delta[v % 256]), key=lambda pp: cost(pp, ARITH))
            else:
                end, p = None, delta[v % 256]
            if end is not None:
                facts[cell] = end
        else:
            # The monotone route remains within the previous movement range.
            p = []
            r = abs(v)
            for n, o in ((16, '漕·' if v >= 0 else '曺·'),
                         (8, '曹曹' if v >= 0 else '操操'),
                         (1, '艹草' if v >= 0 else '艹艹')):
                k, r = divmod(r, n)
                p.extend([o]*k)
            p = tuple(p)
            cell += v
        old = tokens[i:j]
        c, nc = cost(old, d), cost(p, d)
        if nc < c:
            replacements.append((matches[i].start(), matches[j-1].end(), ' '.join(p)))
            stats['arith' if d is ARITH else 'move'] += c[1]-nc[1]
            stats['folded_delta'] += c[0]-nc[0]
            stats['glyph_delta'] += len(old)-len(p)
            stats['runs'] += 1
        i = j
    for start, end, new in reversed(replacements):
        source = source[:start]+new+source[end:]
    return "\n".join(line.rstrip() for line in source.splitlines())+"\n", stats


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result, stats = optimize(args.source.read_text())
    args.output.write_text(result)
    print(dict(stats))
