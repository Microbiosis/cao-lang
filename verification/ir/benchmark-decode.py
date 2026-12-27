#!/usr/bin/env python3
"""Interleaved measurements of the native decoder and real bound-build path."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import struct
import tempfile
from runpy import run_path
helpers = run_path(str(Path(__file__).with_name("benchmark-fold.py")))
measured, med, run, count = (helpers[k] for k in ("measured", "med", "run", "count"))

ROOT = Path(__file__).resolve().parents[2]

def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("--receipt",type=Path,required=True)
    a=p.parse_args()
    roots={"prior":a.baseline.resolve(),"optimized":ROOT}
    with tempfile.TemporaryDirectory(prefix="cao-decode-benchmark-") as td:
        tmp=Path(td)
        pairs=[row.split("\t")[1] for row in (ROOT/"examples/vm/opcodes.tsv").read_text().splitlines()[1:]]+["曹操"]
        workload=tmp/"mixed"
        workload.write_bytes((" ".join(pairs)+"\n").encode()*512+b"\xff")
        suffix=(ROOT/"examples/native/static-provider.cao").read_bytes()
        src=tmp/"stress.cao"
        src.write_bytes(("草· ·· 曹草 ·· ··\n"*256).encode()+suffix)
        bind=tmp/"stress.caobind"
        lines=(ROOT/"examples/native/ember-provider.caobind").read_text().splitlines()
        lines[0]="CAO-SOURCE-BIND 1 "+sha256(src.read_bytes()).hexdigest()
        bind.write_text("\n".join(lines)+"\n")
        res={"workload_source_bytes":workload.stat().st_size-1,"source_decoder":{},"samples":{}}
        for label,root in roots.items():
            tool=root/"native-toolchain/linux-x64/native-source-decode"
            out=run([tool],workload.read_bytes())
            res["source_decoder"][label]={"sha256":sha256(tool.read_bytes()).hexdigest(),"primitive_sha256":sha256(out).hexdigest(),"primitive_bytes":len(out),"source_bytes":(root/"source/tools/native-source-decode.cao").stat().st_size,"artifact_bytes":tool.stat().st_size}
        assert res["source_decoder"]["prior"]["primitive_sha256"]==res["source_decoder"]["optimized"]["primitive_sha256"]
        times={label:[] for label in roots}
        for i in range(5):
            for label in (("prior","optimized") if i%2==0 else ("optimized","prior")):
                times[label].append(measured([roots[label]/"native-toolchain/linux-x64/native-source-decode"],workload,tmp))
        for label in roots:
            res["source_decoder"][label]["stage"]=med(times[label])
        for name,source in (("stress",src),("tensor-geometry",ROOT/"examples/native/tensor-geometry.cao"),("static-provider",ROOT/"examples/native/static-provider.cao")):
            result={};times={label:[] for label in roots}
            cnt=tmp/"count";cnt.write_bytes(struct.pack("<H",source.read_text().count("曹操"))+b"\xa3")
            for label,root in roots.items():
                t=root/"native-toolchain/linux-x64"
                primitive=run([t/"native-source-decode"],source.read_bytes()+b"\xff")
                ir=run([t/"native-primitive-fold"],primitive)
                result[label]={"ir_records":count(ir),"ir_bytes":len(ir),"primitive_sha256":sha256(primitive).hexdigest()}
            assert result["prior"]==result["optimized"]
            for i in range(5):
                for label in (("prior","optimized") if i%2==0 else ("optimized","prior")):
                    r=roots[label];t=r/"native-toolchain/linux-x64"
                    times[label].append(measured([r/"native-toolchain/experimental/linux-x64/cao-lower-x64",t,source,cnt],None,tmp))
            for label in roots:
                result[label]["lower"]=med(times[label])
            res["samples"][name]=result
        times={label:[] for label in roots}
        for i in range(3):
            for label in (("prior","optimized") if i%2==0 else ("optimized","prior")):
                r=roots[label]; n=r/"native-toolchain/experimental/linux-x64"
                out=tmp/f"{label}-{i}"
                cmd=[n/"cao-bound-schedule","--native-bound","--provider-object",r,out,src,bind,
                     *[r/"examples/native/provider"/v for v in ("ember.tsv","ember.lock","ember.o","ember-object.lock")]]
                rec=measured(cmd,None,tmp);rec["artifact_bytes"]=out.stat().st_size
                for inp,want in ((b"\x01",bytes.fromhex("4406ffff")),(b"",bytes.fromhex("06ffff"))):
                    assert run([out],inp)==want
                times[label].append(rec)
                if i==0:
                    res["samples"]["stress"][label]["elf_sha256"]=sha256(out.read_bytes()).hexdigest()
        for label in roots:
            res["samples"]["stress"][label]["bound_build"]=med(times[label])
        assert res["samples"]["stress"]["prior"]["elf_sha256"]==res["samples"]["stress"]["optimized"]["elf_sha256"]
        a.receipt.write_text(json.dumps(res,indent=2)+"\n")
        print(json.dumps(res,indent=2),flush=True)

if __name__=="__main__":
    main()
