#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent ELF marker fixture: actual loader, mixed wide rows, malformed claims."""
import argparse,json,struct,subprocess as sp,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('writer',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
def pack(f,*v):return struct.pack('<'+f,*v)
def run(*cmd,env=None,want=0):
 r=sp.run(cmd,capture_output=True,env=env,timeout=120);assert r.returncode==want,(cmd[:3],r.returncode,r.stderr[:400]);return r.stdout
def marker(i,obj=False):
 return b'\x0f\x0b'+((b'CAO-DYN-DATA---' if obj else b'CAO-DYN-IMPORT-')+bytes([49+i]) if i<8 else (b'CAO-DYN-DAT!' if obj else b'CAO-DYN-IMP!')+pack('I',i))
with tempfile.TemporaryDirectory() as td:
 w=Path(td);count=33;names=[f'v{i}' for i in range(count)]
 # Each versioned library exports one symbol. Final import is data; its
 # wide object marker validates exactly one RIP-relative GOT claim.
 for i,v in enumerate(names):
  src=w/'s.S';obj=w/'s.o';ver=w/'v.map';lib=w/f'l{i}.so'
  src.write_text((f'.data\n.globl {v}\n.type {v},@object\n.size {v},4\n{v}: .long 1\n' if i==count-1 else f'.text\n.globl {v}\n.type {v},@function\n{v}: mov $1,%eax; ret\n')+'.section .note.GNU-stack,"",@progbits\n')
  ver.write_text(f'V_{i} {{ global: {v}; local: *; }};\n')
  run('as','--64',src,'-o',obj);run('ld','-shared','-soname',lib.name,'--version-script',ver,'-o',lib,obj)
 code=bytearray(b'\x31\xff');calls=[]
 for i in range(count-1):
  calls.append(len(code));code+=b'\xe8'+bytes(4)+b'\x01\xc7'
 code+=b'\x48\x8b\x15';fix=len(code);code+=bytes(4)+b'\x03\x3a\xb8\x3c\x00\x00\x00\x0f\x05'
 marks=[]
 for i in range(count):
  at=len(code);marks.append(at)
  code+=marker(i,i==count-1)
  if i<count-1:struct.pack_into('<i',code,calls[i]+1,at-calls[i]-5)
  else:
   struct.pack_into('<i',code,fix,at-fix-4)
   code+=pack('Hi',1,fix-at)+bytes(124)
 base=bytearray(4096)+code;base[:16]=b'\x7fELF\x02\x01\x01'+bytes(9)
 struct.pack_into('<HHIQQQI6H',base,16,2,62,1,0x401000,64,0,0,64,56,2,0,0,0)
 struct.pack_into('<II6Q',base,64,1,5,0,0x400000,0x400000,len(base),len(base),4096)
 struct.pack_into('<II6Q',base,120,0x6474e551,6,0,0,0,0,0,16)
 b=w/'base';b.write_bytes(base);args=[x for i,v in enumerate(names) for x in (f'l{i}.so',v,'object' if i==count-1 else 'func',f'V_{i}')]
 e={'PATH':'/nonexistent','LD_LIBRARY_PATH':str(w)}
 image=run(a.writer.resolve(),b,'--imports',*args,env=e);app=w/'app';app.write_bytes(image);app.chmod(0o700);run(app,want=count,env=e)
 d=run('readelf','-dW',app).decode();r=run('readelf','-rWD',app).decode()
 assert d.count('(NEEDED)')==count and r.count('R_X86_64_GLOB_DAT')==count and all(f'@V_{i}' in r for i in range(count))
 neg=[]
 for what,off,value in [('wide_duplicate',4096+marks[9]+14,8),('wide_noncanonical',4096+marks[9]+14,0),('wide_oob',4096+marks[-1]+14,count),('bad_claim',4096+marks[-1]+20,0)]:
  bad=bytearray(base);struct.pack_into('<I',bad,off,value);b.write_bytes(bad);assert run(a.writer.resolve(),b,'--imports',*args,env=e,want=1)==b'';neg.append(what)
 bad=bytearray(base);bad[4096+marks[9]:4096+marks[9]+18]=b'\x0f\x0bCAO-DYN-IMPORT-'+bytes([49+9]);b.write_bytes(bad)
 assert run(a.writer.resolve(),b,'--imports',*args,env=e,want=1)==b'';neg.append('legacy_above_eight')
 result={'versioned_DSOs':count,'imports':count,'wide_object_GOT':True,'image_bytes':len(image),'exit':count,'negative':neg}
 a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(result)
