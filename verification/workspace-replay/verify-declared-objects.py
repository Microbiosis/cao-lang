#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""ARM/RV object workspace discovers manifest-declared fragments from resolved packages."""
import argparse, hashlib, struct, subprocess, sys, tempfile, shutil, platform
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "verification/armrv-trio/fixtures"
EMIT = ROOT / "verification/armrv-pair/emit.py"
ABI = b"cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n"
P=argparse.ArgumentParser(description=__doc__)
P.add_argument("qemu_bin_dir", type=Path,nargs="?")
P.add_argument("--host-native", action="store_true")
P.add_argument("--suite", type=Path, required=True)
P.add_argument("--target", choices=["arm64","riscv64"])
P.add_argument("--auto-roles",action="store_true",help="one explicit app; infer ABI roles from discovered independent ELF objects")
P.add_argument("--resolve-only",action="store_true",help="fast metadata and limit regression, does not count as executable acceptance")
P.add_argument("--fresh-smoke",action="store_true",help="build and run one declaration-driven object workspace")
P.add_argument("--legacy-smoke",action="store_true",help="rebuild and run the same fixture through the ordinary explicit-use profile")
a=P.parse_args()
assert __debug__
assert not(a.auto_roles and a.legacy_smoke)
def h(x):return hashlib.sha256(x).hexdigest()
def run(*cmd,inp=b"",ok=True):
    r=subprocess.run(cmd,input=inp,capture_output=True,timeout=900,env={"PATH":"/nonexistent"})
    assert r.returncode==(0 if ok else 1),(cmd,r.returncode,r.stderr)
    return r.stdout
def tree(p):return {str(x.relative_to(p)):x.read_bytes() for x in p.rglob("*") if x.is_file()}
target=a.target
if a.host_native:
    assert not a.qemu_bin_dir and sys.platform=="linux"
    actual={"aarch64":"arm64","riscv64":"riscv64"}.get(platform.machine())
    assert actual and (not target or target==actual)
    target=actual
else:
    assert a.qemu_bin_dir and target
