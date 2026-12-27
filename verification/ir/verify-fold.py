#!/usr/bin/env python3
"""Independent canonical IR oracle and native cross-target acceptance."""
import argparse
from itertools import product
from pathlib import Path
import random
import re
import subprocess
import json
import hashlib

ROOT = Path(__file__).resolve().parents[2]
ENV = {"PATH": "/nonexistent"}
def oracle(src):
    # Segment by effect and direction; scalar suffix after last Z suffices.
    o=bytearray()
    for run in re.findall(rb"[+\-Z]+|>+|<+|.", src):
        if run[0] in b"+-Z":
            if b"Z" in run:
                o.append(ord("Z"))
                run=run.rsplit(b"Z",1)[1]
            delta=(run.count(b"+")-run.count(b"-"))%256
            if delta:o.extend((ord("A"),delta))
        elif run[0] in b"><":
            direction=1 if run[0]==ord(">") else -1
            for j in range(0,len(run),16):
                o.extend((ord("M"),direction*min(16,len(run)-j)%256))
        else:o.extend(run)
    return bytes(o)+b"\xa9"

def records(ir):
    i=0;n=0
    assert ir[-1:]==b"\xa9"
    while i<len(ir)-1:
        if ir[i] in b"AM":
            assert i+1<len(ir)-1 and ir[i+1]
            i+=2
        else:
            assert ir[i] in b"[],.NZC"
            i+=1
        n+=1
    assert i==len(ir)-1
    return n

def cases():
    result=[b""]
    for width in range(1,7):
        result.extend(bytes(s) for s in product(b"+-Z",repeat=width))
    for width in range(1,4):
        result.extend(bytes(s) for s in product(b"+-Z><[],.NC",repeat=width))
    for n in (15,16,17,31,32,33,63,64,65,255,256,257,511,512,513):
        for op in b"+-<>":
            r=bytes([op])*n
            result.extend((r,r+b"Z",b"Z"+r,r+r[::-1],r+bytes([ord("<") if op==ord(">") else ord(">")])))
    rng=random.Random(270126)
    for n in range(1,257):
        result.append(bytes(rng.choice(b"+-ZZZZ><[],.NC") for _ in range(n)))
    return result

def execute(cmd,source):
    r=subprocess.run(cmd,input=source,capture_output=True,env=ENV,timeout=120)
    assert r.returncode==0,(cmd,r.returncode,r.stderr[:100])
    return r.stdout

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--qemu-dir",type=Path,required=True)
    p.add_argument("--pe-runner",type=Path,required=True)
    p.add_argument("--baseline-fold",type=Path)
    p.add_argument("--receipt",type=Path)
    a=p.parse_args()
    tools=ROOT/"native-toolchain"
    commands={
        "linux-x64":[str(tools/"linux-x64/native-primitive-fold")],
        "linux-arm64":[str(a.qemu_dir.resolve()/"qemu-aarch64"),str(tools/"linux-arm64/native-primitive-fold")],
        "linux-riscv64":[str(a.qemu_dir.resolve()/"qemu-riscv64"),str(tools/"linux-riscv64/native-primitive-fold")],
        "win64-abi":[str(a.pe_runner.resolve()),str(tools/"win64/native-primitive-fold.exe")],
    }
    samples=cases()
    stream=b"C".join(samples)
    want=oracle(stream)
    report={"cases_per_target":len(samples),"primitive_bytes":len(stream),"optimized_ir_bytes":len(want),"optimized_ir_records":records(want),"targets":{}}
    invalid=(b"",b"+",b"\x00",b"+\x00\xa8",b"\xff\xa8",b"Z?\xa8",b"Z\x80\xa8",b"Q\xa8")
    for name,cmd in commands.items():
        got=execute(cmd,stream+b"\xa8")
        assert got==want,(name,len(got),len(want))
        for s in (b"",b"+Z",b"Z++Z",b"Z"+b"-"*255,b">"*16+b"<"*17,b"[Z]Z",b"ZC.ZN,",b"+Z\xa8"+b"junk"):
            expected=oracle(s.split(b"\xa8")[0])
            assert execute(cmd,s if b"\xa8" in s else s+b"\xa8")==expected,(name,s)
        for s in invalid:
            assert not execute(cmd,s).endswith(b"\xa9"),(name,s)
        report["targets"][name]={"sha256":hashlib.sha256(Path(cmd[-1]).read_bytes()).hexdigest(),"isolated_positive":8,"invalid":len(invalid),"canonical_batch":True}
        print(name,len(samples),"+ 8 positive, 8 rejected",flush=True)
    if a.baseline_fold:
        prior=execute([str(a.baseline_fold.resolve())],stream+b"\xa8")
        report["prior_ir_records"]=records(prior)
        report["prior_ir_bytes"]=len(prior)
        assert records(want)<records(prior)
    if a.receipt:
        a.receipt.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    main()
