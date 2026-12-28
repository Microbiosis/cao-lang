#!/usr/bin/env python3
"""Check bounded move encoding independently and compare actual emitted programs."""
import argparse
import ast
import hashlib
import json
from collections import deque
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("baseline", type=Path)
p.add_argument("--receipt", type=Path, required=True)
a = p.parse_args()
assert __debug__
root = Path(__file__).resolve().parents[2]
generator = root / "verification/ir/build-source-ir.py"
source = root / "source/tools/native-source-plan.cao"
old_source = a.baseline / "source/tools/native-source-plan.cao"
move = {"漕·": 16, "曹曹": 8, "艹草": 1, "曺·": -16, "操操": -8, "艹艹": -1}
size = 128

# Load only the actual generator's move functions, not its IO or code generation.
tree = ast.parse(generator.read_text())
names = {"monotone_move", "shortest_moves"}
body = [s for s in tree.body if
        (isinstance(s, ast.FunctionDef) and s.name in names) or
        (isinstance(s, ast.Assign) and any(isinstance(t, ast.Name) and
                                         t.id == "move_ops" for t in s.targets))]
assert len(body) == 3
ns = {"deque": deque}
exec(compile(ast.Module(body=body, type_ignores=[]), str(generator), "exec"), ns)
paths = ns["shortest_moves"](size)

# Independent all-pairs distances using Floyd-Warshall, rather than the
# generator's breadth-first search. Each legal unit instruction is one edge.
dist = [[0 if i == j else 1 if abs(i-j) in (1, 8, 16) else size+1
         for j in range(size)] for i in range(size)]
for k in range(size):
    for i in range(size):
        for j in range(size):
            dist[i][j] = min(dist[i][j], dist[i][k] + dist[k][j])

improved = total_old = total_new = 0
for i in range(size):
    for j in range(size):
        q = i
        path = paths[i][j]
        for op in path:
            q += move[op]
            assert 0 <= q < size, (i, j, path, q)
        assert q == j and len(path) == dist[i][j], (i, j, path)
        old = ns["monotone_move"](i, j)
        assert len(path) <= len(old)
        if len(old) == len(path):
            assert old == path
        else:
            improved += 1
        total_old += len(old)
        total_new += len(path)

def normalized(path):
    # Each move-only group has the same start/end as its old counterpart;
    # all non-move control instructions (including loop markers) must match.
    # Check transient bounds for the actual emitted instructions too.
    pos, movement, groups = 0, 0, []
    low = high = 0
    tokens = path.read_text().split()
    for op in tokens:
        if op in move:
            pos += move[op]
            assert 0 <= pos < size, (path, op, pos)
            low = min(low, pos)
            high = max(high, pos)
            movement += 1
        else:
            groups.append((pos, op))
    groups.append((pos, None))
    return groups, {"instructions": len(tokens), "moves": movement,
                    "source_bytes": path.stat().st_size,
                    "lowest_cell": low, "highest_cell": high,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

before, before_stats = normalized(old_source)
after, after_stats = normalized(source)
assert before == after
assert after_stats["moves"] < before_stats["moves"]
assert after_stats["instructions"] < before_stats["instructions"]
result = {"schema": "cao-plan-bounded-moves-v1", "tape_cells": size,
          "ordered_pairs": size**2, "strictly_improved_pairs": improved,
          "sum_prior_route_lengths": total_old, "sum_candidate_route_lengths": total_new,
          "identical_non_move_operations_and_positions": len(after)-1,
          "prior": before_stats, "candidate": after_stats}
a.receipt.write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
