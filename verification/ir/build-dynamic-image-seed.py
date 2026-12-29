#!/usr/bin/env python3
"""Developer-only reference encoder; SDK builds solely from the emitted Cao source."""
import argparse, struct, subprocess, sys, tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
root=Path(__file__).resolve().parents[2]
out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as td:
    d=Path(td)
    subprocess.run(['as','--64',root/'source/runtime/linux-x64-image.reference.S','-o',d/'code.o'],check=True)
    subprocess.run(['objcopy','-O','binary','--only-section=.text',d/'code.o',d/'code'],check=True)
    code=(d/'code').read_bytes()
    assert code[-32:]==b'CAOIMGLX64V4::::'+bytes(16)
    # The seed's compiler-install slot remains 1 MiB; application images
    # are independently laid out at their actual size by the publisher.
    padding=1048576-32
    size=4096+len(code)+padding
    eh=struct.pack('<16sHHIQQQIHHHHHH',b'\x7fELF\x02\x01\x01'+bytes(9),2,62,1,0x401000,64,0,0,64,56,2,0,0,0)
    ph=struct.pack('<IIQQQQQQ',1,5,0,0x400000,0x400000,size,size,4096)
    stack=struct.pack('<IIQQQQQQ',0x6474e551,6,0,0,0,0,0,16)
    prefix=(eh+ph+stack).ljust(4096,b'\0')+code
    (out/'image-seed.reference').write_bytes(prefix+b'\xcc'*padding)
    (out/'image-seed.reference').chmod(0o755)
    (d/'prefix').write_bytes(prefix)
    dst=out/'linux-x64-image-seed.cao'
    subprocess.run([sys.executable,root/'verification/armrv-pair/emit.py',d/'prefix',dst],check=True)
    # Repeat the CC byte using base-16 loop counts, not a megabyte of literals.
    def repeat(n,body,depth):
        right='艹草'*depth;left='艹艹'*depth
        return right+'··'+'草·'*n+'？草'+left+body+right+'草艹？？'+left
    def blocks(n):
        if n==0:return ''
        power=0
        while 16**(power+1)<=n:power+=1
        q,r=divmod(n,16**power)
        body='·艹'
        for i in range(power):body=repeat(16,body,i+1)
        return repeat(q,body,power+1)+blocks(r)
    # Compress the ELF header's long zero padding before recompilation.
    raw=''.join(dst.read_text().split())
    pairs=[raw[i:i+2] for i in range(0,len(raw),2)]
    positions=[i+1 for i,x in enumerate(pairs) if x in ('·艹','嘈·')]
    assert len(positions)==len(prefix)
    left=positions[175]
    right=positions[4095]
    assert prefix[175:4096]==bytes(4096-175)
    body=''.join(pairs[:left])+'··'+blocks(4096-176)+''.join(pairs[right:])
    body+='··'+'操草'*3+'草艹'*4+blocks(padding)
    dst.write_text('\n'.join(body[i:i+256] for i in range(0,len(body),256))+'\n')
