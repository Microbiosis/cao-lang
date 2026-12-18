# SPDX-License-Identifier: MIT
"""Generate negative fixtures for the repository's own bounded ELF parser."""
from pathlib import Path
import struct
import sys

src, out = map(Path, sys.argv[1:])
obj = src.read_bytes()
shoff = struct.unpack_from('<Q', obj, 40)[0]
nsec = struct.unpack_from('<H', obj, 60)[0]
rows = [struct.unpack_from('<IIQQQQIIQQ', obj, shoff + i * 64) for i in range(nsec)]
ro = next(i for i, row in enumerate(rows) if row[1:3] == (1, 2) and row[5])
text = next(i for i, row in enumerate(rows) if row[1:3] == (1, 6) and row[5])
rel = next(i for i, row in enumerate(rows) if row[1] == 4 and row[7] == ro)
first = rows[rel][4]
assert rows[rel][5] == 48
assert struct.unpack_from('<I', obj, first + 8)[0] == 2
assert struct.unpack_from('<I', obj, first + 32)[0] == 24

def variant(name, at, fmt, value):
    copy = bytearray(obj)
    struct.pack_into('<' + fmt, copy, at, value)
    (out / (name + '.o')).write_bytes(copy)

variant('outside', first + 24, 'Q', rows[ro][5] - 4)
variant('overlap', first + 24, 'Q', 2)
variant('branch', first + 8, 'I', 4)
variant('bad-link', shoff + rel * 64 + 40, 'I', ro)
variant('wrong-place', shoff + rel * 64 + 44, 'I', 0)
variant('duplicate', shoff + rel * 64 + 44, 'I', text)
variant('missing', first + 12, 'I', 0)
variant('pc64-range', first + 40, 'q', -(1 << 63))
