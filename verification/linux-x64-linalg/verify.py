#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the common linalg oracle via the real native managed Linux SDK."""
import argparse,hashlib,json,pathlib,shutil,struct,subprocess,sys,tempfile
P=pathlib.Path; here=P(__file__).resolve().parent; repo=here.parents[1]
sys.path.insert(0,str(here.parent))
from linalg_cases import cases, composition_cases, elementwise_cases, hadamard_cases, trace_cases, matrix_inner_cases, u16_vector_cases, matrix_vector_cases, wide_determinant_cases
p=argparse.ArgumentParser()
p.add_argument('g1',type=P);p.add_argument('g2',type=P)
p.add_argument('--receipt',type=P,required=True)
p.add_argument('--suite',choices=('legacy','geometry','composition','elementwise','hadamard','trace','matinner','u16-vector','matvec','wide-det'),default='geometry',help='each suite fits native object emitter limits')
p.add_argument('--previous-package',type=P,help='immutable cao-linalg 1.0.0, 1.1.0, 1.2.0, 1.3.0, 1.4.0, 1.5.0, 1.6.0, 1.7.0, 1.8.0, 1.9.0, 1.10.0, 1.11.0 or 1.12.0 package for upgrade/replay regression')
p.add_argument('--reference-sha',default='d7bf6647062ef7e193dbe073cf09b93ae7fd3cf84a0d7e42d67e1c8fe6b934df')
a=p.parse_args()
if not __debug__:p.error('assertions required')
g1,g2=a.g1.resolve(),a.g2.resolve()
env={'PATH':'/nonexistent'}
h=lambda b:hashlib.sha256(b).hexdigest()
def invoke(*cmd,data=b'',rc=0):
    r=subprocess.run(cmd,input=data,capture_output=True,env=env,timeout=1200)
    assert r.returncode==rc,(cmd,r.returncode,rc,r.stdout[:100],r.stderr[:400])
    return r.stdout
