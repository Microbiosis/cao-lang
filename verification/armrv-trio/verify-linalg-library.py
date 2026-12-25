#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Target-native number linear algebra and managed dependency composition."""
import argparse, hashlib, json, random, shutil, struct, subprocess, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
repo=here.parents[1]
ap=argparse.ArgumentParser()
ap.add_argument('qemu_bin_dir',type=Path)
ap.add_argument('--target',choices=('arm64','riscv64'),required=True)
ap.add_argument('--compiler-pair',type=Path,required=True)
ap.add_argument('--reference-object',type=Path,required=True)
ap.add_argument('--receipt',type=Path,required=True)
args=ap.parse_args()
if not __debug__:ap.error('assertions required')
t=args.target
tag,isa=('arm','aarch64') if t=='arm64' else ('rv','riscv64')
q=args.qemu_bin_dir.resolve()/('qemu-'+isa)
sdk=repo/f'native-toolchain/experimental/linux-{t}'
boot=repo/f'bootstrap/linux-{t}/cao'
std=repo/f'stdlib/native/armrv/linux-{t}'
lin=repo/f'stdlib/native/armrv/linux-{t}-linalg'
app=here/'fixtures'/f'{tag}-app-linalg-object.cao'
prov=here/'fixtures'/f'{tag}-provider-stdlib-object.cao'
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
env={'PATH':'/nonexistent'}
def h(b):return hashlib.sha256(b).hexdigest()
def invoke(cmd,data=b'',rc=0):
    r=subprocess.run(cmd,input=data,capture_output=True,env=env,timeout=1200)
    assert r.returncode==rc,(cmd,r.returncode,r.stderr[:200],r.stdout[:100])
    return r.stdout
def run(exe,*arg,data=b'',rc=0):return invoke([q,exe,*arg],data,rc)
def vec(x):return bytes([0x11,len(x),*x])
def mat(m,n,x):return bytes([0x15,m,n,*x])
def body(x,y):return vec(x)+vec(y)
def words(x):return struct.pack('<'+'H'*len(x),*(v&65535 for v in x))
def cases():
    rng=random.Random(626)
    for n in range(1,9):
        for x,y in [([0]*n,[255]*n),([255]*n,[255]*n),
                    ([rng.randrange(256) for _ in range(n)],[rng.randrange(256) for _ in range(n)])]:
            for meth in (34,35,36):
                if meth==34:out=bytes([0x12,n])+words([a+b for a,b in zip(x,y)])
                elif meth==36:out=bytes([0x13,n])+words([a-b for a,b in zip(x,y)])
                else:
                    v=sum(a*b for a,b in zip(x,y));out=b'\x02'+words([v]) if v<=65535 else b''
                yield meth,131,body(x,y),0 if out else 6,out
            if n==3:
                v=[x[(i+1)%3]*y[(i+2)%3]-x[(i+2)%3]*y[(i+1)%3] for i in range(3)]
                yield 4,131,body(x,y),0,b'\x14\x03'+struct.pack('<iii',*v)
    for m,k,n in [(1,1,1),(1,8,8),(8,1,8),(8,8,1),(8,8,8),(3,4,5),(5,3,2),(2,2,2)]:
        for bound in (16,256):
            a=[rng.randrange(bound) for _ in range(m*k)]
            b=[rng.randrange(bound) for _ in range(k*n)]
            v=[sum(a[i*k+l]*b[l*n+j] for l in range(k)) for i in range(m) for j in range(n)]
            out=bytes([0x16,m,n])+words(v) if max(v)<=65535 else b''
            yield 10,131,mat(m,k,a)+mat(k,n,b),0 if out else 6,out
    # Explicit typed/capacity/shape and forbidden method cases.
    yield 255,131,b'',1,b''
    yield 34,131,b'\x11',2,b''
    yield 34,131,b'\x12\x01\x00',5,b''
    yield 34,131,body([],[]),3,b''
    yield 34,131,body([1],[1,2]),3,b''
    yield 34,131,body([1],[2])+b'X',2,b''
    yield 34,3,body([255],[255]),8,b''
    yield 4,131,body([1,2],[3,4]),3,b''
    yield 4,13,body([255,0,0],[0,255,0]),8,b''
    yield 10,131,mat(2,2,[1,2,3,4])+mat(1,1,[5]),3,b''
    yield 10,131,mat(2,2,[1,2,3,4])+mat(2,2,[1,2,3,4])[:-1],2,b''
    yield 10,130,mat(8,1,[1]*8)+mat(1,8,[1]*8),8,b''
    yield 10,131,mat(1,2,[255]*2)+mat(2,1,[255]*2),6,b''
    yield 35,131,body([255,255],[255,255]),6,b''
    yield 35,2,body([1],[2]),8,b''
def validate(image,bias,all_cases=True):
    checks=0
    for method,cap,req,status,out in list(cases()) if all_cases else list(cases())[-15:]:
        data=run(image,data=bytes([method,cap])+req)
        want=struct.pack('<II4H',status,len(out),5,0,5+bias,0)+out+b'\xa5'*(131-len(out))
        assert data==want,(t,method,cap,req.hex(),data[:24].hex(),want[:24].hex())
        checks+=1
    return checks
