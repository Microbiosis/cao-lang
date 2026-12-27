#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""ARM64/RV64 standard-library integer exports, locked SDK and two-generation object emitters."""
import argparse, hashlib, json, os, shutil, struct, subprocess, tempfile, sys
from pathlib import Path
here=Path(__file__).resolve().parent
repo=here.parents[1]
sys.path.insert(0,str(repo/"verification"))
from integer_cases import cases as integer_cases, results, METHODS
ap=argparse.ArgumentParser()
ap.add_argument("qemu_bin_dir",type=Path)
ap.add_argument("--target",choices=("arm64","riscv64"),required=True)
ap.add_argument("--receipt",type=Path)
ap.add_argument("--direct-only",action="store_true",help="verify the native CBL3 lock/link entry without the slower managed SDK suite")
ap.add_argument("--compiler-pair",type=Path,help="use already rebuilt native x86-64 g1 and g2")
ap.add_argument("--cross-rebuild",action="store_true",help="rebuild two x86-64 compiler generations, cross-emit the target object, and use unchanged target SDK")
ap.add_argument("--previous-package",type=Path)
ap.add_argument("--previous-app-source",type=Path)
args=ap.parse_args()
assert bool(args.previous_package)==bool(args.previous_app_source)
if not __debug__:ap.error("acceptance requires assertions")
t=args.target
tag,isa,mid=("arm","aarch64",183) if t=="arm64" else ("rv","riscv64",243)
q=args.qemu_bin_dir.resolve()/("qemu-"+isa)
env={"PATH":"/nonexistent"}
if args.compiler_pair:args.cross_rebuild=True
sdk=repo/f"native-toolchain/experimental/linux-{t}"
boot=repo/f"bootstrap/linux-{t}/cao"
std=repo/f"stdlib/native/armrv/linux-{t}"
appsrc=here/"fixtures"/f"{tag}-app-integer-object.cao"
provider=here/"fixtures"/f"{tag}-provider-stdlib-object.cao"
abi=b"cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n"
def sha(b):return hashlib.sha256(b).hexdigest()
def run(exe,*argv,data=b"",rc=0):
    r=subprocess.run([q,exe,*argv],input=data,capture_output=True,env=env,timeout=1200)
    assert r.returncode==rc,(str(exe),argv,r.returncode,r.stderr[:200],r.stdout[:100])
    return r.stdout
def expect(x,y,bias,legacy=False):
    values=[]
    for i,(value,status,rem) in enumerate(results(x,y)[:17] if legacy else results(x,y)):
        values.extend((value,status))
        if i in (10,11):values.append(rem)
    return struct.pack("<37H" if legacy else "<47H",*values,(x+bias)&65535)
def package(reg,folder,name,version,src,deps=()):
    d=reg/folder;(d/"fragments").mkdir(parents=True)
    lic=(repo/"LICENSE").read_bytes();(d/"LICENSE").write_bytes(lic)
    (d/"fragments/obj-main.cao").write_bytes(src)
    (d/"cao.package").write_text(f"CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{sha(lic)}\nfile\tfragment\tobj-main\t{sha(src)}\n")
    if deps:(d/"cao.deps").write_text("CAO-DEPS\t1\n"+"".join(f"require\t{n}\t{v}\n" for n,v in deps))
    return f"package\t{name}\t{version}\t{folder}\n"
def edit_bias(raw,value):
    b=bytearray(raw);sh=struct.unpack_from("<Q",b,40)[0];n=struct.unpack_from("<H",b,60)[0]
    sections=[struct.unpack_from("<IIQQQQIIQQ",b,sh+64*i) for i in range(n)]
    strings=sections[struct.unpack_from("<H",b,62)[0]];names=b[strings[4]:strings[4]+strings[5]]
    ro=[s for s in sections if names[s[0]:].split(b"\0",1)[0]==b".rodata"];assert len(ro)==1 and ro[0][5]==4
    struct.pack_into("<I",b,ro[0][4],value);return bytes(b)
