#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate a pinned object dependency graph without solving newer versions."""
import argparse, hashlib, platform, subprocess, sys, tempfile
from pathlib import Path

P=argparse.ArgumentParser(description=__doc__)
P.add_argument("qemu_bin_dir",type=Path,nargs="?")
P.add_argument("--host-native",action="store_true")
P.add_argument("--suite",type=Path,required=True)
P.add_argument("--target",choices=("arm64","riscv64"))
a=P.parse_args();assert __debug__
t=a.target
if a.host_native:
    actual={"aarch64":"arm64","riscv64":"riscv64"}.get(platform.machine())
    assert actual and sys.platform=="linux" and not a.qemu_bin_dir and (not t or t==actual)
    t=actual
else:assert t and a.qemu_bin_dir
q=None if a.host_native else a.qemu_bin_dir.resolve()/("qemu-aarch64" if t=="arm64" else "qemu-riscv64")
native=() if q is None else (q,)
runner=() if q is None else ("--runner",q)
sdk=a.suite.resolve()/t/"g2"
def h(x):return hashlib.sha256(x).hexdigest()
def run(*cmd,ok=True):
    r=subprocess.run(cmd,capture_output=True,env={"PATH":"/nonexistent"},timeout=120)
    assert r.returncode==(0 if ok else 1),(cmd,r.returncode,r.stderr)
    return r.stdout
