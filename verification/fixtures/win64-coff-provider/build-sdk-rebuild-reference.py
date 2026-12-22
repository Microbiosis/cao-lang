#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Optional developer-only generator; never a distributed SDK dependency."""
import argparse
from pathlib import Path
import struct
import subprocess
import tempfile

repo=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--cc',default='gcc')
a=p.parse_args()
runtime=repo/'source/runtime'
template=repo/'native-toolchain/experimental/win64/cao-coff-provider.exe'
with tempfile.TemporaryDirectory() as temp:
    d=Path(temp)
    # Link at the same fixed PE address used by the existing compiler/import table.
    script=d/'ref.ld'
    script.write_text('ENTRY(_start)\nSECTIONS { . = 0x402000; .text : { *(.text.entry) *(.text*) *(.rodata*) } /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }\n')
    subprocess.run([a.cc,'-Os','-fno-pie','-fno-pic','-mno-red-zone','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-asynchronous-unwind-tables','-fno-unwind-tables','-c',runtime/'win64-sdk-rebuild.reference.c','-o',d/'a.o'],check=True)
    subprocess.run(['ld','-T',script,'-o',d/'a.elf',d/'a.o'],check=True)
    subprocess.run(['objcopy','-O','binary','--only-section=.text',d/'a.elf',d/'a.bin'],check=True)
    code=(d/'a.bin').read_bytes()
    # Preserve verified import table, regenerate the text section bounds.
    image=bytearray(template.read_bytes()[:0x600])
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
    (runtime/'win64-sdk-rebuild.cao').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    (template.parent/'cao-sdk-rebuild.exe').write_bytes(image)
