#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Optional developer-only generator; never a distributed SDK dependency."""
import argparse
from pathlib import Path
import struct
import subprocess
import tempfile
from heapq import heappop, heappush

repo=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--cc',default='gcc')
p.add_argument('--workspace',action='store_true',help='regenerate native COFF workspace file command')
p.add_argument('--resolve',action='store_true',help='regenerate native dependency resolver')
p.add_argument("--build",action="store_true",help="regenerate unified native workspace command")
a=p.parse_args()
assert sum((a.resolve,a.workspace,a.build))<=1
runtime=repo/'source/runtime'
stem='workspace-build' if a.build else 'workspace-resolve' if a.resolve else 'coff-workspace' if a.workspace else 'sdk-rebuild'
template=repo/'native-toolchain/experimental/win64/cao-coff-provider.exe'
with tempfile.TemporaryDirectory() as temp:
    d=Path(temp)
    # Link at the same fixed PE address used by the existing compiler/import table.
    script=d/'ref.ld'
    script.write_text('ENTRY(_start)\nSECTIONS { . = 0x402000; .text : { *(.text.entry) *(.text*) *(.rodata*) } /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }\n')
    subprocess.run([a.cc,'-Os','-fno-pie','-fno-pic','-mno-red-zone','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables','-c',runtime/f'win64-{stem}.reference.c','-o',d/'a.o'],check=True)
    objects=[d/'a.o']
    if a.workspace or a.build:
        subprocess.run([a.cc,'-c',runtime/f'win64-{stem}.reference.S','-o',d/'entry.o'],cwd=repo,check=True)
        objects.insert(0,d/'entry.o')
        subprocess.run([a.cc,'-Os','-fno-pie','-fno-pic','-mno-red-zone','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables','-c',runtime/'win64-coff-writable.reference.c','-o',d/'writable.o'],check=True)
        objects.append(d/'writable.o')
        subprocess.run([a.cc,'-Os','-DCAO_MULTI_LIBRARY','-fno-pie','-fno-pic','-mno-red-zone','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables','-c',runtime/'win64-coff-multi-link.reference.c','-o',d/'multi.o'],check=True)
        objects.append(d/'multi.o')
    if a.build:
        subprocess.run([a.cc,'-Os','-DCAO_WIN_RESOLVER_LIBRARY','-fno-pie','-fno-pic','-mno-red-zone','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables','-c',runtime/'win64-workspace-resolve.reference.c','-o',d/'res.o'],check=True)
        objects.append(d/'res.o')
    subprocess.run(['ld','-T',script,'-o',d/'a.elf',*objects],check=True)
    subprocess.run(['objcopy','-O','binary','--only-section=.text',d/'a.elf',d/'a.bin'],check=True)
    code=(d/'a.bin').read_bytes()
    # Preserve verified import table, regenerate the text section bounds.
    image=bytearray(template.read_bytes()[:0x600])
    if a.resolve or a.build:
        def pos(rva): return 0x200+rva-0x1000
        for i,(rva,name) in enumerate(((0x1350,b'GetLastError'),(0x1360,b'GetFileAttributesW'))):
            struct.pack_into('<Q',image,pos(0x10d0+8*i),rva)
            struct.pack_into('<Q',image,pos(0x1250+8*i),rva)
            image[pos(rva):pos(rva)+len(name)+3]=b'\x00\x00'+name+b'\x00'
    raw=(len(code)+511)&~511
    for offset,value in [(0x9c,raw),(0xd0,(0x2000+len(code)+4095)&~4095),(0x1b8,len(code)),(0x1c0,raw)]:
        struct.pack_into('<I',image,offset,value)
    image+=code+bytes(raw-len(code))
    assert len(image)<=65535
    # Output canonical delta-byte Cao emitter from the new PE.
    current=0;lines=[]
    for byte in image:
        delta=(byte-current+128)%256-128
        q,r=divmod(abs(delta),16);t,u=divmod(r,10)
        ops=('曹草','曹·','草·') if delta>=0 else ('操草','操·','草艹')
        lines.append(ops[0]*q+ops[1]*t+ops[2]*u+'·艹');current=byte
    if a.build:
        # The unified workspace source shares the linker and writer and
        # can approach the existing native rebuilder's 2 MiB source cap.
        # Use shortest *UTF-8 byte* paths over the same six scalar delta
        # instructions it already interprets, and group output bytes.
        # Translation invariance permits one 256-node search; no new op
        # or larger input bound is needed by the preceding generation.
        ops=(('草·',1),('草艹',-1),('曹·',10),('操·',-10),('曹草',16),('操草',-16))
        best={0:(0,'')};queue=[(0,'',0)]
        while queue:
            cost,seq,value=heappop(queue)
            if best[value]!=(cost,seq):continue
            for op,delta in ops:
                nxt=(value+delta)&255
                candidate=(cost+len(op.encode()),seq+op)
                if nxt not in best or candidate<best[nxt]:
                    best[nxt]=candidate;heappush(queue,(*candidate,nxt))
        current=0;lines=[]
        for byte in image:
            lines.append(best[(byte-current)&255][1]+'·艹');current=byte
        lines=[''.join(lines[i:i+128]) for i in range(0,len(lines),128)]
        assert len(('\n'.join(lines)+'\n').encode())<=2*1024*1024
    (runtime/f'win64-{stem}.cao').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    (template.parent/f'cao-{stem}.exe').write_bytes(image)