def tree(p):return {str(x.relative_to(p)):x.read_bytes() for x in p.rglob("*") if x.is_file()}
with tempfile.TemporaryDirectory(prefix="cao pinned graph ") as tmp:
    d=Path(tmp);reg=d/"registry";reg.mkdir();ws=d/"workspace"
    pins={};rows=[]
    def package(name,ver,folder,fragments,requires=()):
        p=reg/folder;(p/"fragments").mkdir(parents=True)
        license_bytes=b"test license\n";(p/"LICENSE").write_bytes(license_bytes)
        manifest=f"CAO-PACKAGE\t1\npackage\t{name}\t{ver}\nlicense\t{h(license_bytes)}\n"
        files={}
        for f in fragments:
            data=("草·\n"+name+ver+f).encode()
            # Replay only stages and hashes this fixture, not compiles it.
            (p/"fragments"/f"{f}.cao").write_bytes(data)
            files[f]=h(data);manifest+=f"file\tfragment\t{f}\t{files[f]}\n"
        (p/"cao.package").write_text(manifest)
        dep="CAO-DEPS\t1\n"+"".join(f"require\t{k}\t{v}\n" for k,v in requires)
        dep_hash="-"
        if requires:(p/"cao.deps").write_text(dep);dep_hash=h(dep.encode())
        pin=["package",name,ver,h(manifest.encode()),dep_hash]
        pins[name,ver]=(pin,files,p)
        rows.append(f"package\t{name}\t{ver}\t{folder}\n")
    deps=[("stdlib","~1.0.0"),("provider","^1.0.0"),("meta","1.0.0+build"),("zero","^0.0.1"),("pre","1.0.0-rc.1")]
    package("app","1.0.0","app",["emit"],deps)
    package("app","2.0.0","app2",["emit"],deps)
    package("stdlib","1.0.1","std",["emit"])
    package("stdlib","1.1.0","std2",["emit"])
    package("provider","1.0.0","provider",["emit"],[("leaf","^0.2.1")])
    package("meta","1.0.0+build","meta",["ordinary"])
    package("meta","1.0.0+other","meta-other",["ordinary"])
    package("leaf","0.2.2","leaf",["obj-leaf"])
    package("leaf","0.3.0","leaf-out",["obj-leaf"])
    package("leaf","0.2.3-rc.1","leaf-pre",["obj-leaf"])
    package("zero","0.0.1","zero",["ordinary"])
    package("zero","0.0.2","zero-out",["ordinary"])
    package("pre","1.0.0-rc.1","pre",["ordinary"])
    package("pre","1.0.0","pre-release",["ordinary"])
    package("unused","1.0.0","unused",["ordinary"])
    package("unused-obj","1.0.0","unused-obj",["obj-extra"])
    def registry(): (reg/"cao.registry").write_text("CAO-REGISTRY\t1\n"+"".join(reversed(rows)))
    registry()
    ws.write_text("CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t^1.0.0\nuse\tapp\tfragment\temit\nuse\tstdlib\tfragment\temit\nuse\tprovider\tfragment\temit\n")
    good=d/"resolved"
    run(*native,sdk/"cao-workspace-sdk",*runner,"--resolve",sdk,reg,ws,good)
    original=(good/"cao.resolved").read_text()
    header=original.splitlines()[:2]
    pk=[l.split("\t") for l in original.splitlines() if l.startswith("package\t")]
    uses=[l.split("\t") for l in original.splitlines() if l.startswith("use\t")]
    assert {x[1]:x[2] for x in pk}=={"app":"1.0.0","stdlib":"1.0.1","provider":"1.0.0","meta":"1.0.0+build","leaf":"0.2.2","zero":"0.0.1","pre":"1.0.0-rc.1"}
    assert [(x[1],x[4]) for x in uses]==[("app","emit"),("stdlib","emit"),("provider","emit"),("leaf","obj-leaf")]
    def author(packages,entries,path):
        path.write_text("\n".join(header+["\t".join(x) for x in sorted(packages,key=lambda x:x[1])]+["\t".join(x) for x in entries])+"\n")
    def replay(lock,out,ok=True):
        run(*native,sdk/"cao-workspace-replay",*runner,"--locked",sdk/"cao-workspace-integrity",reg,ws,lock,out,ok=ok)
        if not ok:assert not out.exists()
    bad=d/"bad.lock";out=d/"absent"
    def deny(packages,entries):
        author(packages,entries,bad);replay(bad,out,False)
    def substitute(name,version):
        pin,files,_=pins[name,version]
        p=[pin if x[1]==name else x for x in pk]
        u=[["use",name,version,"fragment",x[4],files[x[4]]] if x[1]==name else x for x in uses]
        deny(p,u)
    # Valid old pinned graph retains selection despite later eligible registry release.
    package("leaf","0.2.4","leaf-new",["obj-leaf"]);registry()
    replay(good/"cao.resolved",d/"old")
    assert tree(d/"old")==tree(good/"plan")
    latest=d/"latest";run(*native,sdk/"cao-workspace-sdk",*runner,"--resolve",sdk,reg,ws,latest)
    assert b"package\tleaf\t0.2.4\t" in (latest/"cao.resolved").read_bytes()
    # Missing reachable metadata-only pin, extra unrelated metadata pin,
    # and extra unrelated object pin with internally consistent use/hash.
    deny([x for x in pk if x[1]!="meta"],uses)
    deny(pk+[pins["unused","1.0.0"][0]],uses)
    extra_pin,extra_files,_=pins["unused-obj","1.0.0"]
    deny(pk+[extra_pin],uses+[["use","unused-obj","1.0.0","fragment","obj-extra",extra_files["obj-extra"]]])
    # Version mismatch attacks use a valid real package and valid file/manifest hashes.
    for n,v in [("app","2.0.0"),("stdlib","1.1.0"),("leaf","0.3.0"),("leaf","0.2.3-rc.1"),("meta","1.0.0+other"),("zero","0.0.2"),("pre","1.0.0")]:substitute(n,v)
    # Update a pinned dependency digest to an internally valid but cyclic graph.
    meta=pins["meta","1.0.0+build"][2]
    for text in ("CAO-DEPS\t1\nrequire\tapp\t^1.0.0\n",
                 "CAO-DEPS\t1\nrequire\tmissing\t1.0.0\n",
                 "CAO-DEPS\t1\nrequire\tleaf\t^0.2.1-rc.1\n",
                 "CAO-DEPS\t1\ninvalid\n"):
        (meta/"cao.deps").write_text(text)
        updated=[x[:-1]+[h(text.encode())] if x[1]=="meta" else x for x in pk]
        deny(updated,uses)
    (meta/"cao.deps").unlink()
    # Reachable graph is still exactly replayable after rejection attempts.
    replay(good/"cao.resolved",d/"old-again");assert tree(d/"old-again")==tree(good/"plan")
    assert not list(d.glob("*.cao-replay.*"))
    print(t,"pinned graph: 14 internally consistent or malformed graph mutations refused; valid old pin byte-identical after new eligible version",flush=True)
