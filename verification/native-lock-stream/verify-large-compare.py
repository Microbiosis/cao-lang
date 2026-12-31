#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run CLC1 on actual, large native-authored locks and a same-length mismatch."""
import argparse, hashlib, json, subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('target');p.add_argument('lock',type=Path);p.add_argument('receipt',type=Path);a=p.parse_args()
w=a.work.resolve();t=a.target;isa={'x64':None,'arm64':'aarch64','riscv64':'riscv64'}[t];q=[w/'qemu/usr/bin'/('qemu-'+isa)] if isa else []
raw=a.lock.read_bytes();assert len(raw)>65536 and len([r for r in raw.splitlines() if r.startswith(b'package\t')])==1024 and b'\0' not in raw
def frame(other):
    out=bytearray(b'CLC1')
    for off in range(0,len(raw),255):
        block=raw[off:off+255];second=other[off:off+255]
        out.append(len(block))
        for aa,bb in zip(block,second):out.extend([aa,bb])
    out.extend(b'\x00\xa5')
    return bytes(out)
def run(data):
    r=subprocess.run([*q,w/('clc1-'+t)],input=data,env={'PATH':'/nonexistent'},capture_output=True,timeout=600)
    assert r.returncode==0
    return r.stdout
matches=frame(raw);assert len(matches)>3*65536 and run(matches)==b'\xa8'
bad=bytearray(raw);bad[-2]=ord('0') if bad[-2]!=ord('0') else ord('1')
assert run(frame(bad))!=b'\xa8'
assert run(matches[:-1])!=b'\xa8'
a.receipt.write_text(json.dumps({'target':t,'lock_bytes':len(raw),'frame_bytes':len(matches),'sha256':hashlib.sha256(raw).hexdigest(),'exact':True,'mismatch_refused':True,'truncation_refused':True},indent=2)+'\n')
