#!/usr/bin/env python3
"""Measure old and new native lowering on the same locked application.
Linux only. The baseline must be the exact previously released checkout.
The application calls both the standard library and a third-party provider.
"""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from statistics import median
import json
import os
import struct
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[2]
ENV={"PATH":"/nonexistent"}

def measured(cmd, data, tmp):
    # wait4 returns the child's resource usage, including waited-on subprocesses.
    with (tmp/"stdout").open("wb") as out, (tmp/"stderr").open("wb") as err:
        with data.open("rb") if data else open(os.devnull,"rb") as inp:
            start=time.monotonic()
            p=subprocess.Popen(cmd,stdin=inp,stdout=out,stderr=err,env=ENV)
            _,status,usage=os.wait4(p.pid,0)
            p.returncode=os.waitstatus_to_exitcode(status)
            seconds=time.monotonic()-start
    assert p.returncode==0,(cmd,(tmp/"stderr").read_bytes()[:300])
    return {"seconds":seconds,"maxrss_kib":usage.ru_maxrss,"stdout_bytes":(tmp/"stdout").stat().st_size}

def med(rows):
    return {k:median(r[k] for r in rows) for k in rows[0]}

def run(cmd,data=b""):
    return subprocess.run(cmd,input=data,capture_output=True,env=ENV,check=True,timeout=120).stdout

def count(ir):
    assert ir[-1:]==b"\xa9"
    i=n=0
    while i<len(ir)-1:
        i+=2 if ir[i] in b"AM" else 1
        n+=1
    assert i==len(ir)-1
    return n

def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("--receipt",type=Path,required=True)
    a=p.parse_args()
    old=a.baseline.resolve()
    with tempfile.TemporaryDirectory(prefix="cao-fold-benchmark-") as td:
        tmp=Path(td)
        suffix=(ROOT/"examples/native/static-provider.cao").read_bytes()
        source=tmp/"clear-provider.cao"
        source.write_bytes(("草· ·· 曹草 ·· ··\n"*256).encode()+suffix)
        bind=tmp/"clear-provider.caobind"
        lines=(ROOT/"examples/native/ember-provider.caobind").read_text().splitlines()
        lines[0]="CAO-SOURCE-BIND 1 "+sha256(source.read_bytes()).hexdigest()
        bind.write_text("\n".join(lines)+"\n")
        cnt=tmp/"count";cnt.write_bytes(struct.pack("<H",source.read_text().count("曹操"))+b"\xa3")
        allroots={"prior":old,"optimized":ROOT}
        result={}; stages={}; builds={}; foldtimes={}
        for label,r in allroots.items():
            t=r/"native-toolchain/linux-x64"
            primitive=run([t/"native-source-decode"],source.read_bytes()+b"\xff")
            fold=run([t/"native-primitive-fold"],primitive)
            result[label]={"source_bytes":source.stat().st_size,"primitive_bytes":len(primitive),
                           "ir_bytes":len(fold),"ir_records":count(fold)}
            stages[label]=[];builds[label]=[];foldtimes[label]=[]
        # A larger independent fold-stage workload; interleave baseline/candidate
        # to reduce correlation with transient CPU load.
        workload=tmp/"workload";workload.write_bytes(b"++Z+++ZZ>>><<-N.,[][]C+-[-]Z"*2000+b"\xa8")
        for i in range(5):
            for label in (("prior","optimized") if i%2==0 else ("optimized","prior")):
                r=allroots[label];t=r/"native-toolchain/linux-x64";n=r/"native-toolchain/experimental/linux-x64"
                foldtimes[label].append(measured([t/"native-primitive-fold"],workload,tmp))
                stages[label].append(measured([n/"cao-lower-x64",t,source,cnt],None,tmp))
                if i<3:
                    out=tmp/f"{label}-app-{i}"
                    cmd=[n/"cao-bound-schedule","--native-bound","--provider-object",r,out,source,bind,
                         *[r/"examples/native/provider"/v for v in ("ember.tsv","ember.lock","ember.o","ember-object.lock")]]
                    b=measured(cmd,None,tmp);b["artifact_bytes"]=out.stat().st_size
                    for inp,expected in ((b"\x01",bytes.fromhex("4406ffff")),(b"",bytes.fromhex("06ffff"))):
                        assert run([out],inp)==expected,(label,inp)
                    builds[label].append(b)
        for label in allroots:
            result[label].update({"fold_workload":med(foldtimes[label]),
                                  "lower":med(stages[label]),"bound_build":med(builds[label])})
        assert result["optimized"]["ir_records"]<result["prior"]["ir_records"]
        # Ordinary supplied library programs are measured too: optimizations
        # are not inferred from the artificial dead-store prefix alone.
        for name in ("tensor-geometry", "static-provider"):
            src=ROOT/"examples/native"/(name+".cao")
            marker=tmp/(name+".count")
            marker.write_bytes(struct.pack("<H",src.read_text().count("曹操"))+b"\xa3")
            samples={label:[] for label in allroots}
            for i in range(7):
                for label in (("prior","optimized") if i%2==0 else ("optimized","prior")):
                    r=allroots[label]; t=r/"native-toolchain/linux-x64"
                    n=r/"native-toolchain/experimental/linux-x64"
                    samples[label].append(measured([n/"cao-lower-x64",t,src,marker],None,tmp))
            for label in allroots:
                r=allroots[label]; t=r/"native-toolchain/linux-x64"
                primitive=run([t/"native-source-decode"],src.read_bytes()+b"\xff")
                ir=run([t/"native-primitive-fold"],primitive)
                result[label][name]={"ir_records":count(ir),"lower":med(samples[label])}
        a.receipt.write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result,indent=2),flush=True)

if __name__=="__main__":
    main()