def emitter(data):
    current=0;lines=[]
    for byte in data:
        delta=(byte-current+128)%256-128
        q,r=divmod(abs(delta),16);a,b=divmod(r,10)
        op=("曹草","曹·","草·") if delta>=0 else ("操草","操·","草艹")
        lines.append(op[0]*q+op[1]*a+op[2]*b+"·艹");current=byte
    return ("\n".join(lines)+"\n").encode()
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp);g1=d/"g1";g2=d/"g2"
    def compile_host(*cmd):
        r=subprocess.run(cmd,capture_output=True,env=env,timeout=300)
        assert r.returncode==0,(cmd,r.returncode,r.stderr)
    if args.compiler_pair:
        g1=args.compiler_pair.resolve()/"g1";g2=args.compiler_pair.resolve()/"g2"
        assert g1.read_bytes()==(repo/"bootstrap/linux-x64/cao").read_bytes()
    elif args.cross_rebuild:
        compile_host(repo/"bootstrap/linux-x64/cao",repo/"source/compiler.cao",g1)
        compile_host(g1,repo/"source/compiler.cao",g2)
    else:
        run(boot,repo/"source/compiler.cao",g1);run(g1,repo/"source/compiler.cao",g2)
    assert g1.read_bytes()==g2.read_bytes()
    src=std/"fragments/obj-number.cao";objects=[]
    for gen,compiler in enumerate((g1,g2),1):
        out=d/f"number-{gen}"
        if args.cross_rebuild:compile_host(compiler,"linux-"+t,src,out)
        else:run(compiler,src,out)
        objects.append(run(out))
    assert objects[0]==objects[1]
    if args.direct_only:
        link=sdk/"cao-prel-link-trio"
        app=(here/"fixtures"/f"{tag}-app-integer.o").read_bytes()
        prov=(here/"fixtures"/f"{tag}-provider-stdlib.o").read_bytes()
        def author(role,source,obj):
            parts=(source,abi,obj)
            return run(link,"--author-"+role,data=struct.pack("<4sIII",b"CBI3",*map(len,parts))+b"".join(parts))
        a=author("app",appsrc.read_bytes(),app)
        b=author("stdlib",src.read_bytes(),objects[0])
        c=author("provider",provider.read_bytes(),prov)
        upgraded=edit_bias(prov,24)
        n=author("provider",emitter(upgraded),upgraded)
        original=run(link,data=a+b+c)
        changed=run(link,data=a+b+n)
        assert original!=changed and original==run(link,data=a+b+c)
        test=d/"app";checks=0
        cases=integer_cases()
        for image,bias in ((original,23),(changed,24),(original,23)):
            test.write_bytes(image);test.chmod(0o700)
            for x,y in cases:
                assert run(test,data=struct.pack("<HH",x,y))==expect(x,y,bias),(t,x,y)
                checks+=1
        run(test,data=b"",rc=1)
        run(link,data=a+b+c[:-len(prov)]+upgraded,rc=1)
        old=author("stdlib",(here/"fixtures"/f"{tag}-stdlib-object.cao").read_bytes(),(here/"fixtures"/f"{tag}-stdlib.o").read_bytes())
        run(link,data=a+old+c,rc=1)
        result={"target":t,"runtime":"qemu-user","compiler_rebuild_host":"linux-x64" if args.cross_rebuild else "linux-"+t,"compiler_generations_identical":True,"object_generations_identical":True,"number_object_sha256":sha(objects[0]),"operations":METHODS,"application_comparisons":checks,"scalar_comparisons":checks*len(METHODS),"provider_upgrade_and_old_lock":True,"negative_cases":3,"path_empty":True,"fixed_trio_abi":True,"managed_workspace_verified":False}
        if args.receipt:args.receipt.write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result));raise SystemExit(0)
    # Real published package, not built-in fixture substitution.
    reg=d/"registry";reg.mkdir();shutil.copytree(std,reg/"number")
    rows="CAO-REGISTRY\t1\npackage\tcao-number\t1.3.0\tnumber\n"
    rows+=package(reg,"app","integer-app","1.0.0",appsrc.read_bytes(),[("cao-number","1.3.0"),("integer-provider","^1.0.0")])
    rows+=package(reg,"provider","integer-provider","1.0.0",provider.read_bytes(),[("cao-number","1.3.0")])
    registry=reg/"cao.registry";registry.write_text(rows)
    ws=d/"workspace";ws.write_text("CAO-OBJECT-WORKSPACE\t1\nrequire\tinteger-app\t1.0.0\nuse\tinteger-app\tfragment\tobj-main\n")
    contract=d/"abi";contract.write_bytes(abi)
    stage=d/"sdk";stage.mkdir()
    shutil.copy2(boot if args.cross_rebuild else g2,stage/"compiler")
    for name in ("cao-workspace-sdk","cao-workspace-build","cao-workspace-integrity","cao-workspace-replay","cao-workspace-range","cao-prel-link-trio"):shutil.copy2(sdk/name,stage/name)
    entry=stage/"cao-workspace-sdk"
    cmd=("--runner",q,"--fresh",stage,reg,ws,contract)
    first=d/"first";run(entry,*cmd,first)
    cases=integer_cases()
    checks=0
    for x,y in cases:
        result=run(first/"app",data=struct.pack("<HH",x,y))
        assert result==expect(x,y,23),(t,x,y,result.hex(),expect(x,y,23).hex())
        checks+=1
    run(first/"app",data=b"",rc=1)
    initial={str(p.relative_to(first)):p.read_bytes() for p in first.rglob("*") if p.is_file()}
    run(entry,*cmd,first,rc=1)
    assert initial=={str(p.relative_to(first)):p.read_bytes() for p in first.rglob("*") if p.is_file()}
    upgraded=edit_bias((here/"fixtures"/f"{tag}-provider-stdlib.o").read_bytes(),24)
    rows+=package(reg,"provider-new","integer-provider","1.1.0",emitter(upgraded),[("cao-number","1.3.0")]);registry.write_text(rows)
    second=d/"second";run(entry,*cmd,second)
    old=d/"old";run(entry,"--runner",q,"--replay",stage,reg,ws,first,old)
    assert (old/"app").read_bytes()==(first/"app").read_bytes()
    for x,y in cases[:9]:
        assert run(second/"app",data=struct.pack("<HH",x,y))==expect(x,y,24)
        assert run(old/"app",data=struct.pack("<HH",x,y))==expect(x,y,23)
        checks+=2
    # Actual prior number-package pin, not merely a provider upgrade.
    number_upgrade=False
    if args.previous_package:
        shutil.copytree(args.previous_package.resolve(),reg/"number-old")
        legacy_rows="CAO-REGISTRY\t1\npackage\tcao-number\t1.2.0\tnumber-old\n"
        legacy_rows+=package(reg,"legacy-app","legacy-app","1.0.0",args.previous_app_source.read_bytes(),[("cao-number","^1.0.0"),("legacy-provider","1.0.0")])
        legacy_rows+=package(reg,"legacy-provider","legacy-provider","1.0.0",provider.read_bytes())
        legacy_ws=d/"legacy-ws";legacy_ws.write_text("CAO-OBJECT-WORKSPACE\t1\nrequire\tlegacy-app\t1.0.0\nuse\tlegacy-app\tfragment\tobj-main\n")
        legacy_cmd=("--runner",q,"--fresh",stage,reg,legacy_ws,contract)
        registry.write_text(legacy_rows)
        before=d/"number-before";run(entry,*legacy_cmd,before)
        assert b"cao-number\t1.2.0" in (before/"cao.resolved").read_bytes()
        registry.write_text(legacy_rows+"package\tcao-number\t1.3.0\tnumber\n")
        after=d/"number-after";run(entry,*legacy_cmd,after)
        assert b"cao-number\t1.3.0" in (after/"cao.resolved").read_bytes()
        pinned=d/"number-pinned";run(entry,"--runner",q,"--replay",stage,reg,legacy_ws,before,pinned)
        assert (before/"app").read_bytes()==(pinned/"app").read_bytes()
        for x,y in cases[:9]:
            for path in (before,after,pinned):assert run(path/"app",data=struct.pack("<HH",x,y))==expect(x,y,23,legacy=True)
        registry.write_text(rows)
        number_upgrade=True
    # Stale published source bytes must fail checksum verification and not publish.
    bad=d/"bad";p=reg/"number/fragments/obj-number.cao";p.write_bytes(p.read_bytes()+b"\n")
    run(entry,*cmd,bad,rc=1);assert not bad.exists()
    result={"target":t,"runtime":"qemu-user","compiler_rebuild_host":"linux-x64" if args.cross_rebuild else "linux-"+t,"compiler_generations_identical":True,"object_generations_identical":True,"number_object_sha256":sha(objects[0]),"operations":METHODS,"application_comparisons":checks,"scalar_comparisons":checks*len(METHODS),"provider_upgrade_and_old_lock":True,"negative_cases":3,"path_empty":True,"fixed_trio_abi":True,"managed_workspace_verified":True,"number_upgrade_and_old_lock":number_upgrade}
    if args.receipt:args.receipt.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))