def package(reg,folder,name,version,src,deps=()):
    d=reg/folder;(d/'fragments').mkdir(parents=True)
    lic=(repo/'LICENSE').read_bytes();(d/'LICENSE').write_bytes(lic)
    (d/'fragments/obj-main.cao').write_bytes(src)
    (d/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\nfile\tfragment\tobj-main\t{h(src)}\n')
    if deps:(d/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{n}\t{v}\n' for n,v in deps))
    return f'package\t{name}\t{version}\t{folder}\n'
def upgrade(raw):
    b=bytearray(raw);sh=struct.unpack_from('<Q',b,40)[0];nn=struct.unpack_from('<H',b,60)[0]
    sections=[struct.unpack_from('<IIQQQQIIQQ',b,sh+64*i) for i in range(nn)]
    st=sections[struct.unpack_from('<H',b,62)[0]];names=b[st[4]:st[4]+st[5]]
    ro=[s for s in sections if names[s[0]:].split(b'\0',1)[0]==b'.rodata'];assert len(ro)==1 and ro[0][5]==4
    struct.pack_into('<I',b,ro[0][4],24);return bytes(b)
def emitter(data):
    current=0;lines=[]
    for byte in data:
        delta=(byte-current+128)%256-128
        q,r=divmod(abs(delta),16);a,b=divmod(r,10)
        op=('曹草','曹·','草·') if delta>=0 else ('操草','操·','草艹')
        lines.append(op[0]*q+op[1]*a+op[2]*b+'·艹');current=byte
    return ('\n'.join(lines)+'\n').encode()
with tempfile.TemporaryDirectory(prefix='cao-linalg-') as tmp:
    d=Path(tmp);pair=args.compiler_pair.resolve()
    assert (pair/'g1').read_bytes()==(pair/'g2').read_bytes()==(repo/'bootstrap/linux-x64/cao').read_bytes()
    src=lin/'fragments/obj-linalg.cao';objs=[]
    for gen in (1,2):
        dst=d/f'linalg-{gen}'
        invoke([pair/f'g{gen}','linux-'+t,src,dst])
        objs.append(run(dst))
    assert objs[0]==objs[1]==args.reference_object.read_bytes()
    reg=d/'registry';reg.mkdir();shutil.copytree(std,reg/'number');shutil.copytree(lin,reg/'linalg')
    deps=[('cao-number','1.1.0'),('cao-linalg','1.0.0')]
    rows='CAO-REGISTRY\t1\npackage\tcao-number\t1.1.0\tnumber\npackage\tcao-linalg\t1.0.0\tlinalg\n'
    rows+=package(reg,'app','linalg-app','1.0.0',app.read_bytes(),deps+[('linalg-provider','^1.0.0')])
    rows+=package(reg,'provider','linalg-provider','1.0.0',prov.read_bytes(),[])
    registry=reg/'cao.registry';registry.write_text(rows)
    ws=d/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tlinalg-app\t1.0.0\nuse\tlinalg-app\tfragment\tobj-main\n')
    contract=d/'abi';contract.write_bytes(abi)
    stage=d/'sdk';stage.mkdir();shutil.copy2(boot,stage/'compiler')
    for name in ('cao-workspace-sdk','cao-workspace-build','cao-workspace-integrity','cao-workspace-replay','cao-workspace-range','cao-prel-link-trio'):shutil.copy2(sdk/name,stage/name)
    entry=stage/'cao-workspace-sdk'
    cmd=('--runner',q,'--fresh',stage,reg,ws,contract)
    first=d/'first';run(entry,*cmd,first)
    assert b'cao-linalg\t1.0.0' in (first/'cao.resolved').read_bytes()
    checks=validate(first/'app',23)
    print(t,'fresh',checks,flush=True)
    run(first/'app',data=b'',rc=1)
    initial={str(p.relative_to(first)):p.read_bytes() for p in first.rglob('*') if p.is_file()}
    run(entry,*cmd,first,rc=1);assert initial=={str(p.relative_to(first)):p.read_bytes() for p in first.rglob('*') if p.is_file()}
    rows+=package(reg,'provider-new','linalg-provider','1.1.0',emitter(upgrade((here/'fixtures'/f'{tag}-provider-stdlib.o').read_bytes())),[])
    registry.write_text(rows)
    second=d/'second';run(entry,*cmd,second)
    old=d/'old';run(entry,'--runner',q,'--replay',stage,reg,ws,first,old)
    assert (old/'app').read_bytes()==(first/'app').read_bytes()
    checks+=validate(second/'app',24)+validate(old/'app',23,False)
    # No success when a locked library's source bytes change.
    bad=d/'bad';p=reg/'linalg/fragments/obj-linalg.cao';p.write_bytes(p.read_bytes()+b'\n')
    run(entry,*cmd,bad,rc=1);assert not bad.exists()
    result={'target':t,'runtime':'qemu-user','compiler_rebuild_host':'linux-x64','compiler_generations_identical':True,'object_generations_match_reference':True,'object_sha256':h(objs[0]),'methods':['cross3','matmul','vadd','vdot','vsub'],'application_comparisons':checks,'case_count':len(list(cases())),'error_output_unchanged':True,'provider_upgrade_and_old_lock':True,'negative_build_or_process_cases':3,'path_empty':True,'managed_workspace_verified':True}
    args.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
