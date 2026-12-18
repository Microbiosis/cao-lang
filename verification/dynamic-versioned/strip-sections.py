# SPDX-License-Identifier: MIT
"""Remove the ELF64 section table's header references, keeping PT_LOAD bytes."""
from pathlib import Path
import struct
import sys

for path in map(Path, sys.argv[1:]):
    b = bytearray(path.read_bytes())
    assert b[:7] == b'\x7fELF\x02\x01\x01'
    assert struct.unpack_from('<H', b, 16)[0] == 3
    struct.pack_into('<Q', b, 40, 0)
    struct.pack_into('<HHH', b, 58, 0, 0, 0)
    path.write_bytes(b)
