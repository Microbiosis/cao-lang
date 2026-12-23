# SPDX-License-Identifier: MIT
"""Encode a reviewed reference tool as an executable Cao byte emitter."""
from pathlib import Path
import sys

args=sys.argv[1:]
bundle=args[0]=='--bundle' if args else False
src, dst = map(Path, args[1:] if bundle else args)
code = src.read_bytes()
assert (code.startswith(b'CMR1') if bundle else code[:6] == b'\x7fELF\x02\x01') and len(code) < 65536
current = 0
lines = []
for byte in code:
    delta = (byte - current + 128) % 256 - 128
    q, r = divmod(abs(delta), 16)
    t, u = divmod(r, 10)
    p16, p10, p1 = ('曹草','曹·','草·') if delta >= 0 else ('操草','操·','草艹')
    lines.append(p16*q + p10*t + p1*u + '·艹')
    current = byte
dst.write_bytes(('\n'.join(lines) + '\n').encode())
