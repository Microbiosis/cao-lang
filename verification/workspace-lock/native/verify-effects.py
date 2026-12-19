#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
import argparse
import subprocess
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('checker', type=Path)
p.add_argument('--runner', type=Path)
a = p.parse_args()
argv = ([a.runner.resolve()] if a.runner else []) + [a.checker.resolve()]
def invoke(frame, expected):
    r = subprocess.run(argv, input=frame, env={'PATH':'/nonexistent'},
                       capture_output=True, check=True, timeout=20)
    assert r.stdout == expected, (frame, r.stdout, expected)

def frame(allowed, rows):
    return b'CEP1' + bytes([allowed + 1, len(rows)+1, *[row+1 for row in rows], 0xa5])

for allowed in range(8):
    for required in range(9):
        bad = 4 if required == 8 else ((required & ~allowed) & -(required & ~allowed)).bit_length()
        invoke(frame(allowed,[required]), bytes([0xa8, int(bool(bad)), bad]))
invoke(frame(0,[]), b'\xa8\x00\x00')
invoke(frame(7,[7]*128), b'\xa8\x00\x00')
invoke(frame(1,[1]*127+[7]), b'\xa8\x80\x02')
invoke(frame(5,[1,2,8,7]), b'\xa8\x02\x02')
sample = frame(7,[7]*128)
for i in range(len(sample)):
    invoke(sample[:i], b'')
for i, x in ((0,0),(4,0),(4,9),(5,0),(5,130),(6,0),(6,10),(len(sample)-1,0)):
    invoke(sample[:i]+bytes([x])+sample[i+1:], b'')
print('72 effect combinations, maximum 128 rows, first violation, and malformed/truncated frames passed')
