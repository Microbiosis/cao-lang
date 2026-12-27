#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run shared scalar conformance cases through all twenty-four Win64 native exports."""
import argparse, hashlib, json, os, shutil, struct, subprocess as sp, sys, tempfile
from pathlib import Path
from linalg_coff import obj,frame,emitter
here=Path(__file__).resolve().parent;repo=here.parents[2]
sys.path.insert(0,str(repo/'verification'))
from integer_cases import cases, results, METHODS
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path,required=True);p.add_argument('--reference-sha',default='df916e039567b8966e8eda06b33fea85eab47d29023750797707d68ba75a97b3');p.add_argument('--previous-package',type=Path);p.add_argument('--previous-app',type=Path);a=p.parse_args();assert bool(a.previous_package)==bool(a.previous_app)
if not __debug__:p.error('assertions required')
native=os.name=='nt'
env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',str(repo))).resolve()
dist=sdk/'native-toolchain/experimental/win64'
pkg=repo/'stdlib/native/win64/number'
stdlib=(here/'stdlib-small.cao').read_bytes()
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
sha=lambda b:hashlib.sha256(b).hexdigest()
rows=cases();data=bytearray(struct.pack("<I",len(rows)))
for x,y in rows:
    packed=[value|(status<<16)|(rem<<32) for value,status,rem in results(x,y)]
    data+=struct.pack("<HH24Q",x,y,*packed)
vectors=obj(b'.rdata',data,[(b'test_vectors',0,1,0)])
app=(here/'integer-test.obj').read_bytes()
provider=lambda n:obj(b'.text',b'\xb8'+struct.pack('<I',n)+b'\xc3',[(b'test_provider',0,1,0x20)])
with tempfile.TemporaryDirectory(prefix='cao-win-integer-') as tmp:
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
        exe=d/f'emit{gen}.exe';run(g,'win64',pkg/'objects/number.cao',exe)
        objects.append(run(exe));prev=g
    assert objects[0]==objects[1] and sha(objects[0])==a.reference_sha
    lib=objects[0]
    def imagecheck(image,want,name):
        exe=d/(name+'.exe');exe.write_bytes(image);run(exe,rc=want)
    packet=frame(app,lib,vectors,provider(42));direct=run(dist/'cao-coff-build.exe',data=packet)
    imagecheck(direct,42,'direct')
    # Deliberately corrupt one expectation; the running checker must fail.
    bad_data=bytearray(data);first_result=8;struct.pack_into('<Q',bad_data,first_result,7)
    bad_vec=obj(b'.rdata',bad_data,[(b'test_vectors',0,1,0)])
    imagecheck(run(dist/'cao-coff-build.exe',data=frame(app,lib,bad_vec,provider(42))),99,'bad-checker')
    for broken in (frame(app,vectors,provider(42)),frame(app,lib,lib,vectors,provider(42))):
        assert not run(dist/'cao-coff-build.exe',data=broken,rc=1)
    # Actual source package discovery: library emitter is not a prebuilt object.
    reg=d/'registry';reg.mkdir();shutil.copytree(pkg,reg/'number')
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
    registry='CAO-REGISTRY\t1\npackage\tcao-number\t1.4.0\tnumber\n'
    registry+=package('app','1.0.0',[('app',app),('vectors',vectors)],stdlib,[('cao-number','1.4.0'),('provider','^1.0.0')])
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
    stale=d/'stale.exe';run(build,'--reviewed-managed',reg,ws,contract,dep,lock2,stale,rc=1);assert not stale.exists()
    number_upgrade=False
    if a.previous_package:
        shutil.copytree(a.previous_package.resolve(),reg/'number-old')
        legacy_data=bytearray(struct.pack('<I',len(rows)))
        for x,y in rows:
            packed=[v|(st<<16)|(r<<32) for v,st,r in results(x,y)[:22]]
            legacy_data+=struct.pack('<HH22Q',x,y,*packed)
        legacy_vec=obj(b'.rdata',legacy_data,[(b'test_vectors',0,1,0)])
        legacy_registry='CAO-REGISTRY\t1\npackage\tcao-number\t1.3.0\tnumber-old\n'
        legacy_registry+=package('legacy-app','1.0.0',[('app',a.previous_app.read_bytes()),('vectors',legacy_vec)],stdlib,[('cao-number','^1.0.0'),('provider','1.0.0')])
        legacy_registry+='package\tprovider\t1.0.0\tprovider-1.0.0\n'
        legacy_ws=d/'legacy-ws';legacy_ws.write_text(ws.read_text().replace('require\tapp','require\tlegacy-app').replace('use\tapp','use\tlegacy-app'))
        db.write_text(legacy_registry)
        bd,bl,before=d/'before-dep',d/'before-lock',d/'number-before.exe'
        run(build,'--fresh-managed',reg,legacy_ws,contract,bd,bl,before);run(before,rc=42)
        db.write_text(legacy_registry+'package\tcao-number\t1.4.0\tnumber\n')
        ad,al,after=d/'after-dep',d/'after-lock',d/'number-after.exe'
        run(build,'--fresh-managed',reg,legacy_ws,contract,ad,al,after);run(after,rc=42)
        assert bd.read_bytes()!=ad.read_bytes() and before.read_bytes()!=after.read_bytes()
        pinned=d/'number-pinned.exe';run(build,'--replay',bl,pinned);assert before.read_bytes()==pinned.read_bytes();run(pinned,rc=42)
        db.write_text(registry)
        number_upgrade=True
    source=reg/'number/objects/number.cao';source.write_bytes(source.read_bytes()+b'\n')
    bad=[d/'bad-dep',d/'bad-lock',d/'bad.exe'];run(build,'--fresh-managed',reg,ws,contract,*bad,rc=1);assert not any(x.exists() for x in bad)
    result={'runtime':'windows-x64-process' if native else 'linux-win64-abi-harness','native_windows_os_acceptance':native,'compiler_dual_generation_identical':True,'object_dual_generation_reference_sha256':sha(lib),'methods':METHODS,'cases_per_application':len(rows),'applications_checked':4,'method_comparisons':len(rows)*len(METHODS)*4,'negative_link_or_build_cases':4,'deliberately_wrong_oracle_rejected':True,'packed_result_status_and_remainder_checked':True,'provider_upgrade_and_old_lock':True,'number_upgrade_and_old_lock':number_upgrade,'managed_source_package_verified':True,'path_empty':True}
    a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
