# SPDX-License-Identifier: MIT
"""Construct independently lockable rejection fixtures from the test object."""
from pathlib import Path
import struct
import sys

original = Path(sys.argv[1]).read_bytes()
dest = Path(sys.argv[2])
shoff = struct.unpack_from('<Q', original, 40)[0]
shnum = struct.unpack_from('<H', original, 60)[0]
secs = [struct.unpack_from('<IIQQQQIIQQ', original, shoff+64*i) for i in range(shnum)]
relas = [s for s in secs if s[1] == 4 and s[5]]
assert len(relas) == 1
rela = relas[0]
text = secs[rela[7]]
records = {struct.unpack_from('<Q', original, i+8)[0] & 0xffffffff: i
           for i in range(rela[4], rela[4]+rela[5], 24)}
at, other = records[42], records[4]
disp = struct.unpack_from('<Q', original, at)[0]
code = text[4] + disp
assert original[code-2] == 0x8b

def variant(name, alter):
    b = bytearray(original)
    alter(b)
    (dest / (name + '.o')).write_bytes(b)

variant('pic-addend', lambda b: struct.pack_into('<q', b, at+16, -3))
variant('pic-opcode', lambda b: b.__setitem__(code-2, 0x8d))
variant('pic-rex', lambda b: b.__setitem__(code-3, 0x40))
variant('pic-modrm', lambda b: b.__setitem__(code-1, 0x04))
variant('pic-displacement', lambda b: b.__setitem__(code, 1))
variant('pic-before-section', lambda b: struct.pack_into('<Q', b, at, 2))
def overlap(b):
    struct.pack_into('<Q', b, other, disp-2)
    struct.pack_into('<I', b, other+8, 2)
variant('pic-overlap', overlap)
