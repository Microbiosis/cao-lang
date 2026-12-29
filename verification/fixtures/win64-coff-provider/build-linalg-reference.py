#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Normalize relocation-free Win64 method code and its independent test app."""
import argparse, hashlib, subprocess, tempfile
from pathlib import Path
from linalg_coff import normalize, emitter
here=Path(__file__).resolve().parent;repo=here.parents[2]
p=argparse.ArgumentParser();p.add_argument('clang');a=p.parse_args()
with tempfile.TemporaryDirectory() as d:
    d=Path(d);lib=d/'raw.obj';app=d/'app.obj'
    subprocess.run([a.clang,'--target=x86_64-w64-windows-gnu','-Os','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables','-fno-jump-tables','-mno-sse','-mno-sse2','-c',repo/'stdlib/native/armrv/number-linalg.reference.c','-o',lib],check=True)
    subprocess.run([a.clang,'--target=x86_64-w64-windows-gnu','-c',here/'linalg-test.reference.S','-o',app],check=True)
    ref=normalize(lib.read_bytes(),b'cao_number_linalg');test=normalize(app.read_bytes(),b'cao_pfn',(b'test_vectors',b'cao_number_linalg',b'test_provider'))
    ref_path=d/'normalized.obj';ref_path.write_bytes(ref)
    pkg=repo/'stdlib/native/win64/linalg';src=pkg/'objects/linalg.cao'
    src.write_bytes(emitter(ref))
    (here/'linalg-test.obj').write_bytes(test)
    h=lambda b:hashlib.sha256(b).hexdigest()
    (pkg/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\tcao-linalg\t1.12.0\nlicense\t{h((pkg/"LICENSE").read_bytes())}\nfile\tobject-source\tlinalg\t{h(src.read_bytes())}\n')
    print(h(ref))
