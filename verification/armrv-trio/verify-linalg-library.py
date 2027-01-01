#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Target-native number linear algebra and managed dependency composition."""
import argparse, hashlib, json, shutil, struct, subprocess, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
repo=here.parents[1]
ap=argparse.ArgumentParser()
ap.add_argument('qemu_bin_dir',type=Path)
ap.add_argument('--target',choices=('arm64','riscv64'),required=True)
ap.add_argument('--compiler-pair',type=Path,required=True)
ap.add_argument('--reference-object',type=Path,required=True)
ap.add_argument('--receipt',type=Path,required=True)
ap.add_argument('--previous-package',type=Path,help='exact released cao-linalg 1.10.0, 1.11.0 or 1.12.0 package')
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
import sys
sys.path.insert(0,str(here.parent))
from linalg_cases import cases,elementwise_cases,hadamard_cases,trace_cases,matrix_inner_cases, u16_vector_cases, matrix_vector_cases, wide_determinant_cases
def validate(image,bias,all_cases=True,old_version=False):
    checks=0
    rows=list(cases(wide_det=not old_version))+list(elementwise_cases())+list(hadamard_cases())+list(trace_cases())+list(matrix_inner_cases())+list(u16_vector_cases())+list(matrix_vector_cases())+([] if old_version else list(wide_determinant_cases()))
    for method,cap,req,status,out in rows if all_cases else rows[-15:]:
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
    deps=[('cao-number','1.6.0'),('cao-linalg','^1.0.0')]
    rows='CAO-REGISTRY\t1\npackage\tcao-number\t1.6.0\tnumber\npackage\tcao-linalg\t1.13.0\tlinalg\n'
    rows+=package(reg,'app','linalg-app','1.0.0',app.read_bytes(),deps+[('linalg-provider','^1.0.0')])
    rows+=package(reg,'provider','linalg-provider','1.0.0',prov.read_bytes(),[])
    registry=reg/'cao.registry'
    if args.previous_package:
        shutil.copytree(args.previous_package,reg/'linalg-old')
        old_version=(reg/'linalg-old/cao.package').read_text().splitlines()[1].split('\t')[2];assert old_version in ('1.10.0','1.11.0','1.12.0')
        registry.write_text(rows.replace('package\tcao-linalg\t1.13.0\tlinalg',f'package\tcao-linalg\t{old_version}\tlinalg-old'))
    else:registry.write_text(rows)
    ws=d/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tlinalg-app\t1.0.0\nuse\tlinalg-app\tfragment\tobj-main\n')
    contract=d/'abi';contract.write_bytes(abi)
    stage=d/'sdk';stage.mkdir();shutil.copy2(boot,stage/'compiler')
    for name in ('cao-workspace-sdk','cao-workspace-build','cao-workspace-integrity','cao-workspace-replay','cao-workspace-range','cao-prel-link-trio'):shutil.copy2(sdk/name,stage/name)
    entry=stage/'cao-workspace-sdk'
    cmd=('--runner',q,'--fresh',stage,reg,ws,contract)
    first=d/'first';run(entry,*cmd,first)
    assert (('cao-linalg\t'+old_version).encode() if args.previous_package else b'cao-linalg\t1.13.0') in (first/'cao.resolved').read_bytes()
    checks=validate(first/'app',23,old_version=bool(args.previous_package))
    print(t,'fresh',checks,flush=True)
    run(first/'app',data=b'',rc=1)
    initial={str(p.relative_to(first)):p.read_bytes() for p in first.rglob('*') if p.is_file()}
    # The default suite probes occupied output as before. The explicit
    # previous-release suite instead exercises an extra versioned lock.
    if not args.previous_package:
        run(entry,*cmd,first,rc=1);assert initial=={str(p.relative_to(first)):p.read_bytes() for p in first.rglob('*') if p.is_file()}
    rows+=package(reg,'provider-new','linalg-provider','1.1.0',emitter(upgrade((here/'fixtures'/f'{tag}-provider-stdlib.o').read_bytes())),[])
    if args.previous_package:rows+=f'package\tcao-linalg\t{old_version}\tlinalg-old\n'
    registry.write_text(rows)
    second=d/'second';run(entry,*cmd,second)
    assert b'cao-linalg\t1.13.0' in (second/'cao.resolved').read_bytes()
    old=d/'old';run(entry,'--runner',q,'--replay',stage,reg,ws,first,old)
    assert (old/'app').read_bytes()==(first/'app').read_bytes()
    checks+=validate(second/'app',24)+validate(old/'app',23,False,old_version=bool(args.previous_package))
    # Feed the actual first output back into the next invocation of the
    # same native method. No Python re-encoding or narrowing of P.
    p=run(second/'app',data=bytes([10,131,0x15,2,2,10,20,30,40,0x15,2,2,5,6,7,8]))
    assert struct.unpack_from('<II',p)==(0,11)
    rhs=bytes([0x16,2,2])+struct.pack('<4H',3,4,5,6)
    r=run(second/'app',data=bytes([10,131])+p[16:27]+rhs)
    expect=bytes([0x16,2,2])+struct.pack('<4H',1670,2080,3790,4720)
    assert struct.unpack_from('<II',r)==(0,11) and r[16:27]==expect,(p.hex(),r.hex(),expect.hex())
    checks+=2
    # Add -> actual output -> matrix multiplication (no re-encoding).
    p=run(second/'app',data=bytes([42,131,0x15,2,2,255,2,3,4,0x15,2,2,1,6,7,8]))
    assert struct.unpack_from('<II',p)==(0,11)
    ident=bytes([0x16,2,2])+struct.pack('<4H',1,0,0,1)
    r=run(second/'app',data=bytes([10,131])+p[16:27]+ident)
    assert struct.unpack_from('<II',r)==(0,11) and r[16:27]==bytes([0x16,2,2])+struct.pack('<4H',256,8,10,12)
    checks+=2
    # The actual add result feeds trace and transpose with no re-encoding.
    z=run(second/'app',data=bytes([45,9])+p[16:27])
    assert struct.unpack_from('<II',z)==(0,9) and z[16:25]==b'\x0a'+struct.pack('<q',268)
    tmat=run(second/'app',data=bytes([37,131])+p[16:27])
    assert struct.unpack_from('<II',tmat)==(0,11)
    assert run(second/'app',data=bytes([45,9])+tmat[16:27])==z
    checks+=3
    # Add -> exact Frobenius squared norm with the unmodified result.
    z=run(second/'app',data=bytes([46,9])+p[16:27]*2)
    assert struct.unpack_from('<II',z)==(0,9) and z[16:25]==b'\x0a'+struct.pack('<q',65844)
    checks+=1
    # Directly feed two u8 vector-add outputs into the u16 dot and cross methods.
    u=run(second/'app',data=bytes([34,131,0x11,3,255,1,2,0x11,3,255,2,5]))
    v=run(second/'app',data=bytes([34,131,0x11,3,1,2,3,0x11,3,3,3,3]))
    assert struct.unpack_from('<II',u)==(0,8) and struct.unpack_from('<II',v)==(0,8)
    uv=u[16:24]+v[16:24]
    for method,out in [(35,b'\x02'+struct.pack('<H',2097)),(34,b'\x14\x03'+struct.pack('<iii',514,8,13)),(36,b'\x14\x03'+struct.pack('<iii',506,-2,1)),(4,b'\x14\x03'+struct.pack('<iii',-17,-3032,2538))]:
        z=run(second/'app',data=bytes([method,131])+uv)
        assert struct.unpack_from('<II',z)==(0,len(out)) and z[16:16+len(out)]==out,(method,z.hex())
        checks+=1
    # Actual matrix-add and vector-add outputs are passed directly to matvec.
    w=run(second/'app',data=bytes([34,131,0x11,2,1,2,0x11,2,3,4]))
    assert struct.unpack_from('<II',w)==(0,6)
    mv=run(second/'app',data=bytes([47,131])+p[16:27]+w[16:22])
    assert struct.unpack_from('<II',mv)==(0,6) and mv[16:22]==bytes([0x12,2])+struct.pack('<2H',1072,112)
    checks+=2
    if args.previous_package:
        prior=run(old/'app',data=bytes([47,6,0x15,1,1,2,0x11,1,3]))
        assert struct.unpack_from('<II',prior)==(0,4) and prior[16:20]==bytes([0x12,1,6,0]) and prior[20:]==b'\xa5'*127
        checks+=1
    # No success when a locked library's source bytes change.
    bad=d/'bad';p=reg/'linalg/fragments/obj-linalg.cao';p.write_bytes(p.read_bytes()+b'\n')
    run(entry,*cmd,bad,rc=1);assert not bad.exists()
    result={'target':t,'runtime':'qemu-user','compiler_rebuild_host':'linux-x64','compiler_generations_identical':True,'object_generations_match_reference':True,'object_sha256':h(objs[0]),'methods':['cross3','matmul','vadd','vdot','vsub','transpose','det','matadd','matsub','hadamard','trace','matinner','matvec'],'application_comparisons':checks,'u16_vector_composition':True,'case_count':len(list(matrix_vector_cases()))+len(list(u16_vector_cases()))+len(list(cases()))+len(list(elementwise_cases()))+len(list(hadamard_cases()))+len(list(trace_cases()))+len(list(matrix_inner_cases()))+len(list(wide_determinant_cases())),'error_output_unchanged':True,'provider_upgrade_and_old_lock':True,'linalg_version_upgrade_and_old_lock':bool(args.previous_package),'actual_u16_chain':True,'actual_add_matmul_chain':True,'actual_add_trace_transpose_chain':True,'actual_add_inner_chain':True,'negative_build_or_process_cases':2 if args.previous_package else 3,'path_empty':True,'managed_workspace_verified':True}
    args.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
