#!/usr/bin/env python3
"""Optional maintainer reference rebuild. Shipped SDK uses Cao emitter sources."""
import argparse,struct,subprocess,sys,tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
a=p.parse_args();root=Path(__file__).resolve().parents[2];out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
for name in ('bound-two','dynamic-bound'):
    dest=out/(name+'.reference')
    opts=['-Os','-nostdlib','-static','-fno-stack-protector','-fno-pie','-no-pie','-fno-builtin']
    if name=='bound-two':
        opts+=['-fno-asynchronous-unwind-tables','-fno-unwind-tables','-Wl,--build-id=none,-z,noseparate-code,-s']
    else:opts+=['-Wl,--build-id=none,-s']
    subprocess.run(['gcc',*opts,root/f'source/runtime/linux-x64-{name}.reference.c','-o',dest],check=True)
    subprocess.run([sys.executable,root/'verification/armrv-pair/emit.py',dest,out/f'linux-x64-{name}.cao'],check=True)
with tempfile.TemporaryDirectory() as td:
    d=Path(td)
    subprocess.run(['as','--64',root/'source/runtime/linux-x64-two-object.reference.S','-o',d/'code.o'],check=True)
    subprocess.run(['objcopy','-O','binary','--only-section=.text',d/'code.o',d/'code'],check=True)
    text=(d/'code').read_bytes();size=4096+len(text)
    eh=struct.pack('<16sHHIQQQIHHHHHH',b'\x7fELF\x02\x01\x01'+bytes(9),2,62,1,0x401000,64,0,0,64,56,1,0,0,0)
    ph=struct.pack('<IIQQQQQQ',1,5,0,0x400000,0x400000,size,size,4096)
    elf=out/'two-object.reference';elf.write_bytes((eh+ph).ljust(4096,b'\0')+text);elf.chmod(0o755)
    subprocess.run([sys.executable,root/'verification/armrv-pair/emit.py',elf,out/'linux-x64-two-object.cao'],check=True)
