#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify the native file-digest CLI against independent SHA-256 vectors."""
import argparse
from hashlib import sha256
from pathlib import Path
import os
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('qemu_bin_dir',type=Path)
p.add_argument('--rebuilt',type=Path)
a=p.parse_args()
for t,isa in [('arm64','aarch64'),('riscv64','riscv64')]:
    base=ROOT/f'native-toolchain/experimental/linux-{t}/cao-workspace-integrity'
    tool=base if a.rebuilt is None else a.rebuilt.resolve()/f'cao-workspace-integrity-{t}'
    q=a.qemu_bin_dir.resolve()/f'qemu-{isa}'
    def run(*args):
        return subprocess.run((q,tool,*args),env={'PATH':'/nonexistent'},
            capture_output=True,check=False,timeout=20)
    with tempfile.TemporaryDirectory(prefix='Cao integrity space ') as tmp:
        tmp=Path(tmp)
        f=tmp/'vector'
        inputs=[b'abc']+[bytes((i*17+i//13)&255 for i in range(n))
            for n in (0,1,55,56,63,64,65,119,120,127,128,129,16383,16384,16385,32767,32768,32769,1048579)]
        for b in inputs:
            f.write_bytes(b)
            r=run('sha256',f)
            assert r.returncode==0 and r.stdout==sha256(b).hexdigest().encode()+b'\n',(t,len(b),r)
        fifo=tmp/'pipe';os.mkfifo(fifo)
        link=tmp/'symlink';link.symlink_to(f)
        for args in [(),('sha256',),('sha256',tmp),('sha256',tmp/'missing'),
                     ('sha256',link),('sha256',fifo),('sha256','relative'),('other',f)]:
            r=run(*args)
            assert r.returncode==1 and not r.stdout,(t,args,r)
        print(t,len(inputs),'digests matched, 8 bad invocations rejected',flush=True)
