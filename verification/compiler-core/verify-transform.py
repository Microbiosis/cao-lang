#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independently compare symbolic tape transfers at every unchanged barrier."""
import argparse
import hashlib
import json
from pathlib import Path
import re


root = Path(__file__).resolve().parents[2]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('baseline', type=Path)
p.add_argument('--receipt', type=Path, required=True)
a = p.parse_args()
# Derive primitive semantics independently from the published lowering table.
ops = {row.split('\t')[1]: row.split('\t')[2]
       for row in (root/'examples/vm/opcodes.tsv').read_text().splitlines()[1:]}
linear = {k: v for k, v in ops.items() if set(v) <= set('+-<>Z')}
assert len(linear) == 16

def parse(path):
    raw = path.read_bytes()
    tokens = re.findall(r'\S+', raw.decode())
    assert all(x in ops for x in tokens)
    groups, run = [], []
    for op in tokens:
        if op in linear:
            run.append(op)
        else:
            groups.append((run, op)); run = []
    groups.append((run, None))
    return groups, {'sha256': hashlib.sha256(raw).hexdigest(), 'source_bytes': len(raw),
                    'glyph_instructions': len(tokens), 'expanded_primitives': sum(len(ops[x]) for x in tokens)}

def get(tape, cell):
    return tape.get(cell, (cell, 0))

def put(tape, cell, val):
    if val == (cell, 0): tape.pop(cell, None)
    else: tape[cell] = val

def step(run, tape, cell):
    tape = tape.copy(); lo = hi = cell
    for op in run:
        for symbol in linear[op]:
            if symbol in '+-':
                key, delta = get(tape, cell)
                put(tape, cell, (key, (delta+(1 if symbol == '+' else -1)) % 256))
            elif symbol == 'Z': put(tape, cell, (None, 0))
            else:
                cell += 1 if symbol == '>' else -1
                lo, hi = min(lo, cell), max(hi, cell)
    return tape, cell, lo, hi

old, old_stats = parse(a.baseline)
new, new_stats = parse(root/'source/compiler.cao')
assert len(old) == len(new)
tape, cell, changed = {}, 0, 0
for i, ((old_run, old_barrier), (new_run, new_barrier)) in enumerate(zip(old,new)):
    assert old_barrier == new_barrier, i
    l, lp, llo, lhi = step(old_run, tape, cell)
    r, rp, rlo, rhi = step(new_run, tape, cell)
    assert (l, lp) == (r, rp), (i, old_run, new_run, l, r, lp, rp)
    assert llo <= rlo <= rhi <= lhi, (i, llo, lhi, rlo, rhi)
    changed += old_run != new_run
    tape, cell = l, lp
    # Only model barrier effects that can be proven from the lowering table.
    if old_barrier is None: break
    b = ops[old_barrier]
    if b in ('.','N'): pass
    elif b in ('.>','N>'): cell += 1
    elif b in ('.Z','NZ'): put(tape, cell, (None, 0))
    elif b in (',','Z,'): put(tape, cell, (('input',i), 0))
    elif b == 'Z>Z>Z<<':
        for j in range(3): put(tape, cell+j, (None, 0))
    elif b == '[->+<]':
        x, y = get(tape, cell), get(tape, cell+1)
        if x[0] is None and y[0] is None: put(tape,cell+1,(None,(x[1]+y[1])%256))
        else: tape.clear(); cell=0
        put(tape,cell,(None,0))
    else: tape.clear(); cell=0
result = {'schema': 'cao-core-tape-transfer-v1', 'baseline': old_stats, 'candidate': new_stats,
          'barriers_and_final_spans': len(old), 'changed_spans': changed,
          'same_tape_transfer_and_pointer': True, 'no_greater_pointer_excursion': True}
a.receipt.write_text(json.dumps(result,indent=2)+'\n'); print(json.dumps(result))
