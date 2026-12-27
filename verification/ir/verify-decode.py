#!/usr/bin/env python3
"""Independent Cao16 byte-level grammar and primitive expansion oracle."""
import argparse
from itertools import product
from pathlib import Path
import random
import subprocess
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
TABLE = dict(line.split("\t")[1:] for line in (ROOT/"examples/vm/opcodes.tsv").read_text().splitlines()[1:])
TABLE["曹操"] = "C"
GLYPHS = sorted(set("".join(TABLE)))
assert len(GLYPHS) == 16 and len(TABLE) == 37

def execute(cmd, data):
    p = subprocess.run(cmd, input=data, capture_output=True,
                       env={"PATH":"/nonexistent"}, timeout=120)
    assert p.returncode == 0, (cmd, p.returncode, p.stderr[:100])
    return p.stdout

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--qemu-dir", type=Path)
    p.add_argument("--pe-runner", type=Path)
    p.add_argument("--baseline", type=Path)
    p.add_argument("--receipt", type=Path)
    p.add_argument("--x64-only", action="store_true")
    a = p.parse_args()
    t = ROOT/"native-toolchain"
    cmds = {"linux-x64": [str(t/"linux-x64/native-source-decode")]}
    if not a.x64_only:
        cmds.update({
            "linux-arm64": [str(a.qemu_dir.resolve()/"qemu-aarch64"),str(t/"linux-arm64/native-source-decode")],
            "linux-riscv64": [str(a.qemu_dir.resolve()/"qemu-riscv64"),str(t/"linux-riscv64/native-source-decode")],
            "win64-abi": [str(a.pe_runner.resolve()),str(t/"win64/native-source-decode.exe")],
        })
    positives = [(b"", b""), (b" \t\r\n",b"")]
    negatives = []
    for x,y in product(GLYPHS,repeat=2):
        pair=x+y
        if pair in TABLE:
            positives.append((pair.encode(), TABLE[pair].encode()))
        else:
            negatives.append(pair.encode())
    for pair in TABLE:
        data=pair.encode()
        for i in range(1,len(data)):
            negatives.extend((data[:i],data[:i]+b" "+data[i:]))
        for i in range(len(data)):
            for v in (0,0x7f,0x80,0xc0,0xf5):
                changed=data[:i]+bytes([v])+data[i+1:]
                if changed not in [s for s,_ in positives]:
                    negatives.append(changed)
    negatives.extend([b"\xef\xbb\xbf",b"\xc0\x80",b"\xed\xa0\x80",b"\xf4\x90\x80\x80",b"\x0b",b"\x0c",b"\xe3\x80\x80"])
    negatives=sorted(set(negatives))
    rng=random.Random(20261227)
    for n in (1,2,3,31,256,1024,10000):
        pairs=rng.choices(list(TABLE),k=n)
        source="".join(rng.choice([""," ","\t","\n","\r\n"])+k for k in pairs)
        positives.append((source.encode(),"".join(TABLE[k] for k in pairs).encode()))
    report={"legal_pairs":len(TABLE),"undefined_pairs":256-len(TABLE),
            "positive_streams":len(positives),"invalid_streams":len(negatives),"targets":{}}
    for name,cmd in cmds.items():
        for src,want in positives:
            got=execute(cmd,src+b"\xff")
            assert got==want+b"\xa8",(name,src[:100],got[:100],want[:100])
        for src in negatives:
            got=execute(cmd,src+b"\xff")
            assert not got.endswith(b"\xa8"),(name,src.hex(),got.hex())
        for src in (b"",b" ", "草·".encode(), "曹".encode()):
            assert not execute(cmd,src).endswith(b"\xa8")
        assert execute(cmd,b"\xffjunk")==b"\xa8"
        report["targets"][name]={"sha256":hashlib.sha256(Path(cmd[-1]).read_bytes()).hexdigest(),"passed":True}
        print(name,"PASS",len(positives),len(negatives),flush=True)
    if a.baseline:
        for src,want in positives:
            assert execute([str(a.baseline.resolve())],src+b"\xff")==want+b"\xa8"
        report["baseline_positive_exact"]=True
    if a.receipt:
        a.receipt.write_text(json.dumps(report,indent=2)+"\n")

if __name__=="__main__":
    main()
