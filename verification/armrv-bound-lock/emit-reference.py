# SPDX-License-Identifier: MIT
"""Pack a linked reference stub and express the target executable as Cao source."""
from pathlib import Path
import struct
import sys

base, stub, arch, expected = sys.argv[1:]
u = lambda buf, at, fmt: struct.unpack_from('<'+fmt,buf,at)
reference = Path(stub).read_bytes()
assert u(reference,24,'Q') == (0x402000,)
sh, = u(reference,40,'Q')
n, = u(reference,60,'H')
parts=[u(reference,sh+64*i,'IIQQQQIIQQ') for i in range(n)]
code, = [s for s in parts if s[1]==1 and s[2]&6==6 and s[3]==0x402000]
core=Path(base).read_bytes()
assert len(core)<8192 and u(core,24,'Q')==(0x4000b0,)
payload=bytearray(core.ljust(8192,b'\0')+reference[code[4]:code[4]+code[5]])
struct.pack_into('<Q',payload,24,0x402000)
struct.pack_into('<Q',payload,40,0)
struct.pack_into('<HHH',payload,58,0,0,0)
struct.pack_into('<QQ',payload,96,len(payload),len(payload))
out=[]
acc=0
for byte in payload:
    d=(byte-acc+128)%256-128
    p=abs(d); sign=d>=0
    a,b,c=('曹草','曹·','草·') if sign else ('操草','操·','草艹')
    out.append(a*(p//16)+b*((p%16)//10)+c*((p%16)%10)+'·艹')
    acc=byte
Path(f'source/runtime/linux-{arch}-bound-lock.cao').write_text('\n'.join(out)+'\n',encoding='utf-8')
Path(expected).write_bytes(payload)
