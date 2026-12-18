# SPDX-License-Identifier: MIT
"""Build-time reference for the one-import Cao dynamic ELF emitter."""
import struct
from pathlib import Path
import sys

base=0x400000
image=bytearray(0x2100)
def put(offset, fmt, *values):
    struct.pack_into('<'+fmt,image,offset,*values)

def ph(i, typ, flags, offset, size, align):
    put(64+i*56,'II6Q',typ,flags,offset,base+offset,base+offset,size,size,align)

interp=b'/lib64/ld-linux-x86-64.so.2\0'
names=bytes(129)
image[:16]=b'\x7fELF\x02\x01\x01'+bytes(9)
put(16,'HHIQQQI6H',2,62,1,base+0x1000,64,0,0,64,56,7,0,0,0)
ph(0,6,4,64,7*56,8) # PT_PHDR
ph(1,3,4,0x200,len(interp),1)
ph(2,1,4,0,0x400,4096)
ph(3,1,5,0x1000,16,4096)
ph(4,1,6,0x2000,0x100,4096)
ph(5,2,6,0x2000,160,8)
put(64+6*56,'II6Q',0x6474e551,6,0,0,0,0,0,16)
image[0x200:0x200+len(interp)]=interp
image[0x220:0x220+len(names)]=names
# SysV hash: one bucket, two symbols; undef plus imported function.
put(0x2d0,'5I',1,2,1,0,0)
put(0x318,'IBBHQQ',65,0x12,0,0,0,0)
put(0x340,'QQq',base+0x20c0,(1<<32)|6,0) # R_X86_64_GLOB_DAT
tags=[(1,1),(5,base+0x220),(10,len(names)),(6,base+0x300),
      (11,24),(4,base+0x2d0),(7,base+0x340),(8,24),(9,24),
      (0,0)]
# Include final DT_NULL in PT_DYNAMIC.
ph(5,2,6,0x2000,len(tags)*16,8)
for i,(tag,val) in enumerate(tags):
    put(0x2000+i*16,'QQ',tag,val)
# call *GOT(%rip); exit(return_value)
image[0x1000:0x1010]=bytes.fromhex('ff15ba10000089c7b83c0000000f05cc')
Path(sys.argv[1]).write_bytes(image)
