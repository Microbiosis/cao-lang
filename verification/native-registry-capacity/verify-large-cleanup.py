#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Failure after a large native install, with a directory larger than getdents buffer."""
import argparse, hashlib, json, subprocess, tempfile
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--target',choices=('x64','arm64','riscv64'),required=True)
p.add_argument('--sdk',type=Path,required=True)
p.add_argument('--qemu-bin-dir',type=Path)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
sdk=a.sdk.resolve(); x64=a.target=='x64'
q=None if x64 else a.qemu_bin_dir.resolve()/('qemu-aarch64' if a.target=='arm64' else 'qemu-riscv64')
entry=(sdk/'cao-workspace-build','--sdk-registry') if x64 else (q,sdk/'cao-workspace-sdk','--runner',q,'--registry')
def h(b):return hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory(prefix='cao-large-registry-cleanup-') as tmp:
    d=Path(tmp);args=[];source=d/'sources';source.mkdir()
    license=b'license\n';src='草·\n'.encode()
    for i in range(1024):
        loc=source/str(i);(loc/'fragments').mkdir(parents=True)
        (loc/'LICENSE').write_bytes(license);(loc/'fragments/part.cao').write_bytes(src)
        manifest=f'CAO-PACKAGE\t1\npackage\tp{i}\t1.0.0\nlicense\t{h(license)}\nfile\tfragment\tpart\t{h(src)}\n'.encode()
        (loc/'cao.package').write_bytes(manifest);args.extend((loc,h(manifest),'-'))
    # Last entry is the first package again after 1024 valid installs.
    out=d/'registry';r=subprocess.run([*entry,sdk,out,*args,*args[:3]],capture_output=True,env={'PATH':'/nonexistent'},timeout=3600)
    assert r.returncode!=0 and not out.exists() and not list(d.rglob('*.cao-replay.*'))
    a.output.write_text(json.dumps({'target':a.target,'packages_before_duplicate':1024,'clean_failure':True})+'\n')
    print(a.target,'1024-install late duplicate failure leaves no private stage',flush=True)
