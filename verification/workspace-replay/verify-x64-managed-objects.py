#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native declared object workspace: fixture assembly/encoding is development-only."""
import hashlib, os, pathlib, subprocess, sys, tempfile
P=pathlib.Path
R=P(__file__).resolve().parents[2]
G1,G2,L1,L2=map(lambda x:P(x).resolve(),sys.argv[1:])
def h(b):return hashlib.sha256(b).hexdigest()
def run(*args,ok=True,inp=b""):
    r=subprocess.run(args,input=inp,capture_output=True,env={"PATH":"/nonexistent"},timeout=1200)
    if (r.returncode==0)!=ok:raise RuntimeError((args,r.returncode,r.stdout,r.stderr))
    return r.stdout
def tree(p):return {str(x.relative_to(p)):x.read_bytes() for x in p.rglob("*") if x.is_file()}
with tempfile.TemporaryDirectory(prefix="cao-managed-x64-") as tmp:
    w=P(tmp);reg=w/"registry";reg.mkdir()
    def assemble(name,text):
        raw=w/(name+".o")
        subprocess.run(["as","--64","-o",raw],input=text,check=True)
        return raw.read_bytes()
    fix=R/"verification/four-object"
    objects=[(x,assemble(x,(fix/(x+".S")).read_bytes())) for x in ("spark","helper","constants")]
    objects.append(("return",assemble("return",(fix/"return.S").read_bytes().replace(b"jmp cao_bias_core",b"jmp extra_1"))))
    for i in (1,2):
        objects.append((f"extra{i}",assemble(f"extra{i}",f".intel_syntax noprefix\n.text\n.globl extra_{i}\nextra_{i}: add eax,1\njmp extra_{i+1}\n".encode())))
    extra3=b".intel_syntax noprefix\n.text\n.globl extra_3\nextra_3: inc dword ptr [rip+extra_counter]\nadd eax,dword ptr [rip+extra_counter]\ninc dword ptr [rip+extra_zero]\nadd eax,dword ptr [rip+extra_zero]\njmp extra_4\n"
    tail=b".intel_syntax noprefix\n.text\n.globl extra_4\nextra_4: jmp cao_bias_core\n.data\n.p2align 4\n.globl extra_counter\nextra_counter: .long 7\n.bss\n.p2align 4\n.globl extra_zero\nextra_zero: .zero 16\n"
    narrow=os.environ.get("CAO_TEST_ABS_NARROW")=="1"
    if narrow:
        extra3=extra3.replace(b"extra_3: ", b"extra_3: cmp byte ptr [rip+.Lsmall],250\njne .Lbad\ncmp word ptr [rip+.Lsigned],-32768\njne .Lbad\n")
        extra3+=b".Lbad: ud2\n.section .rodata,\"a\",@progbits\n.Lsmall: .byte narrow_small\n.data\n.Lsigned: .word narrow_signed\n"
        tail+=b".global narrow_small,narrow_signed\n.set narrow_small,250\n.set narrow_signed,-32768\n"
    objects.append(("extra3",assemble("extra3",extra3)))
    objects.append(("extra4",assemble("extra4",tail)))
    lic=(R/"LICENSE").read_bytes()
    def pack(name,version,items,deps):
        folder=name+"-"+version;p=reg/folder;(p/"fragments").mkdir(parents=True)
        (p/"LICENSE").write_bytes(lic)
        manifest=f"CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\n"
        for entry,data,is_object in items:
            src=p/"fragments"/(entry+".cao")
            if is_object:
                raw=w/"encode.o";raw.write_bytes(data)
                subprocess.run([sys.executable,R/"verification/armrv-pair/emit.py",raw,src],check=True)
            else:src.write_bytes(data)
            manifest+=f"file\tfragment\t{entry}\t{h(src.read_bytes())}\n"
        (p/"fragments"/"obj-untracked.cao").write_bytes(b"not selected")
        (p/"cao.package").write_text(manifest)
        if deps:(p/"cao.deps").write_text("CAO-DEPS\t1\n"+"".join(f"require\t{x}\t^1.0.0\n" for x in deps))
        return f"package\t{name}\t{version}\t{folder}\n"
    app=(R/"examples/native/static-provider.cao").read_bytes()
    extra_graph=[f"meta-{i:04d}" for i in range(max(0,int(os.environ.get("CAO_TEST_GRAPH_COUNT","0"))-6))]
    rows=[pack("app","1.0.0",[("app",app,False)],["pkg-a","pkg-b"]+extra_graph)]
    for i,name in enumerate(extra_graph):
        rows.append(pack(name,"1.0.0",[("ordinary",b" ",False)],extra_graph[i+1:i+2]))
    groups=[("pkg-a",objects[:2],["pkg-c"]),("pkg-b",objects[2:4],["pkg-d"]),("pkg-c",objects[4:6],["pkg-e"]),("pkg-d",objects[6:7],["pkg-e"]),("pkg-e",objects[7:],[])]
    for name,group,deps in groups:
        indexed=[(f"obj-{i:02}-{n}",obj,True) for i,(n,obj) in enumerate(group)]
        rows.append(pack(name,"1.0.0",list(reversed(indexed))+[("ordinary",b"ignored",False)],deps))
    rows.append(pack("unselected","1.0.0",[("obj-unused",objects[0][1],True)],[]))
    registry=reg/"cao.registry";registry.write_text("CAO-REGISTRY\t1\n"+"".join(reversed(rows)))
    ws=w/"workspace";ws.write_text("CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t^1.0.0\nuse\tapp\tfragment\tapp\n")
    bind=R/"examples/native/static-provider.caobind";abi=R/"examples/native/provider/spark.tsv"
    native=L1/"native-toolchain/experimental/linux-x64";target=L1/"native-toolchain/linux-x64"
    aid=w/"id";digest=w/"digest";al=w/"abi.lock"
    digest.write_bytes(run(native/"cao-sha256",target,abi))
    run(native/"cao-abi-envelope",target,abi,aid)
    al.write_bytes(run(native/"cao-sha256",target,abi,"--emit-lock",aid))
    def author(g,l,out,ok=True):
        return run(g/"cao-workspace-build","--sdk-managed-author",g,l,reg,ws,w/out,bind,abi,al,"cao_spark_provider",ok=ok)
    def replay(g,l,out,approved,ok=True,lock=None,cohort=None):
        return run(g/"cao-workspace-build","--sdk-managed-replay",g,l,reg,ws,w/out,bind,abi,al,"cao_spark_provider",lock or w/approved/"cao.resolved",cohort or w/approved/"cao.cohort",ok=ok)
    author(G1,L1,"first")
    print("author",flush=True)
    replay(G2,L2,"second","first")
    assert tree(w/"first")==tree(w/"second")
    out=run(w/"first/app",inp=b"\x01")
    assert out==bytes.fromhex("4106ffff"),out.hex()
    print("G1/G2 actual application",out.hex(),flush=True)
    locked=(w/"first/cao.resolved").read_text()
    assert "unselected" not in locked
    assert sum(x.startswith("package\t") for x in locked.splitlines())==6+len(extra_graph)
    uses=[line.split("\t") for line in locked.splitlines() if line.startswith("use\t")]
    assert len(uses)==9 and [(l[1],l[4]) for l in uses[1:]]==sorted((l[1],l[4]) for l in uses[1:])
    assert len((w/"first/cao.cohort").read_text().splitlines())==23
    # Recheck against explicit raw-object native schedule.
    pair=[]
    for name,obj in objects:
        raw=w/(name+".raw");raw.write_bytes(obj)
        lock=w/(name+".lock")
        lock.write_bytes(run(native/"cao-sha256",target,raw,"--emit-object-lock",aid,digest))
        pair += [raw,lock]
    run(native/"cao-bound-schedule","--native-bound-many",L1,w/"oracle",R/"examples/native/static-provider.cao",bind,abi,al,*pair,"cao_spark_provider")
    assert (w/"oracle").read_bytes()==(w/"first/app").read_bytes()
    # An old approved lock must still replay after adding a newer package.
    rows.append(pack("pkg-e","1.1.0",[("obj-00-extra4",assemble("changed",tail.replace(b".long 7",b".long 9")),True)],[]))
    registry.write_text("CAO-REGISTRY\t1\n"+"".join(rows))
    author(G2,L2,"new")
    replay(G1,L1,"old-after-upgrade","first")
    assert tree(w/"first")==tree(w/"old-after-upgrade")
    replay(G1,L1,"new-replay","new")
    assert tree(w/"new")==tree(w/"new-replay")
    new=run(w/"new/app",inp=b"\x01")
    assert new!=out
    replay(G2,L2,"stale-cohort","first",False,lock=w/"new/cao.resolved")
    assert not (w/"stale-cohort").exists()
    changed=reg/"pkg-e-1.0.0/fragments/obj-00-extra4.cao"
    original=changed.read_bytes();changed.write_bytes(original+b" ")
    replay(G2,L2,"changed","first",False);assert not (w/"changed").exists()
    changed.write_bytes(original)
    # Reject normal range build of object profile and omitted use from lock.
    run(G2/"cao-workspace-build","--sdk-range",G2,reg,ws,w/"ordinary",ok=False)
    bad=w/"bad";bad.write_text("\n".join(locked.splitlines()[:-1])+"\n")
    replay(G2,L2,"missing","first",False,lock=bad)
    assert not (w/"ordinary").exists() and not (w/"missing").exists()
    # Missing graph pin and reordered use rows must fail before object emission.
    lines=locked.splitlines(); bad.write_text("\n".join(x for x in lines if not x.startswith("package\tpkg-e\t"))+"\n")
    replay(G2,L2,"missing-pin","first",False,lock=bad)
    lines[-1],lines[-2]=lines[-2],lines[-1];bad.write_text("\n".join(lines)+"\n")
    replay(G2,L2,"reordered","first",False,lock=bad)
    # A ninth declared object repeats an existing strong symbol; no output.
    ninth=reg/"pkg-e-1.1.0";manifest=ninth/"cao.package"
    original_manifest=manifest.read_text();extra=ninth/"fragments/obj-ninth.cao"
    extra.write_bytes((ninth/"fragments/obj-00-extra4.cao").read_bytes())
    manifest.write_text(original_manifest+f"file\tfragment\tobj-ninth\t{h(extra.read_bytes())}\n")
    author(G2,L2,"nine",False);assert not (w/"nine").exists()
    manifest.write_text(original_manifest);extra.unlink()
    # Existing output is never replaced.
    author(G2,L2,"first",False);assert run(w/"first/app",inp=b"\x01")==out
    if narrow:
        rows.append(pack("pkg-e","1.2.0",[("obj-00-extra4",assemble("bad-narrow",tail.replace(b".set narrow_small,250",b".set narrow_small,256")),True)],[]))
        registry.write_text("CAO-REGISTRY\t1\n"+"".join(rows))
        author(G2,L2,"narrow-overflow",False)
        assert not (w/"narrow-overflow").exists()
        replay(G2,L2,"old-after-overflow","first")
        assert tree(w/"first")==tree(w/"old-after-overflow")
        print("Native workspace ABS8/ABS16 across packages: RO/RW, overflow refused, old lock replayed",flush=True)
    print("managed source 8 objects, deterministic raw parity, old/new lock, eight refusal checks",out.hex(),new.hex(),flush=True)
