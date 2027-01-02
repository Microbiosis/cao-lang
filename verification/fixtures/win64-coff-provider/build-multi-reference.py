#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Developer-only regeneration for native CMX1 linker and embedding tools."""
from pathlib import Path
import argparse, struct, subprocess as sp, tempfile
repo=Path(__file__).resolve().parents[3]
runtime=repo/'source/runtime'
dist=repo/'native-toolchain/experimental/win64'
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--cc',default='gcc')
a=p.parse_args()
template=(dist/'cao-coff-provider.exe').read_bytes()[:0x600]
flags=['-Os','-fno-pie','-fno-pic','-mno-red-zone','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables']
def c(source,output,*extra):
    sp.run([a.cc,*flags,*extra,'-c',runtime/source,'-o',output],check=True,cwd=repo)
def regen(stem,code):
    image=bytearray(template)
    raw=(len(code)+511)&~511
    for offset,value in [(0x9c,raw),(0xd0,(0x2000+len(code)+4095)&~4095),(0x1b8,len(code)),(0x1c0,raw)]:
        struct.pack_into('<I',image,offset,value)
    image+=code+bytes(raw-len(code))
    assert 0x800<=len(image)<0x80000000
    lines=[];current=0
    for byte in image:
        delta=(byte-current+128)%256-128
        q,r=divmod(abs(delta),16);t,u=divmod(r,10)
        ops=('曹草','曹·','草·') if delta>=0 else ('操草','操·','草艹')
        lines.append(ops[0]*q+ops[1]*t+ops[2]*u+'·艹');current=byte
    (runtime/f'win64-{stem}.cao').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    (dist/f'cao-{stem}.exe').write_bytes(image)
    print(stem,len(image),flush=True)
with tempfile.TemporaryDirectory() as td:
    d=Path(td)
    script=d/'ref.ld'
    script.write_text('ENTRY(_start)\nSECTIONS { . = 0x402000; .text : { *(.text.entry) *(.text*) *(.rodata*) } /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }\n')
    c('win64-coff-multi-link.reference.c',d/'multi.o','-DCAO_MULTI_LIBRARY')
    c('win64-coff-writable.reference.c',d/'writable.o')
    c('win64-coff-lock.reference.c',d/'lock.o')
    c('win64-coff-lock.reference.c',d/'stdlib-lock.o','-DCAO_WIN_STDLIB')
    c('win64-coff-lock-author.reference.c',d/'author.o')
    for stem in ('coff-multi-link','coff-provider','coff-pe-link','coff-build','coff-build-locked','coff-build-stdlib','coff-lock-author'):
        if stem=='coff-multi-link':
            c('win64-coff-multi-link.reference.c',d/'entry.o')
            objs=[d/'entry.o']
        else:
            sp.run([a.cc,*(['-DWIN64'] if stem in ('coff-provider','coff-pe-link') else []),'-c',runtime/f'win64-{stem}.reference.S','-o',d/'entry.o'],check=True,cwd=repo)
            objs=[d/'entry.o',d/'writable.o']
            if stem!='coff-pe-link':objs.append(d/'multi.o')
            if stem=='coff-build-locked':objs.append(d/'lock.o')
            if stem=='coff-build-stdlib':objs.append(d/'stdlib-lock.o')
            if stem=='coff-lock-author':objs.append(d/'author.o')
        sp.run(['ld','-T',script,'-o',d/'a.elf',*objs],check=True)
        sp.run(['objcopy','-O','binary','--only-section=.text',d/'a.elf',d/'a.bin'],check=True)
        regen(stem,(d/'a.bin').read_bytes())
    for flag in ('--workspace','--resolve','--build'):
        sp.run(['python3',Path(__file__).with_name('build-sdk-rebuild-reference.py'),flag,'--cc',a.cc],check=True,cwd=repo)
