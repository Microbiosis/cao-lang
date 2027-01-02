# SPDX-License-Identifier: MIT
"""Independent COFF paths with exact variable-length names."""
import struct,sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'verification/win64-import-capacity'))
from fixtures import obj, frame, archive, imp
u32=lambda b,p:struct.unpack_from('<I',b,p)[0]
def nm(n,suffix=b'A',prefix=b'long_'):
    assert n>=len(prefix)+len(suffix)
    return prefix+b'x'*(n-len(prefix)-len(suffix))+suffix
def raw(n,rw=False):
    a=nm(n,b'A');b=nm(n,b'B')
    if rw:
        code=bytes.fromhex('8b0500000000030500000000c3')
        return obj([(b'.text',code,1,[(2,1,4),(8,2,4)]),(b'.data',struct.pack('<II',19,23),3,[])],
                   [(b'cao_pfn',0,1,0x20,2),(a,0,2,0,3),(b,4,2,0,3)])
    code=bytes.fromhex('4883ec38e80000000089442420e800000000034424204883c438c3')
    return obj([(b'.text',code+bytes.fromhex('b813000000c3b817000000c3'),1,[(5,1,4),(14,2,4)])],
               [(b'cao_pfn',0,1,0x20,2),(a,len(code),1,0x20,3),(b,len(code)+6,1,0x20,3)])
def app(*names):
    if len(names)==1:code=bytes.fromhex('4883ec28e8000000004883c428c3');rels=[(5,1,4)]
    else:code=bytes.fromhex('4883ec38e80000000089442420e800000000034424204883c438c3');rels=[(5,1,4),(14,2,4)]
    return obj([(b'.text',code,1,rels)],[(b'cao_pfn',0,1,0x20,2)]+[(x,0,0,0x20,2) for x in names]),code
def ret(s,v,kind=b'.text'):
    return obj([(kind,b'\xb8'+struct.pack('<I',v)+b'\xc3',1,[])],[(s,0,1,0x20,2)])
def grouped(n):
    a,b=nm(n,b'A'),nm(n,b'B');sa,sb=nm(n,b'A',b'.text$'),nm(n,b'B',b'.text$')
    entry,code=app(a,b)
    provider=bytearray(obj([(sb,bytes.fromhex('b817000000c3'),1,[]),(sa,bytes.fromhex('b813000000c3'),1,[])],
                           [(b,0,1,0x20,2),(a,0,2,0x20,2),(sb,0,1,0,3),(b'aux1',0,0,0,3),
                            (sa,0,2,0,3),(b'aux2',0,0,0,3)]))
    so=u32(provider,8)
    for row,section in ((2,1),(4,2)):
        provider[so+18*row+17]=1
        provider[so+18*(row+1):so+18*(row+2)]=struct.pack('<IHHIHBBH',6,0,0,0,section,0,0,0)
    return entry,bytes(provider),code
def comdat(key,section,value=42,target=None):
    raw=b'\xb8'+struct.pack('<I',value)+b'\xc3' if target is None else b'\xe9'+bytes(4)
    rel=[] if target is None else [(1,3,4)]
    rows=[(key,0,1,0x20,2),(section,0,1,0,3),(b'aux',0,0,0,3)]
    if target is not None:rows.append((target,0,0,0x20,2))
    b=bytearray(obj([(section,raw,1,rel)],rows));so=u32(b,8)
    struct.pack_into('<I',b,56,u32(b,56)|0x1000)
    b[so+18+17]=1;b[so+36:so+54]=struct.pack('<IHHIHBBH',len(raw),len(rel),0,0,1,4,0,0)
    return bytes(b)
def recursive(n):
    a,b=nm(n,b'A'),nm(n,b'B')
    entry,_=app(a)
    wrapper=obj([(b'.text',bytes.fromhex('e900000000'),1,[(1,1,4)])],[(a,0,1,0x20,2),(b,0,0,0x20,2)])
    return entry,wrapper,ret(b,42)
def many(n,width):
    names=[nm(width,f'{i:08d}'.encode()) for i in range(n)]
    return obj([(b'.text',bytes.fromhex('b82a000000c3'),1,[])],
               [(b'cao_pfn',0,1,0x20,2)]+[(x,0,1,0,3) for x in names])
