#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the common integer oracle via the real native managed Linux SDK."""
import argparse,hashlib,json,pathlib,shutil,struct,subprocess,sys,tempfile
from collections import deque
P=pathlib.Path; here=P(__file__).resolve().parent; repo=here.parents[1]
sys.path.insert(0,str(here.parent))
from integer_cases import cases, results, METHODS
p=argparse.ArgumentParser()
p.add_argument('g1',type=P);p.add_argument('g2',type=P)
p.add_argument('--receipt',type=P,required=True)
p.add_argument('--case-part',type=int,choices=(0,1),help=argparse.SUPPRESS)
p.add_argument('--reference-sha',default='c8e5e1d4db323234f485349d08a01290a0bebb40fba311ab596bf6e395df2ede')
p.add_argument("--previous-package",type=P)
p.add_argument("--previous-provider",type=P)
a=p.parse_args(); assert bool(a.previous_package)==bool(a.previous_provider)
if not __debug__:p.error('assertions required')
# The bounded native linker has a 16 KiB aggregate payload limit. Each half
# exercises the real published package with five independent oracle objects.
if a.case_part is None:
    with tempfile.TemporaryDirectory(prefix='cao-number-parts-') as tmp:
        receipts=[]
        for i in (0,1):
            target=P(tmp)/f'part-{i}.json'
            cmd=[sys.executable,'-B',str(P(__file__).resolve()),str(a.g1.resolve()),str(a.g2.resolve()),'--case-part',str(i),'--receipt',str(target),'--reference-sha',a.reference_sha]
            if a.previous_package:cmd+=['--previous-package',str(a.previous_package.resolve()),'--previous-provider',str(a.previous_provider.resolve())]
            subprocess.run(cmd,check=True)
            receipts.append(json.loads(target.read_text()))
        common={k:v for k,v in receipts[0].items() if k not in ('case_count','method_comparisons_lower_bound','application_runs','case_part')}
        assert all(all(other[k]==v for k,v in common.items()) for other in receipts)
        out={**common,'case_count':sum(x['case_count'] for x in receipts),'application_runs':sum(x['application_runs'] for x in receipts),'method_comparisons_lower_bound':sum(x['method_comparisons_lower_bound'] for x in receipts),'case_parts':receipts}
        a.receipt.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out));raise SystemExit(0)
g1,g2=a.g1.resolve(),a.g2.resolve()
env={'PATH':'/nonexistent'}
h=lambda b:hashlib.sha256(b).hexdigest()
def invoke(*cmd,data=b'',rc=0):
    r=subprocess.run(cmd,input=data,capture_output=True,env=env,timeout=1200)
    assert r.returncode==rc,(cmd,r.returncode,rc,r.stdout[:100],r.stderr[:400])
    return r.stdout
# Compact test-only object encoding for the bounded source snapshots.
# All deltas are shortest paths using the six arithmetic instruction pairs.
steps=(('草·',1),('草艹',-1),('曹·',10),('操·',-10),('曹草',16),('操草',-16))
delta={0:''};queue=deque([0])
while queue:
    x=queue.popleft()
    for pair,step in steps:
        y=(x+step)%256
        if y not in delta:
            delta[y]=delta[x]+pair;queue.append(y)
def emit_fixture(data):
    curr=0;out=[]
    for b in data:
        code=min((delta[(b-curr)%256], '··'+delta[b],
                  '操？'+delta[(b-1)%256], '曹？'+delta[(b+1)%256]),key=len)
        out.append(code+'·艹');curr=b
    return ''.join(out).encode()
def tree(p):return {str(x.relative_to(p)):x.read_bytes() for x in p.rglob('*') if x.is_file()}
pkg=repo/'stdlib/native/linux-x64/number'
source=pkg/'fragments/obj-number.cao'
all_rows=list(cases())
assert len(all_rows)==191
rows=all_rows[a.case_part::2]
assert len(rows) in (95,96)
tables=[]
for i in range(5):
    shard=rows[i::5]
    table=bytearray([len(shard)])
    for x,y in shard:
        table+=struct.pack('<HH',x,y)
        for method,(val,status,rem) in zip(METHODS,results(x,y)):
            table+=struct.pack('<HB',val,status)
            if method in ('udivmod','sdivmod'):table+=struct.pack('<H',rem)
    tables.append(table)
