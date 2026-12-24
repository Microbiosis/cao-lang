#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native ordinary source workspace lock graph and manifest replay regression."""
import argparse, hashlib, platform, subprocess, tempfile
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument("--target",choices=("x64","arm64","riscv64"),required=True)
locations=p.add_mutually_exclusive_group(required=True)
locations.add_argument("--suite",type=Path)
locations.add_argument("--sdk",type=Path)
p.add_argument("--host-native",action="store_true")
p.add_argument("--qemu-bin-dir",type=Path)
a=p.parse_args()
assert __debug__
sdk=a.sdk.resolve() if a.sdk else a.suite.resolve()/a.target/"g2"
x64=a.target=="x64"
if a.host_native or x64:
    assert {"x86_64":"x64","aarch64":"arm64","riscv64":"riscv64"}.get(platform.machine())==a.target
    q=None
else:
    assert a.qemu_bin_dir
    q=a.qemu_bin_dir.resolve()/("qemu-aarch64" if a.target=="arm64" else "qemu-riscv64")
native=() if x64 else (q,)
runner=() if x64 else ("--runner",q)
integrity=sdk/("cao-integrity" if x64 else "cao-workspace-integrity")
compiler=sdk/("cao" if x64 else "compiler")
replay=sdk/"cao-workspace-replay"
range_tool=sdk/"cao-workspace-range"
build=sdk/"cao-workspace-build"
def h(data):return hashlib.sha256(data).hexdigest()
def run(*cmd,ok=True):
    r=subprocess.run(cmd,env={"PATH":"/nonexistent"},capture_output=True,timeout=180)
    assert (r.returncode==0)==ok,(cmd,r.returncode,r.stderr,r.stdout)
    return r.stdout
