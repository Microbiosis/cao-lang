# SPDX-License-Identifier: MIT
"""Generate independent ordinary AMD64 COFF and short-import packets."""
import struct
def obj(sections,rows):
    # sections: (name, data, align, [(site, symbol, type)])
    count=len(sections); off=20+40*count
    data=[]; reloc=[]; headers=[]; table=bytearray(4)
    for name,raw,align,rels in sections:
        base=name.split(b'$',1)[0]
        if base==b'.bss':
            assert isinstance(raw,int) and not rels
            size,rawptr=raw,0;raw=b''
        else:size,rawptr=len(raw),off
        flags={b'.text':0x60000020,b'.rdata':0x40000040,b'.data':0xc0000040,b'.bss':0xc0000080}[base]
        if len(name)>8:
            field=('/'+str(len(table))).encode();table+=name+b'\0'
        else:field=name
        data.append(raw);headers.append([field,0,0,size,rawptr,0,0,len(rels),0,flags|(align<<20)])
        off+=len(raw);reloc.append(b''.join(struct.pack('<IIH',*r) for r in rels))
    for h,r in zip(headers,reloc):
        h[5]=off if r else 0;off+=len(r)
    sym=[]
    for name,value,section,typ,cls in rows:
        if len(name)>8:
            field=struct.pack('<II',0,len(table));table+=name+b'\0'
        else:field=struct.pack('<8s',name)
        sym.append(field+struct.pack('<IhHBB',value,section,typ,cls,0))
    struct.pack_into('<I',table,0,len(table))
    return struct.pack('<HHIIIHH',0x8664,count,0,off,len(rows),0,0)+b''.join(struct.pack('<8sIIIIIIHHI',*h) for h in headers)+b''.join(data)+b''.join(reloc)+b''.join(sym)+table
def frame(*objects):
    return b'CMX1'+struct.pack('<I',len(objects))+b''.join(struct.pack('<I',len(x))+x for x in objects)
def imp(name,dll,flags=4,ordinal=0):
    data=name+b'\0'+dll+b'\0'
    return struct.pack('<HHHHIIHH',0,0xffff,0,0x8664,0,len(data),ordinal,flags)+data
def generate(names,aslr=False,synthetic=True,ordinal=False):
    code=bytearray.fromhex('4883ec28');rels=[];rows=[(b'cao_pfn',0,1,0x20,2)];jumps=[]
    def ins(h):code.extend(bytes.fromhex(h))
    def ref(h,s,t=4):ins(h);rels.append((len(code),s,t));code.extend(bytes(4))
    def failif(h):
        ins(h);jumps.append(len(code));code.extend(bytes(4))
    imports=[]
    for i,(name,dll,typ) in enumerate(names):
        # Last selected symbol gets a genuine direct function thunk.
        direct=i==len(names)-1
        label=name if direct else b'__imp_'+name
        rows.append((label,0,0,0x20 if direct else 0,2))
        if synthetic:
            ref('e8' if direct else 'ff15',len(rows)-1)
            ins('83f82a');failif('0f85')
        elif direct:
            ref('e8',len(rows)-1);ins('85c0');failif('0f84')
        else:
            ref('488b05',len(rows)-1);ins('4885c0');failif('0f84')
        ordnum=1000+i if ordinal and i%2 else 0
        imports.append(imp(name,dll,(0 if ordnum else 4)|typ,ordnum))
    if aslr:
        rows.append((b'pointer',0,2,0,3))
        ref('488b05',len(rows)-1);ref('488d0d',0)
        ins('4839c8');failif('0f85')
    ins('b82a0000004883c428c3');fail=len(code);ins('31c04883c428c3')
    for p in jumps:struct.pack_into('<i',code,p,fail-p-4)
    sections=[(b'.text',bytes(code),5,rels)]
    if aslr:sections.append((b'.data',bytes(8),4,[(0,0,1)]))
    main=obj(sections,rows)
    # The established multi-object entry requires ordinary objects >=2.
    helper=obj([(b'.text',b'\xc3',1,[])],[(b'unused_helper',0,1,0x20,2)])
    return main,helper,imports
def packet(n,aslr=False,ordinal=False):
    names=[(f'probe_{i:05}'.encode(),b'cao-test.dll',0) for i in range(n)]
    main,helper,imports=generate(names,aslr,True,ordinal)
    return (b'CMX2' if aslr else b'CMX1')+frame(main,helper,*imports)[4:]
real=[(b'GetCurrentProcessId',b'kernel32.dll',0),(b'lstrlenA',b'kernel32.dll',0),(b'abs',b'msvcrt.dll',0),(b'GetCurrentProcess',b'kernel32.dll',0),(b'GetCurrentThread',b'kernel32.dll',0),(b'_fmode',b'msvcrt.dll',1),(b'GetCurrentThreadId',b'kernel32.dll',0)]
def real_packet(aslr=False):
    m,h,i=generate(real,aslr,False)
    return (b'CMX2' if aslr else b'CMX1')+frame(m,h,*i)[4:]

def archive(members):
    chunks=[b'!<arch>\n']
    for i,x in enumerate(members):
        head=(f'm{i:07}.obj/'.encode().ljust(16)+b'0'.ljust(12)+b'0'.ljust(6)+b'0'.ljust(6)+b'644'.ljust(8)+str(len(x)).encode().ljust(10)+b'`\n')
        assert len(head)==60
        chunks.extend([head,x,b'\n' if len(x)%2 else b''])
    return b''.join(chunks)