with tempfile.TemporaryDirectory(prefix='cao-x64-integer-') as tmp:
    d=P(tmp);reg=d/'registry';reg.mkdir();shutil.copytree(pkg,reg/'number')
    assert (g1/'cao').read_bytes()==(g2/'cao').read_bytes()==(repo/'bootstrap/linux-x64/cao').read_bytes()
    objs=[]
    for g in (g1,g2):
        exe=d/(g.name+'-number');invoke(g/'cao',source,exe);objs.append(invoke(exe))
    assert objs[0]==objs[1] and h(objs[0])==a.reference_sha
    def assemble(stem,s):
        dst=d/(stem+'.o');subprocess.run(['as','--64','-o',dst],input=s,check=True);return dst.read_bytes()
    def vec(i,t):
        label=f'test_vectors_{i}'.encode()
        return assemble('vectors'+str(i),b'.text\nret\n.section .rodata,"a",@progbits\n.p2align 4\n.globl '+label+b'\n'+label+b':\n'+b''.join(b'.byte '+str(x).encode()+b'\n' for x in t))
    def vectors(tbls):
        return [(f'obj-vectors{i}',vec(i,t),True) for i,t in enumerate(tbls)]
    def package(name,version,items,deps=()):
        folder=name+'-'+version;root=reg/folder;(root/'fragments').mkdir(parents=True)
        lic=(repo/'LICENSE').read_bytes();(root/'LICENSE').write_bytes(lic)
        text=f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\n'
        for entry,b,isobj in items:
            dst=root/'fragments'/(entry+'.cao')
            if isobj:
                dst.write_bytes(emit_fixture(b))
            else:dst.write_bytes(b)
            assert dst.stat().st_size<=65536,(dst,dst.stat().st_size)
            text+=f'file\tfragment\t{entry}\t{h(dst.read_bytes())}\n'
        (root/'cao.package').write_text(text)
        if deps:(root/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{n}\t{v}\n' for n,v in deps))
        return f'package\t{name}\t{version}\t{folder}\n'
    app=(repo/'examples/native/static-provider.cao').read_bytes()
    provider=assemble('provider',(here/'provider.S').read_bytes())
    bias=(here/'bias.S').read_bytes()
    registry='CAO-REGISTRY\t1\npackage\tcao-number\t1.4.0\tnumber\n'
    registry+=package('app','1.0.0',[('app',app,False),('obj-check',provider,True),*vectors(tables)],[('cao-number','1.4.0'),('provider','^1.0.0')])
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
    assert b'cao-number\t1.4.0' in (first/'cao.resolved').read_bytes()
    registry+=package('provider','1.1.0',[('obj-bias',assemble('bias2',bias.replace(b'mov eax,42',b'mov eax,43')),True)])
    db.write_text(registry)
    upgraded=d/'upgraded';author(g2,upgraded)
    new=invoke(upgraded/'app',data=b'\x01')
    assert new==bytes.fromhex('1a06ffff')
    print('new',new.hex(),flush=True)
    old=d/'old';replay(g1,old,first);assert tree(first)==tree(old)
    assert invoke(old/'app',data=b'\x01')==out
    assert new!=out
    # Wrong oracle must fail in actual code, rather than pass on unchanged output.
    mutant=[bytearray(t) for t in tables];mutant[0][7]=7
    registry+=package('bad-app','1.0.0',[('app',app,False),('obj-check',provider,True),*vectors(mutant)],[('cao-number','1.4.0'),('provider','^1.0.0')])
    db.write_text(registry)
    badws=d/'badws';badws.write_text(ws.read_text().replace('\tapp\t','\tbad-app\t'))
    bad=d/'bad';author(g2,bad,badws);invoke(bad/'app',data=b'\x01',rc=99)
    number_upgrade=False
    if a.previous_package:
        shutil.copytree(a.previous_package.resolve(),reg/'number-old')
        legacy_tables=[]
        for i in range(5):
            shard=all_rows[:175][a.case_part::2][i::5];tbl=bytearray([len(shard)])
            for x,y in shard:
                tbl+=struct.pack('<HH',x,y)
                for method,(val,status,rem) in zip(METHODS[:22],results(x,y)):
                    tbl+=struct.pack('<HB',val,status)
                    if method in ('udivmod','sdivmod'):tbl+=struct.pack('<H',rem)
            legacy_tables.append(tbl)
        old_provider=assemble('legacy-check',a.previous_provider.read_bytes())
        legacy_registry='CAO-REGISTRY\t1\npackage\tcao-number\t1.3.0\tnumber-old\n'
        legacy_registry+=package('legacy-app','1.0.0',[('app',app,False),('obj-check',old_provider,True),*vectors(legacy_tables)],[('cao-number','^1.0.0'),('provider','1.0.0')])
        legacy_registry+='package\tprovider\t1.0.0\tprovider-1.0.0\n'
        legacy_ws=d/'legacy-ws';legacy_ws.write_text(ws.read_text().replace('require\tapp','require\tlegacy-app').replace('use\tapp','use\tlegacy-app'))
        db.write_text(legacy_registry)
        before=d/'number-before';author(g1,before,workspace=legacy_ws)
        assert b'cao-number\t1.3.0' in (before/'cao.resolved').read_bytes()
        db.write_text(legacy_registry+'package\tcao-number\t1.4.0\tnumber\n')
        after=d/'number-after';author(g2,after,workspace=legacy_ws)
        assert b'cao-number\t1.4.0' in (after/'cao.resolved').read_bytes()
        pinned=d/'number-pinned';replay(g2,pinned,before,workspace=legacy_ws);assert tree(before)==tree(pinned)
        for path in (before,after,pinned):assert invoke(path/'app',data=b'\x01')==out
        db.write_text(registry)
        number_upgrade=True
    # A stale cohort and modified locked source both fail with no output.
    stale=d/'stale';replay(g2,stale,first,rc=1,lock=upgraded/'cao.resolved');assert not stale.exists()
    installed=reg/'number/fragments/obj-number.cao';installed.write_bytes(installed.read_bytes()+b'\n')
    broken=d/'broken';replay(g2,broken,first,rc=1);assert not broken.exists()
    result={'runtime':'linux-x86-64','path_empty':True,'compiler_generations_identical':True,'compiler_sha256':h((g1/'cao').read_bytes()),'workspace_tools_unchanged':all((g1/name).read_bytes()==(g2/name).read_bytes() for name in ('cao-workspace-build','cao-workspace-replay','cao-workspace-range','cao-integrity')),'object_generations_identical':True,'object_sha256':h(objs[0]),'methods':METHODS,'case_count':len(rows),'case_part':a.case_part,'application_runs':4,'method_comparisons_lower_bound':len(rows)*len(METHODS)*4,'packed_result_status_remainder_checked':True,'managed_workspace_verified':True,'wrong_oracle_rejected':True,'negative_build_cases':2,'provider_upgrade_and_old_lock':True,'number_upgrade_and_old_lock':number_upgrade,'old_stdout_hex':out.hex(),'new_stdout_hex':new.hex()}
    a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
