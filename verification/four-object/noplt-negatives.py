# SPDX-License-Identifier: MIT
"""Mutate valid GCC -fno-plt fixtures; every variant is locked separately."""
from pathlib import Path
import struct
import sys

fixture, dest, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
data = fixture.read_bytes()
u64 = lambda off: struct.unpack_from('<Q', data, off)[0]
shoff, = struct.unpack_from('<Q', data, 40)
count, = struct.unpack_from('<H', data, 60)
sections = [struct.unpack_from('<IIQQQQIIQQ', data, shoff+64*i) for i in range(count)]
rel, = [s for s in sections if s[1] == 4 and s[5]]
text = sections[rel[7]]
records = {u64(i+8) & 0xffffffff:i for i in range(rel[4], rel[4]+rel[5],24)}
branch, address = records[41], records[42]
disp = u64(branch)
site = text[4]+disp
assert data[site-2:site+4] == (b'\xff\x15' if mode=='call' else b'\xff\x25')+b'\0'*4

def variant(name, alter):
    blob = bytearray(data)
    alter(blob)
    (dest / ('noplt-'+name+'.o')).write_bytes(blob)

variant('addend', lambda b: struct.pack_into('<q', b, branch+16, -3))
variant('opcode', lambda b:b.__setitem__(site-2,0x90))
variant('modrm', lambda b:b.__setitem__(site-1,0x35))
variant('place', lambda b:b.__setitem__(site,1))
variant('before', lambda b:struct.pack_into('<Q', b, branch,1))
variant('after', lambda b:struct.pack_into('<Q', b, branch,text[5]-3))
variant('data', lambda b:struct.pack_into('<I', b, branch+12,u64(address+8)>>32))
def overlap(b):
    struct.pack_into('<Q', b, address, disp-2)
    struct.pack_into('<I', b, address+8, 2)
variant('overlap', overlap)
