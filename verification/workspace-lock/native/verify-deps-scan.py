#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise pure Cao CDS1 dependency row framing on each runtime."""
import argparse
from pathlib import Path
import random
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument("scanner", type=Path)
parser.add_argument("--runner", type=Path)
args = parser.parse_args()
command = ([args.runner.resolve()] if args.runner else []) + [args.scanner.resolve()]

def run(frame):
    return subprocess.run(command, input=frame, timeout=30, capture_output=True,
                          check=True, env={"PATH": "/nonexistent"}).stdout

def encode(version, rows):
    return b"CDS1CAO-DEPS\t" + bytes([48+version]) + b"\n" + b"".join(
        b"\t".join(row)+b"\n" for row in rows) + b"\xff\xa5"

rng = random.Random(419)
cases = 0
for version in (1,2):
    for count in (0,1,2,7,48,128):
        rows = []
        for i in range(count):
            raw = str(rng.randrange(10000)).encode()
            if version == 1 or i % 2 == 0:
                rows.append((b"require",b"pkg-"+raw,b"^4.2."+raw))
            else:
                rows.append((b"effect",b"fragment",b"name-"+raw,b"read,write"))
        expected = b"".join((b"\x01" if row[0] == b"require" else b"\x02") +
                            b"\x00".join(row[1:])+b"\x00" for row in rows) + b"\xa7"
        assert run(encode(version,rows)) == expected
        cases += 1

fixture = encode(2,[(b"require",b"x",b"1.0.0"),
                    (b"effect",b"tool",b"runner",b"pure")])
for n in range(len(fixture)):
    assert not run(fixture[:n]).endswith(b"\xa7"), n
for invalid in [
        encode(1,[(b"effect",b"tool",b"x",b"pure")]),
        encode(2,[(b"require",b"x",b"1",b"extra")]),
        encode(2,[(b"require",b"x")]),
        encode(2,[(b"effect",b"tool",b"",b"pure")]),
        encode(2,[(b"effects",b"tool",b"x",b"pure")]),
        encode(2,[(b"unknown",)]),
        encode(2,[(b"require",b"x\x00",b"1")]),
        fixture.replace(b"\n\xff",b"\xff"),
        fixture[:-1]+b"\x00", fixture+b"\x01",
]:
    assert not run(invalid).endswith(b"\xa7"), invalid
print(f"{cases} oracle cases through 128 rows; {len(fixture)} truncations and 10 malformed requests rejected.")
