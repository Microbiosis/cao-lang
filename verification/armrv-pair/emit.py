# SPDX-License-Identifier: MIT
"""Encode a reviewed reference tool as an executable Cao byte emitter."""
from pathlib import Path
import sys

args=sys.argv[1:]
profile=args[0] if args and args[0] in ('--bundle','--archive') else ''
src, dst = map(Path, args[1:] if profile else args)
code = src.read_bytes()
magic={'--bundle':b'CMR1','--archive':b'!<arch>\n','':b'\x7fELF\x02\x01'}[profile]
assert code.startswith(magic) and len(code) < 65536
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