def tree(path):return {str(f.relative_to(path)):f.read_bytes() for f in path.rglob("*") if f.is_file()}
for fmt in (1,2):
    with tempfile.TemporaryDirectory(prefix="cao source graph ") as tmp:
        d=Path(tmp);reg=d/"registry";reg.mkdir();ws=d/"workspace"
        pins={};rows=[]
        def package(name,version,folder,code,requires=(),effect="pure"):
            loc=reg/folder;(loc/"fragments").mkdir(parents=True)
            lic=b"test license\n";(loc/"LICENSE").write_bytes(lic)
            data=code.encode("utf-8")+b"\n"
            (loc/"fragments/part.cao").write_bytes(data)
            manifest=f"CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\nfile\tfragment\tpart\t{h(data)}\n"
            (loc/"cao.package").write_text(manifest)
            deps=f"CAO-DEPS\t{fmt}\n"+"".join(f"require\t{k}\t{v}\n" for k,v in requires)
            if fmt==2:deps+=f"effect\tfragment\tpart\t{effect}\n"
            dep_hash="-"
            if requires or fmt==2:
                (loc/"cao.deps").write_text(deps);dep_hash=h(deps.encode())
            pins[name,version]=(["package",name,version,h(manifest.encode()),dep_hash],h(data),loc)
            rows.append(f"package\t{name}\t{version}\t{folder}\n")
        req=[("base","~1.0.0"),("meta","1.0.0+build"),("zero","^0.0.1"),("pre","1.0.0-rc.1")]
        package("app","1.0.0","app","草·？艹",req,"write")
        package("app","2.0.0","app2","草·？艹",req,"write")
        package("base","1.0.1","base","草·",[("leaf","^0.2.1")])
        package("base","1.1.0","base2","草·",[("leaf","^0.2.1")])
        package("meta","1.0.0+build","meta","草·")
        package("meta","1.0.0+other","meta2","草·")
        package("zero","0.0.1","zero","草·")
        package("zero","0.0.2","zero2","草·")
        package("pre","1.0.0-rc.1","pre","草·")
        package("pre","1.0.0","release","草·")
        package("leaf","0.2.2","leaf","草·")
        package("leaf","0.3.0","leaf2","草·")
        package("leaf","0.2.3-rc.1","leaf3","草·")
        package("unused","1.0.0","unused","草·")
        def write_registry(): (reg/"cao.registry").write_text("CAO-REGISTRY\t1\n"+"".join(reversed(rows)))
        write_registry()
        ws.write_text(f"CAO-WORKSPACE\t{fmt}\n"+("allow\twrite\n" if fmt==2 else "")+"require\tapp\t^1.0.0\nuse\tbase\tfragment\tpart\nuse\tapp\tfragment\tpart\n")
        def call(mode,out,lock=None,ok=True):
            if x64:
                args=(build,"--sdk-range" if mode=="range" else "--sdk-locked",sdk,reg,ws)
                extra=() if mode=="range" else (lock,)
            else:
                args=(*native,build,*runner,"--"+mode,replay,compiler,integrity,reg,ws)
                extra=(range_tool,) if mode=="range" else (lock,)
            run(*args,*extra,out,ok=ok)
            if not ok:assert not out.exists()
        first=d/"first";call("range",first)
        assert run(*native,first/"app")==b"2\n"
        original=(first/"cao.resolved").read_text()
        header=original.splitlines()[:2]
        pk=[l.split("\t") for l in original.splitlines() if l.startswith("package\t")]
        uses=[l.split("\t") for l in original.splitlines() if l.startswith("use\t")]
        assert {x[1]:x[2] for x in pk}=={"app":"1.0.0","base":"1.0.1","meta":"1.0.0+build","leaf":"0.2.2","zero":"0.0.1","pre":"1.0.0-rc.1"}
        assert [(x[1],x[4]) for x in uses]==[("base","part"),("app","part")]
        package("leaf","0.2.4","leaf-new","草·");write_registry()
        old=d/"old";call("locked",old,first/"cao.resolved");assert tree(old)==tree(first)
        latest=d/"latest";call("range",latest);assert b"package\tleaf\t0.2.4\t" in (latest/"cao.resolved").read_bytes()
        assert run(*native,latest/"app")==b"2\n"
        bad=d/"bad.lock";out=d/"absent"
        refused=0
        def deny(packages,entries):
            global refused
            bad.write_text("\n".join(header+["\t".join(x) for x in sorted(packages,key=lambda x:x[1])]+["\t".join(x) for x in entries])+"\n")
            call("locked",out,bad,ok=False)
            refused+=1
        deny([x for x in pk if x[1]!="meta"],uses)
        deny(pk+[pins["unused","1.0.0"][0]],uses)
        for n,v in (("app","2.0.0"),("base","1.1.0"),("leaf","0.3.0"),("leaf","0.2.3-rc.1"),("meta","1.0.0+other"),("zero","0.0.2"),("pre","1.0.0")):
            pin,digest,_=pins[n,v]
            deny([pin if x[1]==n else x for x in pk],
                 [["use",n,v,"fragment",x[4],digest] if x[1]==n else x for x in uses])
        deny(pk,uses[::-1]);deny(pk,uses[:1]);deny(pk,uses+uses[:1])
        # A lock with genuine hashes for undeclared bytes must not authorize them.
        app=pins["app","1.0.0"][2]
        fragment=app/"fragments/part.cao";original_fragment=fragment.read_bytes()
        fragment.write_bytes(original_fragment+"草·\n".encode())
        deny(pk,[x[:-1]+[h(fragment.read_bytes())] if x[1]=="app" else x for x in uses])
        fragment.write_bytes(original_fragment)
        (app/"fragments/hidden.cao").write_bytes(original_fragment)
        deny(pk,[x[:4]+["hidden",h(original_fragment)] if x[1]=="app" else x for x in uses])
        meta=pins["meta","1.0.0+build"][2]
        manifest=meta/"cao.package";saved=manifest.read_bytes()
        manifest.write_bytes(saved.replace(b"package\tmeta\t",b"package\tother\t"))
        deny([x[:3]+[h(manifest.read_bytes()),x[4]] if x[1]=="meta" else x for x in pk],uses)
        manifest.write_bytes(saved)
        dep=meta/"cao.deps";saved=dep.read_bytes() if dep.exists() else None
        for suffix in ("require\tapp\t^1.0.0\n","require\tmissing\t1.0.0\n","require\tleaf\t^0.2.1-rc.1\n","invalid\n"):
            dep.write_text(f"CAO-DEPS\t{fmt}\n"+suffix)
            deny([x[:-1]+[h(dep.read_bytes())] if x[1]=="meta" else x for x in pk],uses)
        if saved is None:dep.unlink()
        else:dep.write_bytes(saved)
        once=d/"old-again";call("locked",once,first/"cao.resolved")
        assert tree(once)==tree(first) and run(*native,once/"app")==b"2\n"
        assert refused==19 and not list(d.rglob("*.cao-replay.*"))
        print(a.target,"workspace",fmt,"19 refusals, original/range/locked app 2; exact old lock preserved after newer version",flush=True)
