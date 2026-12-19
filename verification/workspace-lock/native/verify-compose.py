#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify CCB1 streaming independently of the Zig driver."""
import argparse
from pathlib import Path
import random
import subprocess

p = argparse.ArgumentParser()
p.add_argument('program', type=Path)
p.add_argument('--runner', type=Path)
a = p.parse_args()
cmd = ([a.runner.resolve()] if a.runner else []) + [a.program.resolve()]
def run(frame):
    r = subprocess.run(cmd, input=frame, check=True, capture_output=True,
                       env={'PATH': '/nonexistent'}, timeout=60)
    return r.stdout

rng = random.Random(348)
cases = 0
for n in (0, 1, 2, 127, 254, 255, 256, 257, 1023, 4096, 65535):
    data = rng.randbytes(n)
    for width in (17, 254, 255):
        chunks = [data[i:i+width] for i in range(0,n,width)]
        frame = b'CCB1' + b''.join(bytes([len(c)])+c for c in chunks) + b'\x00\xa5'
        assert run(frame) == data + b'\xa7'
        cases += 1
valid = b'CCB1\x03ABC\x02\x00\xff\x00\xa5'
assert run(valid) == b'ABC\x00\xff\xa7'
for i in range(len(valid)):
    assert not run(valid[:i]).endswith(b'\xa7'), i
for frame in (b'DCB1'+valid[4:], valid[:-1]+b'\x01', valid+b'\x01'):
    assert not run(frame).endswith(b'\xa7')
print(f'{cases+1} streaming comparisons (including embedded NUL and 255-byte chunk boundaries); truncated and invalid frames produce no completion receipt')
