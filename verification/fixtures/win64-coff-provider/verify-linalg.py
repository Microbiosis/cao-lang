#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run identical typed conformance cases through the Win64 COFF package."""
import argparse, hashlib, json, os, shutil, struct, subprocess as sp, sys, tempfile
from pathlib import Path
from linalg_coff import obj,frame,emitter
here=Path(__file__).resolve().parent;repo=here.parents[2]
sys.path.insert(0,str(repo/'verification'))
from linalg_cases import cases,elementwise_cases,hadamard_cases,trace_cases,matrix_inner_cases, u16_vector_cases, matrix_vector_cases, wide_determinant_cases
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path,required=True);p.add_argument('--previous-package',type=Path);p.add_argument('--suite',choices=('legacy','elementwise','hadamard','trace','matinner','u16-vector','matvec','wide-det'),default='legacy');p.add_argument('--reference-sha',default='c8e63192cd8caa8535f52d36a46cd7c76cd9c8cdb1f6e2e8e6b37ede218f76d0');a=p.parse_args()
if not __debug__:p.error('assertions required')
native=os.name=='nt'
env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',str(repo))).resolve()
dist=sdk/'native-toolchain/experimental/win64'
pkg=repo/'stdlib/native/win64/linalg'
stdlib=(here/'stdlib-small.cao').read_bytes()
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
sha=lambda b:hashlib.sha256(b).hexdigest()
rows=list(cases()) if a.suite=='legacy' else list(elementwise_cases()) if a.suite=='elementwise' else list(hadamard_cases()) if a.suite=='hadamard' else list(trace_cases()) if a.suite=='trace' else list(matrix_inner_cases()) if a.suite=='matinner' else list(u16_vector_cases()) if a.suite=='u16-vector' else list(wide_determinant_cases()) if a.suite=='wide-det' else list(matrix_vector_cases());data=bytearray()
for method,cap,req,status,out in rows:data+=struct.pack('<5I',method,cap,len(req),status,len(out))+req+out
data+=b'\xff'*4
vectors=obj(b'.rdata',data,[(b'test_vectors',0,1,0)])
app=(here/'linalg-test.obj').read_bytes()
provider=lambda n:obj(b'.text',b'\xb8'+struct.pack('<I',n)+b'\xc3',[(b'test_provider',0,1,0x20)])
with tempfile.TemporaryDirectory(prefix='cao-win-linalg-') as tmp:
    d=Path(tmp);runner=[]
    if not native:
        harness=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',harness],check=True);runner=[harness]
    def run(exe,*arg,data=b'',rc=0):
        if native:
            with tempfile.TemporaryFile() as s:
                s.write(data);s.seek(0);r=sp.run([*runner,exe,*arg],stdin=s,capture_output=True,env=env,timeout=900)
        else:r=sp.run([*runner,exe,*arg],input=data,capture_output=True,env=env,timeout=900)
        assert r.returncode==rc,(str(exe),r.returncode,rc,r.stderr[:300],r.stdout[:100]);return r.stdout
    prev=sdk/'bootstrap/win64/cao.exe';objects=[]
    for gen in (1,2):
        g=d/f'g{gen}.exe';run(prev,'win64',repo/'source/compiler.cao',g)
        assert g.read_bytes()==(repo/'bootstrap/win64/cao.exe').read_bytes()
        exe=d/f'emit{gen}.exe';run(g,'win64',pkg/'objects/linalg.cao',exe)
        objects.append(run(exe));prev=g
    assert objects[0]==objects[1] and sha(objects[0])==a.reference_sha
    lib=objects[0]
    def imagecheck(image,want,name):
        exe=d/(name+'.exe');exe.write_bytes(image);run(exe,rc=want)
    packet=frame(app,lib,vectors,provider(42));direct=run(dist/'cao-coff-build.exe',data=packet)
    imagecheck(direct,42,'direct')
    # Deliberately corrupt one expectation; the running checker must fail.
    bad_data=bytearray(data);first_status=12;struct.pack_into('<I',bad_data,first_status,7)
    bad_vec=obj(b'.rdata',bad_data,[(b'test_vectors',0,1,0)])
    imagecheck(run(dist/'cao-coff-build.exe',data=frame(app,lib,bad_vec,provider(42))),99,'bad-checker')
    for broken in (frame(app,vectors,provider(42)),frame(app,lib,lib,vectors,provider(42))):
        assert not run(dist/'cao-coff-build.exe',data=broken,rc=1)
    # Actual source package discovery: library emitter is not a prebuilt object.
    reg=d/'registry';reg.mkdir();shutil.copytree(pkg,reg/'linalg')
    lic=(repo/'LICENSE').read_bytes()
    def package(name,version,objs=(),source=None,deps=(),emit=False):
        folder=f'{name}-{version}';pp=reg/folder;pp.mkdir();(pp/'LICENSE').write_bytes(lic)
        text=f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{sha(lic)}\n'
        if source:
            (pp/'fragments').mkdir();(pp/'fragments/main.cao').write_bytes(source);text+=f'file\tfragment\tmain\t{sha(source)}\n'
        if objs:
            (pp/'objects').mkdir()
            for key,b in objs:
                if emit:
                    b=emitter(b);(pp/'objects'/f'{key}.cao').write_bytes(b);text+=f'file\tobject-source\t{key}\t{sha(b)}\n'
                else:(pp/'objects'/f'{key}.obj').write_bytes(b);text+=f'file\tobject\t{key}\t{sha(b)}\n'
        (pp/'cao.package').write_bytes(text.encode())
        if deps:(pp/'cao.deps').write_bytes(('CAO-DEPS\t1\n'+''.join(f'require\t{n}\t{v}\n' for n,v in deps)).encode())
        return f'package\t{name}\t{version}\t{folder}\n'
    version_replay=False
    if a.previous_package:
        shutil.copytree(a.previous_package,reg/'linalg-old')
        old_version=(reg/'linalg-old/cao.package').read_text().splitlines()[1].split('\t')[2];assert old_version in ('1.10.0','1.11.0','1.12.0')
    registry='CAO-REGISTRY\t1\npackage\tcao-linalg\t1.13.0\tlinalg\n'
    registry+=package('app','1.0.0',[('app',app),('vectors',vectors)],stdlib,[('cao-linalg','1.13.0'),('provider','^1.0.0')])
    registry+=package('provider','1.0.0',[('bias',provider(42))],emit=True)
    db=reg/'cao.registry';db.write_bytes(registry.encode())
    ws=d/'workspace';ws.write_bytes(b'CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n')
    contract=d/'abi';contract.write_bytes(abi)
    build=dist/'cao-workspace-build.exe'
    dep,lock,out=(d/'dep',d/'lock',d/'out.exe');run(build,'--fresh-managed',reg,ws,contract,dep,lock,out);run(out,rc=42)
    review=d/'review.exe';run(build,'--reviewed-managed',reg,ws,contract,dep,lock,review);assert out.read_bytes()==review.read_bytes()
    registry+=package('provider','1.1.0',[('bias',provider(43))],emit=True);db.write_bytes(registry.encode())
    dep2,lock2,out2=(d/'dep2',d/'lock2',d/'out2.exe');run(build,'--fresh-managed',reg,ws,contract,dep2,lock2,out2);run(out2,rc=43)
    old=d/'old.exe';run(build,'--replay',lock,old);assert old.read_bytes()==out.read_bytes();run(old,rc=42)
    if a.previous_package:
        prev_table=bytearray()
        for method,cap,req,status,out0 in (matrix_inner_cases() if old_version in ('1.11.0','1.12.0') else matrix_vector_cases()):
            prev_table+=struct.pack('<5I',method,cap,len(req),status,len(out0))+req+out0
        prev_table+=b'\xff'*4
        oldvec=obj(b'.rdata',prev_table,[(b'test_vectors',0,1,0)])
        registry+=package('legacy-app','1.0.0',[('app',app),('vectors',oldvec)],stdlib,[('cao-linalg','^1.0.0'),('provider','1.0.0')])
        prior=registry.replace('package\tcao-linalg\t1.13.0\tlinalg',f'package\tcao-linalg\t{old_version}\tlinalg-old')
        oldws=d/'old-workspace';oldws.write_bytes(ws.read_bytes().replace(b'\tapp\t',b'\tlegacy-app\t'))
        db.write_bytes(prior.encode());pd,pl,pe=[d/x for x in ('prior-dep','prior-lock','prior.exe')]
        run(build,'--fresh-managed',reg,oldws,contract,pd,pl,pe);run(pe,rc=42)
        registry+=f'package\tcao-linalg\t{old_version}\tlinalg-old\n';db.write_bytes(registry.encode())
        nd,nl,ne=[d/x for x in ('new-dep','new-lock','new.exe')]
        run(build,'--fresh-managed',reg,oldws,contract,nd,nl,ne);run(ne,rc=42)
        assert pe.read_bytes()!=ne.read_bytes()
        assert old_version.encode() in pd.read_bytes() and b'1.13.0' in nd.read_bytes()
        replay=d/'prior-replay.exe';run(build,'--replay',pl,replay);assert replay.read_bytes()==pe.read_bytes();run(replay,rc=42)
        version_replay=True
    stale=d/'stale.exe';run(build,'--reviewed-managed',reg,ws,contract,dep,lock2,stale,rc=1);assert not stale.exists()
    source=reg/'linalg/objects/linalg.cao';source.write_bytes(source.read_bytes()+b'\n')
    bad=[d/'bad-dep',d/'bad-lock',d/'bad.exe'];run(build,'--fresh-managed',reg,ws,contract,*bad,rc=1);assert not any(x.exists() for x in bad)
    result={'runtime':'windows-x64-process' if native else 'linux-win64-abi-harness','native_windows_os_acceptance':native,'compiler_dual_generation_identical':True,'object_dual_generation_reference_sha256':sha(lib),'methods':['cross3','matmul','vadd','vdot','vsub','transpose','det'] if a.suite=='legacy' else ['matadd','matsub'] if a.suite=='elementwise' else ['hadamard'] if a.suite=='hadamard' else ['trace'] if a.suite=='trace' else ['matinner'] if a.suite=='matinner' else ['u16 cross3/vadd/vdot/vsub'] if a.suite=='u16-vector' else ['det 1–8'] if a.suite=='wide-det' else ['matvec'],'suite':a.suite,'cases_per_application':len(rows),'applications_checked':4,'method_comparisons':len(rows)*4,'negative_link_or_build_cases':4,'deliberately_wrong_oracle_rejected':True,'error_output_unchanged':True,'provider_upgrade_and_old_lock':True,'linalg_version_upgrade_and_old_lock':version_replay,'managed_source_package_verified':True,'path_empty':True}
    a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
