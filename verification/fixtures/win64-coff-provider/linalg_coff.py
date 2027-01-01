# SPDX-License-Identifier: MIT
"""Deterministic bounded COFF author and reference normalization."""
import struct
def obj(section, data, symbols, rels=()):
    # Single nonempty .text/.rdata; normalized section, relocations, symbols.
    strings=bytearray(4);rows=[]
    for name,val,sec,typ in symbols:
        if len(name)>8:
            field=struct.pack('<II',0,len(strings));strings+=name+b'\0'
        else:field=struct.pack('<8s',name)
        rows.append(field+struct.pack('<IhHBB',val,sec,typ,2,0))
    # canonical parser requires a trailing NUL, including short-name-only objects
    if len(strings)==4:strings.append(0)
    struct.pack_into('<I',strings,0,len(strings))
    r=b''.join(struct.pack('<IIH',*x) for x in rels)
    roff=60+len(data);symoff=roff+len(r)
    flags=0x60000020 if section==b'.text' else 0x40000040
    return (struct.pack('<HHIIIHH',0x8664,1,0,symoff,len(rows),0,0)
      +struct.pack('<8sIIIIIIHHI',section,0,0,len(data),60,roff if r else 0,0,len(rels),0,flags|(3<<20))
      +data+r+b''.join(rows)+strings)
def normalize(raw,entry,imports=()):
    machine,count,_,symoff,nrows,optional,flags=struct.unpack_from('<HHIIIHH',raw)
    assert machine==0x8664 and optional==flags==0
    st=raw[symoff+18*nrows:];assert len(st)==struct.unpack_from('<I',st)[0]
    text=None
    for i in range(count):
        name,_,_,size,offset,rel,_,nrel,_,flag=struct.unpack_from('<8sIIIIIIHHI',raw,20+40*i)
        name=name.rstrip(b'\0')
        if name==b'.text':assert text is None;text=(i+1,raw[offset:offset+size],rel,nrel)
        else:assert size==0 and nrel==0,(name,size,nrel)
    assert text
    sect,code,off,cnt=text;code=bytearray(code);indices={};locals_={};i=0
    while i<nrows:
        field,val,sec,typ,cls,aux=struct.unpack_from('<8sIhHBB',raw,symoff+18*i)
        name=st[struct.unpack_from('<I',field,4)[0]:].split(b'\0',1)[0] if field[:4]==b'\0'*4 else field.rstrip(b'\0')
        if cls==2:
            assert aux==0 and val==0
            if name==entry:assert sec==sect and typ==0x20
            else:assert name in imports and sec==0
            indices[i]=(name,val,1 if sec else 0,typ)
        elif cls==3 and sec==sect and typ==0x20 and aux==0:
            assert val<len(code);locals_[i]=val
        i+=1+aux
    syms=[(entry,0,1,0x20)]+[(name,0,0,0 if name==b'test_vectors' else 0x20) for name in imports]
    assert set(x[0] for x in indices.values())==set(x[0] for x in syms)
    rels=[]
    for i in range(cnt):
        site,row,typ=struct.unpack_from('<IIH',raw,off+i*10)
        assert typ==4 and site+4<=len(code) and code[site:site+4]==b'\0'*4
        if row in locals_:
            # Same-section static function: its displacement is invariant
            # under final section placement; resolve only this exact REL32.
            struct.pack_into('<i',code,site,locals_[row]-site-4)
        else:
            assert row in indices
            rels.append((site,next(j for j,s in enumerate(syms) if s[0]==indices[row][0]),typ))
    assert len(rels)==len(imports)
    return obj(b'.text',bytes(code),syms,rels)
def frame(*objs):return b'CMX1'+struct.pack('<I',len(objs))+b''.join(struct.pack('<I',len(x))+x for x in objs)

def emitter(raw):
    current=0;lines=[]
    for byte in raw:
        delta=(byte-current+128)%256-128
        q,r=divmod(abs(delta),16);t,u=divmod(r,10)
        ops=('曹草','曹·','草·') if delta>=0 else ('操草','操·','草艹')
        lines.append(ops[0]*q+ops[1]*t+ops[2]*u+'·艹');current=byte
    return ('\n'.join(lines)+'\n').encode()