tag,isa,m=("arm","aarch64",183) if target=="arm64" else ("rv","riscv64",243)
q=None if a.host_native else a.qemu_bin_dir.resolve()/f"qemu-{isa}"
sdk=a.suite.resolve()/target/"g2"
entry=(sdk/"cao-workspace-sdk",) if q is None else (q,sdk/"cao-workspace-sdk","--runner",q)
native=() if q is None else (q,)
with tempfile.TemporaryDirectory(prefix="cao object discovery ") as tmp:
    d=Path(tmp);reg=d/"registry";reg.mkdir();ws=d/"workspace";abi=d/"abi";abi.write_bytes(ABI)
    std=("z-math","obj-native") if a.auto_roles else ("stdlib","emit")
    provider=("a-service","obj-native") if a.auto_roles else ("provider","emit")
    base={
        ("app","emit"):(FIX/f"{tag}-app-data-origin.o").read_bytes(),
        std:(FIX/f"{tag}-stdlib-data-origin.o").read_bytes(),
        provider:(FIX/f"{tag}-provider-dataonly-entry.o").read_bytes(),
        ("helper","obj-code"):(FIX/f"{tag}-provider-dataonly-helper.o").read_bytes(),
        ("helper","obj-extra"):(FIX/f"{tag}-provider-dataonly-extra.o").read_bytes(),
        ("constants","obj-data"):(FIX/f"{tag}-provider-dataonly-constants.o").read_bytes(),
        ("state","obj-data"):(FIX/f"{tag}-provider-dataonly-state.o").read_bytes(),
    }
    deps={"app":[std[0],provider[0]],std[0]:["state"],provider[0]:["helper","constants"],
          "helper":["constants","state"],"constants":["state"],"state":[]}
    license_bytes=(ROOT/"LICENSE").read_bytes()
    def pack(name,version,folder,fragments):
        p=reg/folder;(p/"fragments").mkdir(parents=True);(p/"LICENSE").write_bytes(license_bytes)
        manifest=f"CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(license_bytes)}\n"
        sources={}
        for fragment,obj in fragments:
            raw=d/f"{folder}-{fragment}.o";raw.write_bytes(obj)
            src=p/"fragments"/f"{fragment}.cao"
            subprocess.run([sys.executable,EMIT,raw,src],check=True)
            sources[name,fragment]=src.read_bytes()
            manifest+=f"file\tfragment\t{fragment}\t{h(src.read_bytes())}\n"
        # Non-object declarations and untracked obj-* files must NOT be selected.
        ignored=p/"fragments"/"ordinary.cao";ignored.write_bytes(b"invalid ordinary fragment")
        (p/"fragments"/"obj-untracked.cao").write_bytes(b"not in manifest")
        manifest+=f"file\tfragment\tordinary\t{h(ignored.read_bytes())}\n"
        (p/"cao.package").write_text(manifest)
        if deps[name]:(p/"cao.deps").write_text("CAO-DEPS\t1\n"+"".join(f"require\t{x}\t^1.0.0\n" for x in deps[name]))
        return sources
    sources={}
    for name in deps:
        # Reverse declaration order so helper receives obj-extra before obj-code.
        # Canonical selection must nevertheless be lexicographic.
        fragments=[(f,x) for (n,f),x in reversed(list(base.items())) if n==name]
        sources.update(pack(name,"1.0.0",name,fragments))
    # An available but unreachable package must not participate, even when
    # it contains an object fragment; only the resolved graph is searched.
    deps["unreachable"]=[]
    pack("unreachable","1.0.0","unreachable",[("obj-unused",base["state","obj-data"])])
    # Registry order is deliberately not the canonical order.
    rows=[f"package\t{name}\t1.0.0\t{name}\n" for name in reversed(deps)]
    registry="CAO-REGISTRY\t1\n"+"".join(rows);(reg/"cao.registry").write_text(registry)
    roles=[("app","emit"),std,provider]
    explicit=roles[:1] if a.auto_roles else roles
    order=explicit+sorted(set(base)-set(explicit))
    link_order=roles+sorted(set(base)-set(roles))
    spec="CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t^1.0.0\n"+"".join(f"use\t{n}\tfragment\t{f}\n" for n,f in explicit)
    ws.write_text(spec)
    if a.resolve_only:
        result=d/"resolved";run(*entry,"--resolve",sdk,reg,ws,result)
        lock=(result/"cao.resolved").read_text()
        uses=[x.split("\t") for x in lock.splitlines() if x.startswith("use\t")]
        assert [(x[1],x[4]) for x in uses]==order
        assert [x[5] for x in uses]==[h(sources[k]) for k in order]
        assert "package\tunreachable\t" not in lock
        manifest=reg/"helper/cao.package";added=[]
        for i in range(10):
            frag=f"obj-z{i}";emit=sources["helper","obj-extra"]
            (reg/"helper/fragments"/f"{frag}.cao").write_bytes(emit)
            added.append(f"file\tfragment\t{frag}\t{h(emit)}\n")
        with manifest.open("a") as f:f.writelines(added)
        wide=d/"wide";run(*entry,"--resolve",sdk,reg,ws,wide)
        rows=[x.split("\t") for x in (wide/"cao.resolved").read_text().splitlines() if x.startswith("use\t")]
        assert len(rows)==17 and [(x[1],x[4]) for x in rows]==explicit+sorted(set(base)-set(explicit)|{("helper",f"obj-z{i}") for i in range(10)})
        print(target,"resolve-only: sorted manifest discovery; unreachable/untracked excluded, 17-object metadata accepted",flush=True)
        sys.exit(0)
    def fresh(out,ok=True):run(*entry,"--fresh",sdk,reg,ws,abi,out,ok=ok)
    def replay(lock,out,ok=True):run(*entry,"--replay",sdk,reg,ws,lock,out,ok=ok)
    def approved(lock,out,ok=True):run(*entry,"--build-locked",sdk,reg,ws,lock,abi,out,ok=ok)
    def oracle(out,want,version,ss,objs):
        lock=(out/"cao.resolved").read_bytes()
        uses=[x.decode().split("\t") for x in lock.splitlines() if x.startswith(b"use\t")]
        assert [(x[1],x[4]) for x in uses]==order
        assert [x[5] for x in uses]==[h(ss[k]) for k in order]
        assert f"package\tstate\t{version}\t".encode() in lock
        assert sum(x.startswith(b"package\thelper\t") for x in lock.splitlines())==1
        assert not any(x.startswith(b"package\tunreachable\t") for x in lock.splitlines())
        stdrec=(out/"stdlib.cbl3").read_bytes()
        smagic,sarch,srole,ssl,sal,sol=struct.unpack_from("<4sIIIII",stdrec)
        assert (smagic,sarch,srole,ssl,sal,sol)==(b"CBL3",m,2,len(ss[std]),len(ABI),len(objs[std]))
        assert stdrec[216:]==ss[std]+ABI+objs[std]
        rec=(out/"provider.cbl3").read_bytes()
        magic,arch,role,sl,al,ol=struct.unpack_from("<4sIIIII",rec)
        assert (magic,arch,role)==(b"CBL3",m,3)
        source=b"CMS1"+struct.pack("<I",len(link_order)-2)+b"".join(struct.pack("<I",len(ss[k]))+h(ss[k]).encode() for k in link_order[2:])
        obj=b"CMR1"+struct.pack("<I",len(link_order)-2)+b"".join(struct.pack("<I",len(objs[k]))+objs[k] for k in link_order[2:])
        assert (sl,al,ol)==(len(source),len(ABI),len(obj))
        assert rec[24:216]==b"".join(h(x).encode() for x in (source,ABI,obj))
        assert rec[216:]==source+ABI+obj
        assert run(*native,out/"app",inp=struct.pack("<HH",9,10))==struct.pack("<H",want)
    if a.legacy_smoke:
        ws.write_text("CAO-WORKSPACE\t1\nrequire\tapp\t^1.0.0\n"+"".join(f"use\t{n}\tfragment\t{f}\n" for n,f in order))
        legacy=d/"legacy";fresh(legacy);oracle(legacy,89,"1.0.0",sources,base)
        print(target,"ordinary explicit-use profile still builds seven objects and runs 89",flush=True)
        sys.exit(0)
    first=d/"first";fresh(first);oracle(first,89,"1.0.0",sources,base)
    if a.auto_roles:print(target,"first auto-role build passed 89",flush=True)
    if a.fresh_smoke:
        print(target,"declaration-driven seven-object workspace built and ran 89",flush=True)
        sys.exit(0)
    original=tree(first)
    # A reordered registry resolves the same graph, lock, plan, object and executable.
    (reg/"cao.registry").write_text("CAO-REGISTRY\t1\n"+"".join(reversed(rows)))
    reordered=d/"reordered";fresh(reordered);assert tree(reordered)==original
    # Upgrade only the state package; the old pin must reconstruct the original.
    leaf=bytearray(base["state","obj-data"]);sh=struct.unpack_from("<Q",leaf,40)[0]
    sections=[struct.unpack_from("<IIQQQQIIQQ",leaf,sh+i*64) for i in range(struct.unpack_from("<H",leaf,60)[0])]
    dat=[x for x in sections if x[1:3]==(1,3) and x[5]];assert len(dat)==1
    at=dat[0][4];assert struct.unpack_from("<I",leaf,at)[0]==11
    struct.pack_into("<I",leaf,at,12)
    upgraded=base|{("state","obj-data"):bytes(leaf)}
    updated_sources=sources|pack("state","1.1.0","state-next",[("obj-data",bytes(leaf))])
    (reg/"cao.registry").write_text(registry+"package\tstate\t1.1.0\tstate-next\n")
    next_out=d/"next";fresh(next_out);oracle(next_out,90,"1.1.0",updated_sources,upgraded)
    new=tree(next_out);replayed=d/"replay";replay(next_out,replayed)
    assert tree(replayed)=={k:v for k,v in new.items() if not k.endswith(".cbl3")}
    old=d/"old";approved(first,old);assert tree(old)==original
    if a.auto_roles:print(target,"auto-role upgrade/replay/old lock passed 89 -> 90 -> 89",flush=True)
    # Mutated lock rows cannot omit, reorder, add or substitute discovered objects.
    bad=d/"bad"
    for kind in ("omit","reorder","duplicate","digest"):
        damaged=d/("bad-"+kind);shutil.copytree(next_out,damaged)
        lock=damaged/"cao.resolved";lines=lock.read_bytes().splitlines(keepends=True)
        use=[i for i,x in enumerate(lines) if x.startswith(b"use\t")]
        if kind=="omit":del lines[use[-1]]
        elif kind=="reorder":lines[use[-1]],lines[use[-2]]=lines[use[-2]],lines[use[-1]]
        elif kind=="duplicate":lines.append(lines[use[-1]])
        else:
            fields=lines[use[-1]].rstrip(b"\n").split(b"\t");fields[-1]=b"0"*64
            lines[use[-1]]=b"\t".join(fields)+b"\n"
        lock.write_bytes(b"".join(lines));approved(damaged,bad,ok=False);assert not bad.exists()
    # A forged graph with matching actual manifest/object hashes must also
    # fail through the public authoring route, before a new executable.
    lines=(next_out/"cao.resolved").read_text().splitlines()
    header=lines[:2];packages=[x for x in lines[2:] if x.startswith("package\t")]
    uses=[x for x in lines[2:] if x.startswith("use\t")]
    src=reg/"unreachable"
    extra=f"package\tunreachable\t1.0.0\t{h((src/'cao.package').read_bytes())}\t-"
    extra_use=f"use\tunreachable\t1.0.0\tfragment\tobj-unused\t{h((src/'fragments/obj-unused.cao').read_bytes())}"
    for kind,pk,us in (
        ("insert",packages+[extra],uses+[extra_use]),
        ("omit",[x for x in packages if not x.startswith("package\tconstants\t")],[x for x in uses if not x.startswith("use\tconstants\t")])):
        forged=d/("forged-"+kind);forged.mkdir()
        (forged/"cao.resolved").write_text("\n".join(header+sorted(pk)+us)+"\n")
        approved(forged,bad,ok=False);assert not bad.exists()
    # Explicit extra use rows are disallowed in the object discovery profile.
    ws.write_text(spec+"use\thelper\tfragment\tobj-code\n")
    fresh(bad,ok=False);assert not bad.exists()
    ws.write_text(spec)
    # Source-only compilation is not an object workspace path.
    run(*entry,"--source",sdk,reg,ws,bad,ok=False);assert not bad.exists()
    run(*entry,"--source-locked",sdk,reg,ws,next_out,bad,ok=False);assert not bad.exists()
    # Change a declared source while retaining its manifest/lock; fail closed.
    src=reg/"state-next/fragments/obj-data.cao";src.write_bytes(src.read_bytes()+b" ")
    approved(next_out,bad,ok=False);assert not bad.exists()
    src.write_bytes(updated_sources["state","obj-data"])
    # The old 17-object count refusal is gone. This deliberately duplicates
    # strong ELF definitions, so metadata succeeds but actual linking fails.
    manifest=reg/"helper/cao.package";original_manifest=manifest.read_text()
    extra=[]
    for i in range(10):
        name=f"obj-z{i}"
        p=reg/"helper/fragments"/f"{name}.cao"
        emit=updated_sources["helper","obj-extra"];p.write_bytes(emit)
        extra.append(f"file\tfragment\t{name}\t{h(emit)}\n")
    manifest.write_text(original_manifest+"".join(extra))
    fresh(bad,ok=False);assert not bad.exists()
    manifest.write_text(original_manifest)
    if a.auto_roles:
        # An independent additional provider is not an acceptable second ABI owner.
        extra=reg/"helper/fragments/obj-duplicate.cao";extra.write_bytes(sources[provider])
        with manifest.open("a") as f:f.write(f"file\tfragment\tobj-duplicate\t{h(extra.read_bytes())}\n")
        fresh(bad,ok=False);assert not bad.exists()
        manifest.write_text(original_manifest);extra.unlink()
        # A reachable package without its declared stdlib object cannot be
        # silently replaced by the first other dependency.
        mpath=reg/std[0]/"cao.package";original_std=mpath.read_text()
        mpath.write_text("".join(line for line in original_std.splitlines(keepends=True) if not line.startswith(f"file\tfragment\t{std[1]}\t")))
        fresh(bad,ok=False);assert not bad.exists();mpath.write_text(original_std)
        print(target,"auto roles: duplicate provider and missing stdlib refused; canonical lock order differs from link order",flush=True)
    assert tree(first)==original and tree(next_out)==new
    print(target,"object discovery: six reachable packages, seven fragments sorted; 89 -> 90, old lock 89; registry reorder, exact replay, eleven negative cases; untracked/unreachable fragments excluded",flush=True)