def tree(p):return {str(x.relative_to(p)):x.read_bytes() for x in p.rglob('*') if x.is_file()}
pkg=repo/'stdlib/native/linux-x64/linalg'
source=pkg/'fragments/obj-linalg.cao'
rows=list(cases(True,True,False)) if a.suite=='legacy' else list(cases(True,True,True,False))[len(list(cases(True,True,False))):] if a.suite=='geometry' else list(composition_cases()) if a.suite=='composition' else list(elementwise_cases()) if a.suite=='elementwise' else list(hadamard_cases()) if a.suite=='hadamard' else list(trace_cases()) if a.suite=='trace' else list(matrix_inner_cases()) if a.suite=='matinner' else list(u16_vector_cases()) if a.suite=='u16-vector' else list(wide_determinant_cases()) if a.suite=='wide-det' else list(matrix_vector_cases());table=bytearray()
for method,cap,req,status,out in rows:table+=struct.pack('<5I',method,cap,len(req),status,len(out))+req+out
table+=b'\xff'*4
with tempfile.TemporaryDirectory(prefix='cao-x64-linalg-') as tmp:
    d=P(tmp);reg=d/'registry';reg.mkdir();shutil.copytree(pkg,reg/'linalg')
    # Compile checked-in object-emitter source with both native generations.
    assert (g1/'cao').read_bytes()==(g2/'cao').read_bytes()==(repo/'bootstrap/linux-x64/cao').read_bytes()
    objs=[]
    for g in (g1,g2):
        exe=d/(g.name+'-linalg');invoke(g/'cao',source,exe);objs.append(invoke(exe))
    assert objs[0]==objs[1] and h(objs[0])==a.reference_sha
    def assemble(stem,s):
        dst=d/(stem+'.o');subprocess.run(['as','--64','-o',dst],input=s,check=True);return dst.read_bytes()
    def vec(t):
        return assemble('vectors',b'.text\nret\n.section .rodata,"a",@progbits\n.p2align 4\n.globl test_vectors\ntest_vectors:\n'+b''.join(b'.byte '+str(x).encode()+b'\n' for x in t))
    def package(name,version,items,deps=()):
        folder=name+'-'+version;root=reg/folder;(root/'fragments').mkdir(parents=True)
        lic=(repo/'LICENSE').read_bytes();(root/'LICENSE').write_bytes(lic)
        text=f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\n'
        for entry,b,isobj in items:
            dst=root/'fragments'/(entry+'.cao')
            if isobj:
                data=d/'encode.o';data.write_bytes(b)
                subprocess.run([sys.executable,repo/'verification/armrv-pair/emit.py',data,dst],check=True)
            else:dst.write_bytes(b)
            text+=f'file\tfragment\t{entry}\t{h(dst.read_bytes())}\n'
        (root/'cao.package').write_text(text)
        if deps:(root/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{n}\t{v}\n' for n,v in deps))
        return f'package\t{name}\t{version}\t{folder}\n'
    app=(repo/'examples/native/static-provider.cao').read_bytes()
    provider=assemble('provider',(here/'provider.S').read_bytes())
    bias=(here/'bias.S').read_bytes()
    registry='CAO-REGISTRY\t1\npackage\tcao-linalg\t1.13.0\tlinalg\n'
    registry+=package('app','1.0.0',[('app',app,False),('obj-check',provider,True),('obj-vectors',vec(table),True)],[('cao-linalg','1.13.0'),('provider','^1.0.0')])
    registry+=package('provider','1.0.0',[('obj-bias',assemble('bias',bias),True)])
    db=reg/'cao.registry';db.write_text(registry)
    ws=d/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tapp\n')
    bind=repo/'examples/native/static-provider.caobind';abi=repo/'examples/native/provider/spark.tsv'
    native=g1/'native-toolchain/experimental/linux-x64';target=g1/'native-toolchain/linux-x64'
    aid=d/'id';digest=d/'digest';al=d/'abi.lock'
    digest.write_bytes(invoke(native/'cao-sha256',target,abi))
    invoke(native/'cao-abi-envelope',target,abi,aid)
    al.write_bytes(invoke(native/'cao-sha256',target,abi,'--emit-lock',aid))
    def author(g,dst,workspace=ws,rc=0):
        return invoke(g/'cao-workspace-build','--sdk-managed-author',g,g,reg,workspace,dst,bind,abi,al,'cao_spark_provider',rc=rc)
    def replay(g,dst,approved,rc=0,lock=None,cohort=None,workspace=ws):
        return invoke(g/'cao-workspace-build','--sdk-managed-replay',g,g,reg,workspace,dst,bind,abi,al,'cao_spark_provider',lock or approved/'cao.resolved',cohort or approved/'cao.cohort',rc=rc)
    first=d/'first';author(g1,first)
    out=invoke(first/'app',data=b'\x01')
    assert out==bytes.fromhex('1d06ffff')
    print('first',out.hex(),flush=True)
    second=d/'second';replay(g2,second,first)
    assert tree(first)==tree(second)
    assert invoke(second/'app',data=b'\x01')==out
    assert b'cao-linalg\t1.13.0' in (first/'cao.resolved').read_bytes()
    registry+=package('provider','1.1.0',[('obj-bias',assemble('bias2',bias.replace(b'mov eax,42',b'mov eax,43')),True)])
    db.write_text(registry)
    upgraded=d/'upgraded';author(g2,upgraded)
    new=invoke(upgraded/'app',data=b'\x01')
    assert new==bytes.fromhex('1a06ffff')
    print('new',new.hex(),flush=True)
    old=d/'old';replay(g1,old,first);assert tree(first)==tree(old)
    assert invoke(old/'app',data=b'\x01')==out
    assert new!=out
    version_replay=False
    if a.previous_package:
        assert a.suite in ('legacy','matvec','matinner'), 'previous-package replay uses a separate legacy oracle'
        # Use the unmodified released package, never relabel the current source.
        shutil.copytree(a.previous_package,reg/'linalg-old')
        old_version=(reg/'linalg-old/cao.package').read_text().splitlines()[1].split('\t')[2]
        assert old_version in ('1.0.0','1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0','1.10.0','1.11.0','1.12.0')
        legacy_table=bytearray()
        prior_rows=list(matrix_inner_cases()) if old_version in ('1.11.0','1.12.0') else list(matrix_vector_cases()) if old_version=='1.10.0' else list(u16_vector_cases()) if old_version=='1.9.0' else list(matrix_inner_cases()) if old_version=='1.8.0' else list(trace_cases()) if old_version=='1.7.0' else list(hadamard_cases()) if old_version=='1.6.0' else list(elementwise_cases()) if old_version=='1.5.0' else list(cases(old_version!='1.0.0',old_version in ('1.2.0','1.3.0','1.4.0'),False))
        for method,cap,req,status,expected in prior_rows:
            legacy_table+=struct.pack('<5I',method,cap,len(req),status,len(expected))+req+expected
        legacy_table+=b'\xff'*4
        legacy=package('legacy-app','1.0.0',[('app',app,False),('obj-check',provider,True),('obj-vectors',vec(legacy_table),True)],[('cao-linalg','^1.0.0'),('provider','1.0.0')])
        registry+=f'package\tcao-linalg\t{old_version}\tlinalg-old\n'+legacy
        legacyws=d/'legacyws';legacyws.write_text(ws.read_text().replace('\tapp\t','\tlegacy-app\t'))
        db.write_text(registry.replace('package\tcao-linalg\t1.13.0\tlinalg\n',''))
        before=d/'before-linalg-upgrade';author(g1,before,legacyws)
        assert ('cao-linalg\t'+old_version).encode() in (before/'cao.resolved').read_bytes()
        assert invoke(before/'app',data=b'\x01')==out
        db.write_text(registry)
        after=d/'after-linalg-upgrade';author(g2,after,legacyws)
        assert b'cao-linalg\t1.13.0' in (after/'cao.resolved').read_bytes()
        assert invoke(after/'app',data=b'\x01')==out
        assert (before/'app').read_bytes()!=(after/'app').read_bytes()
        replayed=d/'replayed-linalg-1.0';replay(g2,replayed,before,workspace=legacyws)
        assert tree(before)==tree(replayed)
        assert invoke(replayed/'app',data=b'\x01')==out
        version_replay=True
        print('linalg '+old_version+' -> 1.13.0 and old lock',flush=True)
    # Wrong oracle must fail in actual code, rather than pass on unchanged output.
    mutant=bytearray(table);struct.pack_into('<I',mutant,12,7)
    registry+=package('bad-app','1.0.0',[('app',app,False),('obj-check',provider,True),('obj-vectors',vec(mutant),True)],[('cao-linalg','1.13.0'),('provider','^1.0.0')])
    db.write_text(registry)
    badws=d/'badws';badws.write_text(ws.read_text().replace('\tapp\t','\tbad-app\t'))
    bad=d/'bad';author(g2,bad,badws);invoke(bad/'app',data=b'\x01',rc=99)
    # A stale cohort and modified locked source both fail with no output.
    stale=d/'stale';replay(g2,stale,first,rc=1,lock=upgraded/'cao.resolved');assert not stale.exists()
    installed=reg/'linalg/fragments/obj-linalg.cao';installed.write_bytes(installed.read_bytes()+b'\n')
    broken=d/'broken';replay(g2,broken,first,rc=1);assert not broken.exists()
    result={'runtime':'linux-x86-64','path_empty':True,'compiler_generations_identical':True,'compiler_sha256':h((g1/'cao').read_bytes()),'workspace_tools_unchanged':all((g1/name).read_bytes()==(g2/name).read_bytes() for name in ('cao-workspace-build','cao-workspace-replay','cao-workspace-range','cao-integrity')),'object_generations_identical':True,'object_sha256':h(objs[0]),'methods':['cross3','matmul','vadd','vdot','vsub'] if a.suite=='legacy' else ['transpose','det'] if a.suite=='geometry' else ['matmul u16'] if a.suite=='composition' else ['matadd','matsub'] if a.suite=='elementwise' else ['hadamard'] if a.suite=='hadamard' else ['trace'] if a.suite=='trace' else ['matinner'] if a.suite=='matinner' else ['u16 cross3/vadd/vdot/vsub'] if a.suite=='u16-vector' else ['det 1–8'] if a.suite=='wide-det' else ['matvec'],'suite':a.suite,'case_count':len(rows),'application_runs':4,'method_comparisons_lower_bound':len(rows)*4,'error_output_unchanged':True,'managed_workspace_verified':True,'wrong_oracle_rejected':True,'negative_build_cases':2,'provider_upgrade_and_old_lock':True,'linalg_version_upgrade_and_old_lock':version_replay,'old_stdout_hex':out.hex(),'new_stdout_hex':new.hex()}
    a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
