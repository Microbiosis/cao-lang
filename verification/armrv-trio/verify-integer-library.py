#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""ARM64/RV64 standard-library integer exports, locked SDK and two-generation object emitters."""
import argparse, math, hashlib, json, os, random, shutil, struct, subprocess, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
repo=here.parents[1]
ap=argparse.ArgumentParser()
ap.add_argument("qemu_bin_dir",type=Path)
ap.add_argument("--target",choices=("arm64","riscv64"),required=True)
ap.add_argument("--receipt",type=Path)
ap.add_argument("--direct-only",action="store_true",help="verify the native CBL3 lock/link entry without the slower managed SDK suite")
ap.add_argument("--compiler-pair",type=Path,help="use already rebuilt native x86-64 g1 and g2")
ap.add_argument("--cross-rebuild",action="store_true",help="rebuild two x86-64 compiler generations, cross-emit the target object, and use unchanged target SDK")
args=ap.parse_args()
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
def signed(n):return n-65536 if n&32768 else n
def expect(x,y,bias):
    sx,sy=signed(x),signed(y)
    vals=[(x+y,0,65535),(x-y,0,65535),(x*y,0,65535),
          (sx+sy,-32768,32767),(sx-sy,-32768,32767),(sx*sy,-32768,32767),
          (-sx,-32768,32767),(abs(sx),-32768,32767)]
    pairs=[(v&65535,0) if lo<=v<=hi else (x,6) for v,lo,hi in vals]
    compare=lambda a,b: ((a>b)-(a<b))&65535
    def divmod16(a,b):
        if not b or (a==-32768 and b==-1):return x,6,0
        q=abs(a)//abs(b)
        if (a<0)!=(b<0):q=-q
        return q&65535,0,(a-q*b)&65535
    tail=(compare(x,y),0,compare(sx,sy),0,*divmod16(x,y),*divmod16(sx,sy),math.gcd(x,y),0,math.isqrt(x),0)
    return struct.pack("<31H",*[v for p in pairs for v in p],*tail,(x+bias)&65535)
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
        cases=[(x,y) for x in (0,1,2,255,32767,32768,32769,65534,65535) for y in (0,1,2,255,32767,32768,65535)]
        rng=random.Random(4609);cases.extend((rng.randrange(65536),rng.randrange(65536)) for _ in range(64))
        cases.extend((n*n+delta, (n+1)&65535) for n in (2,15,16,127,128,181,254,255) for delta in (-1,0,1))
        cases.extend([(65535,65534),(65529,3),(7,65533),(65529,65533),(46368,28657),(28657,17711),(65535,255),(65535,65535)])
        for image,bias in ((original,23),(changed,24),(original,23)):
            test.write_bytes(image);test.chmod(0o700)
            for x,y in cases:
                assert run(test,data=struct.pack("<HH",x,y))==expect(x,y,bias),(t,x,y)
                checks+=1
        run(test,data=b"",rc=1)
        run(link,data=a+b+c[:-len(prov)]+upgraded,rc=1)
        old=author("stdlib",(here/"fixtures"/f"{tag}-stdlib-object.cao").read_bytes(),(here/"fixtures"/f"{tag}-stdlib.o").read_bytes())
        run(link,data=a+old+c,rc=1)
        result={"target":t,"runtime":"qemu-user","compiler_rebuild_host":"linux-x64" if args.cross_rebuild else "linux-"+t,"compiler_generations_identical":True,"object_generations_identical":True,"number_object_sha256":sha(objects[0]),"operations":["uadd","usub","umul","sadd","ssub","smul","sneg","sabs","ucmp","scmp","udivmod","sdivmod","ugcd","uisqrt"],"application_comparisons":checks,"scalar_comparisons":checks*14,"provider_upgrade_and_old_lock":True,"negative_cases":3,"path_empty":True,"fixed_trio_abi":True,"managed_workspace_verified":False}
        if args.receipt:args.receipt.write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result));raise SystemExit(0)
    # Real published package, not built-in fixture substitution.
    reg=d/"registry";reg.mkdir();shutil.copytree(std,reg/"number")
    rows="CAO-REGISTRY\t1\npackage\tcao-number\t1.1.0\tnumber\n"
    rows+=package(reg,"app","integer-app","1.0.0",appsrc.read_bytes(),[("cao-number","1.1.0"),("integer-provider","^1.0.0")])
    rows+=package(reg,"provider","integer-provider","1.0.0",provider.read_bytes(),[("cao-number","1.1.0")])
    registry=reg/"cao.registry";registry.write_text(rows)
    ws=d/"workspace";ws.write_text("CAO-OBJECT-WORKSPACE\t1\nrequire\tinteger-app\t1.0.0\nuse\tinteger-app\tfragment\tobj-main\n")
    contract=d/"abi";contract.write_bytes(abi)
    stage=d/"sdk";stage.mkdir()
    shutil.copy2(boot if args.cross_rebuild else g2,stage/"compiler")
    for name in ("cao-workspace-sdk","cao-workspace-build","cao-workspace-integrity","cao-workspace-replay","cao-workspace-range","cao-prel-link-trio"):shutil.copy2(sdk/name,stage/name)
    entry=stage/"cao-workspace-sdk"
    cmd=("--runner",q,"--fresh",stage,reg,ws,contract)
    first=d/"first";run(entry,*cmd,first)
    cases=[(x,y) for x in (0,1,2,255,32767,32768,32769,65534,65535) for y in (0,1,2,255,32767,32768,65535)]
    rng=random.Random(4609);cases.extend((rng.randrange(65536),rng.randrange(65536)) for _ in range(64))
    cases.extend((n*n+delta, (n+1)&65535) for n in (2,15,16,127,128,181,254,255) for delta in (-1,0,1))
    cases.extend([(65535,65534),(65529,3),(7,65533),(65529,65533),(46368,28657),(28657,17711),(65535,255),(65535,65535)])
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
    rows+=package(reg,"provider-new","integer-provider","1.1.0",emitter(upgraded),[("cao-number","1.1.0")]);registry.write_text(rows)
    second=d/"second";run(entry,*cmd,second)
    old=d/"old";run(entry,"--runner",q,"--replay",stage,reg,ws,first,old)
    assert (old/"app").read_bytes()==(first/"app").read_bytes()
    for x,y in cases[:9]:
        assert run(second/"app",data=struct.pack("<HH",x,y))==expect(x,y,24)
        assert run(old/"app",data=struct.pack("<HH",x,y))==expect(x,y,23)
        checks+=2
    # Stale published source bytes must fail checksum verification and not publish.
    bad=d/"bad";p=reg/"number/fragments/obj-number.cao";p.write_bytes(p.read_bytes()+b"\n")
    run(entry,*cmd,bad,rc=1);assert not bad.exists()
    result={"target":t,"runtime":"qemu-user","compiler_rebuild_host":"linux-x64" if args.cross_rebuild else "linux-"+t,"compiler_generations_identical":True,"object_generations_identical":True,"number_object_sha256":sha(objects[0]),"operations":["uadd","usub","umul","sadd","ssub","smul","sneg","sabs","ucmp","scmp","udivmod","sdivmod","ugcd","uisqrt"],"application_comparisons":checks,"scalar_comparisons":checks*14,"provider_upgrade_and_old_lock":True,"negative_cases":3,"path_empty":True,"fixed_trio_abi":True,"managed_workspace_verified":True}
    if args.receipt:args.receipt.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))
