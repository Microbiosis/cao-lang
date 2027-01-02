# SPDX-License-Identifier: MIT
"""Independent ordinary AMD64 COFF and ar fixtures."""
import struct
def frame(*xs):return b'CMX1'+struct.pack('<I',len(xs))+b''.join(struct.pack('<I',len(x))+x for x in xs)
def obj(kind,data,align,rows,rels=()):
 symbols=bytearray();st=bytearray(4)
 for name,value,sec,typ in rows:
  if len(name)>8:
   field=struct.pack('<II',0,len(st));st+=name+b'\0'
  else:field=struct.pack('<8s',name)
  symbols+=field+struct.pack('<IhHBB',value,sec,typ,2,0)
 if len(st)==4:st+=b'\0'
 struct.pack_into('<I',st,0,len(st))
 if kind==b'.bss':size=data;raw=0;data=b'';assert not rels
 else:size=len(data);raw=60
 rel=b''.join(struct.pack('<IIH',*r) for r in rels);off=60+len(data)
 flags={b'.text':0x60000020,b'.data':0xc0000040,b'.bss':0xc0000080}[kind]
 return struct.pack('<HHIIIHH',0x8664,1,0,off+len(rel),len(rows),0,0)+struct.pack('<8sIIIIIIHHI',kind,0,0,size,raw,off if rel else 0,0,len(rels),0,flags|(align<<20))+data+rel+symbols+st

def call(name,callee):
 return obj(b'.text',bytes.fromhex('4883ec28e8000000004883c428c3'),5,[(name,0,1,0x20),(callee,0,0,0x20)],[(5,1,4)])
def ret(name,value=42):
 return obj(b'.text',b'\xb8'+struct.pack('<I',value)+b'\xc3',1,[(name,0,1,0x20)])
def imp(name,dll=b'msvcrt.dll',flags=4):
 data=name+b'\0'+dll+b'\0'
 return struct.pack('<HHHHIIHH',0,0xffff,0,0x8664,0,len(data),0,flags)+data
def ar_member(name,payload):
 assert 0<len(name)<=16
 head=(name.ljust(16)+b'0'.ljust(12)+b'0'.ljust(6)+b'0'.ljust(6)+b'644'.ljust(8)+str(len(payload)).encode().ljust(10)+b'`\n')
 assert len(head)==60
 return head+payload+(b'\n' if len(payload)&1 else b'')
def ar(members,meta=False):
 if meta:
  # Index is deliberately inert, long-name table is valid ar syntax.
  return b'!<arch>\n'+ar_member(b'/',bytes(4))+ar_member(b'//',b'very-long-member-name.obj/\n')+b''.join(ar_member(b'/0' if i==0 else f'm{i:07d}.obj/'.encode(),m) for i,m in enumerate(members))
 return b'!<arch>\n'+b''.join(ar_member(f'm{i:07d}.obj/'.encode(),m) for i,m in enumerate(members))
def ordinary(n):
 assert n>=2
 return [tail]+[ret(f'u{i:07d}'.encode(),i) for i in range(n-2)]+[head]
def imports(n):
 assert n>=1
 return [imp(f'unused{i:07d}'.encode()) for i in range(n-1)]+[live_import]
app=call(b'cao_pfn',b'head');head=call(b'head',b'tail');tail=ret(b'tail')
import_tail=obj(b'.text',bytes.fromhex('b9d6ffffffff2500000000'),5,[(b'tail',0,1,0x20),(b'__imp_abs',0,0,0)],[(7,1,4)])
live_import=imp(b'abs')
