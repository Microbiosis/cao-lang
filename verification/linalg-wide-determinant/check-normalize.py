# SPDX-License-Identifier: MIT
"""Check exact local REL32 normalization and reject malformed cases."""
from pathlib import Path
import struct,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'fixtures/win64-coff-provider'))
from linalg_coff import obj,normalize
raw=bytearray(obj(b'.text',b'\xe8\0\0\0\0\xc3\xc3',[(b'cao_pfn',0,1,0x20),(b'helper',6,1,0x20)],[(1,1,4)]))
symoff=struct.unpack_from('<I',raw,8)[0]
raw[symoff+18+16]=3
out=normalize(raw,b'cao_pfn')
assert out[60:67]==b'\xe8\x01\0\0\0\xc3\xc3'
assert struct.unpack_from('<H',out,52)[0]==0
rel=struct.unpack_from('<I',raw,44)[0]
for field,replacement in ((rel+8,b'\x01\0'),(rel+4,b'\x02\0\0\0'),(61,b'\x01'),(symoff+18+8,b'\x07\0\0\0'),(symoff+18+12,b'\x02\0')):
    broken=bytearray(raw);broken[field:field+len(replacement)]=replacement
    try:normalize(broken,b'cao_pfn')
    except (AssertionError,struct.error):pass
    else:raise AssertionError(field)
print('local REL32 exact, five malformed cases rejected')
