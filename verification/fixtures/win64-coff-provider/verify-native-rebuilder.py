#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify the Win64 native byte emitter through the real PE ABI, including refusal."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

here=Path(__file__).resolve().parent
repo=here.parents[2]
dist=repo/'native-toolchain/experimental/win64'
src=repo/'source/runtime'
native=os.name=='nt'
empty={'PATH':'','SystemRoot':os.environ.get('SystemRoot','')} if native else {'PATH':'/nonexistent'}
def encode(data):
    current=0;lines=[]
    for byte in data:
        delta=(byte-current+128)%256-128
        q,r=divmod(abs(delta),16);t,u=divmod(r,10)
        ops=('曹草','曹·','草·') if delta>=0 else ('操草','操·','草艹')
        lines.append(ops[0]*q+ops[1]*t+ops[2]*u+'·艹');current=byte
    return ('\n'.join(lines)+'\n').encode()
with tempfile.TemporaryDirectory(prefix='Cao Win64 native emitter ') as td:
    d=Path(td).resolve()
    runner=[]
    if not native:
        h=d/'harness'
        subprocess.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True)
        runner=[h]
    def run(tool,source,dest,ok=True):
        p=subprocess.run([*runner,tool,'--emit-native',source,dest],env=empty,capture_output=True,timeout=60)
        assert (p.returncode==0)==ok and not p.stdout,(tool,source,p.returncode,p.stdout,p.stderr)
    prior=dist/'cao-sdk-rebuild.exe'
    names=sorted(x.name for x in dist.glob('cao-*.exe'))
    assert len(names)==10
    for gen in ['g1','g2']:
        dest=d/gen;dest.mkdir()
        for name in names:
            source=src/(name.removesuffix('.exe').replace('cao-','win64-',1)+'.cao')
            result=dest/name
            run(prior,source,result)
            expected=(dist/name).read_bytes()
            assert result.read_bytes()==expected
            print(gen,name,hashlib.sha256(expected).hexdigest(),flush=True)
        prior=dest/'cao-sdk-rebuild.exe'
    assert all((d/'g1'/x).read_bytes()==(d/'g2'/x).read_bytes() for x in names)
    canonical=(src/'win64-sdk-rebuild.cao').read_bytes()
    content=(dist/'cao-sdk-rebuild.exe').read_bytes()
    bad=d/'bad.cao';absent=d/'refused.exe'
    cases=[b'', b'bad',canonical[:-7],canonical+'草·\n'.encode(),canonical+'·艹\n'.encode(),
           encode(content[:0x84]+b'\x64\xaa'+content[0x86:]),
           encode(content[:0x1c4]+b'\x00\x00\x00\x00'+content[0x1c8:]),
           encode(content[:0x600]), encode(content+b'\0'),
           b' '*((2*1024*1024)+1)]
    for data in cases:
        bad.write_bytes(data);run(prior,bad,absent,ok=False);assert not absent.exists()
    run(prior,d/'missing.cao',absent,ok=False);assert not absent.exists()
    occupied=d/'occupied.exe';occupied.write_bytes(b'preserve')
    run(prior,src/'win64-sdk-rebuild.cao',occupied,ok=False);assert occupied.read_bytes()==b'preserve'
    print('10 native PE helper products across two generations, 12 refusals; '+
          ('Windows OS' if native else 'Linux Win64 ABI fixture, not Windows OS'),flush=True)
