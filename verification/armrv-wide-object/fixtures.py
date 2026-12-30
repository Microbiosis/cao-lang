# SPDX-License-Identifier: MIT
"""Independent wide ELF and archive fixture construction; no linker used."""
import struct,hashlib
def h(b):return hashlib.sha256(b).hexdigest()
def members(b):
    assert b[:4]==b'CMR1';at=8;out=[]
    for _ in range(struct.unpack_from('<I',b,4)[0]):
        n=struct.unpack_from('<I',b,at)[0];at+=4;out.append(b[at:at+n]);at+=n
    assert at==len(b);return out
def pack(objs):return b'CMR1'+struct.pack('<I',len(objs))+b''.join(struct.pack('<I',len(x))+x for x in objs)
def move(obj,n):
    """Move actual sections and their table beyond the old limit, not just EOF."""
    assert obj[:7]==b'\x7fELF\x02\x01\x01' and n>=len(obj)
    gap=(n-len(obj))//64*64;sh=struct.unpack_from('<Q',obj,40)[0];ns=struct.unpack_from('<H',obj,60)[0]
    assert sh>=64 and sh+ns*64<=len(obj)
    out=bytearray(obj[:64]+bytes(gap)+obj[64:]+bytes(n-len(obj)-gap))
    struct.pack_into('<Q',out,40,sh+gap)
    for i in range(1,ns):
        at=sh+gap+64*i+24;old=struct.unpack_from('<Q',out,at)[0]
        if old>=64:struct.pack_into('<Q',out,at,old+gap)
    assert len(out)==n
    return bytes(out)
def archive(items,bsd=False):
    out=bytearray(b'!<arch>\n')
    for i,obj in enumerate(items):
        if bsd:
            name=(f'wide-member-{i}.o\0').encode();name+=bytes((-len(name))%4);field=f'#1/{len(name)}';body=name+obj
        else:field=f'm{i}.o/';body=obj
        hdr=f'{field:<16}{0:<12}{0:<6}{0:<6}{"644":<8}{len(body):<10}`\n'.encode()
        assert len(hdr)==60;out+=hdr+body
        if len(body)&1:out+=b'\n'
    return bytes(out)
