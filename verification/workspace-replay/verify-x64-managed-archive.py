#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native declared archive source packages: auto closure, exact cohort replay."""
import argparse, hashlib, json, pathlib, subprocess, sys, tempfile
P=pathlib.Path;R=P(__file__).resolve().parents[2]
ap=argparse.ArgumentParser();ap.add_argument('g1',type=P);ap.add_argument('g2',type=P);ap.add_argument('--receipt',type=P,required=True);a=ap.parse_args()
G1,G2=a.g1.resolve(),a.g2.resolve()
def h(b):return hashlib.sha256(b).hexdigest()
def run(*args,ok=True,inp=b''):
    r=subprocess.run(args,input=inp,capture_output=True,env={'PATH':'/nonexistent'},timeout=900)
    assert (r.returncode==0)==ok,(args,r.returncode,r.stdout[:300],r.stderr[:300])
    return r.stdout
def tree(p):return {str(x.relative_to(p)):x.read_bytes() for x in p.rglob('*') if x.is_file()}
with tempfile.TemporaryDirectory(prefix='cao-managed-archive-') as tmp:
    w=P(tmp);reg=w/'registry';reg.mkdir()
    fix=R/'verification/four-object'
    def assemble(name,code):
        p=w/(name+'.o');subprocess.run(['as','--64','-o',p],input=code,check=True);return p
    spark=assemble('spark',(fix/'spark.S').read_bytes());helper=assemble('helper',(fix/'helper.S').read_bytes())
    constants=assemble('constants',(fix/'constants.S').read_bytes());ret=assemble('return',(fix/'return.S').read_bytes())
    unused=assemble('unused',b'.text\n.globl ignored_unused\nignored_unused: ud2\n')
    def archive(name,*objects):
        p=w/(name+'.a');subprocess.run(['ar','rcsD',p,*objects],check=True);return p.read_bytes()
    arc1=archive('primary',unused,spark,ret)
    arc2=archive('secondary',constants,helper)
    lic=(R/'LICENSE').read_bytes()
    def package(name,version,items,deps=()):
        folder=name+'-'+version;p=reg/folder;(p/'fragments').mkdir(parents=True)
        (p/'LICENSE').write_bytes(lic)
        manifest=f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\n'
        for entry,data in items:
            src=p/'fragments'/(entry+'.cao')
            if entry.startswith('arc-'):
                raw=w/'encode.a';raw.write_bytes(data)
                subprocess.run([sys.executable,R/'verification/armrv-pair/emit.py','--archive',raw,src],check=True)
            elif entry.startswith('obj-'):
                raw=w/'encode.o';raw.write_bytes(data)
                subprocess.run([sys.executable,R/'verification/armrv-pair/emit.py',raw,src],check=True)
            else:src.write_bytes(data)
            manifest+=f'file\tfragment\t{entry}\t{h(src.read_bytes())}\n'
        (p/'cao.package').write_text(manifest)
        if deps:(p/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t^1.0.0\n' for x in deps))
        return f'package\t{name}\t{version}\t{folder}\n'
    app=(R/'examples/native/static-provider.cao').read_bytes()
    rows=[package('app','1.0.0',[('app',app)],['pkg-a']),package('pkg-a','1.0.0',[('arc-core',arc1)],['pkg-b']),package('pkg-b','1.0.0',[('arc-data',arc2)])]
    # An unrelated archive must not be scanned.
    rows.append(package('unused','1.0.0',[('arc-duplicate',arc1)]))
    registry=reg/'cao.registry'
    def write_registry():registry.write_text('CAO-REGISTRY\t1\n'+''.join(reversed(rows)))
    write_registry()
    ws=w/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tapp\n')
    bind=R/'examples/native/static-provider.caobind';abi=R/'examples/native/provider/spark.tsv'
    native=G1/'native-toolchain/experimental/linux-x64';target=G1/'native-toolchain/linux-x64'
    aid=w/'id';digest=w/'digest';al=w/'abi.lock'
    digest.write_bytes(run(native/'cao-sha256',target,abi));run(native/'cao-abi-envelope',target,abi,aid)
    al.write_bytes(run(native/'cao-sha256',target,abi,'--emit-lock',aid))
    entry='cao_spark_provider'
    def author(g,out,ok=True):
        return run(g/'cao-workspace-build','--sdk-managed-author',g,g,reg,ws,w/out,bind,abi,al,entry,ok=ok)
    def replay(g,out,approved,ok=True,lock=None,cohort=None):
        return run(g/'cao-workspace-build','--sdk-managed-replay',g,g,reg,ws,w/out,bind,abi,al,entry,lock or w/approved/'cao.resolved',cohort or w/approved/'cao.cohort',ok=ok)
    author(G1,'first')
    print('fresh',flush=True)
    replay(G2,'second','first')
    assert tree(w/'first')==tree(w/'second')
    out=run(w/'first/app',inp=b'\x01');print('initial',out.hex(),flush=True)
    locked=(w/'first/cao.resolved').read_text();assert 'unused' not in locked
    uses=[line.split('\t') for line in locked.splitlines() if line.startswith('use\t')]
    assert [(x[1],x[4]) for x in uses]==[('app','app'),('pkg-a','arc-core'),('pkg-b','arc-data')]
    cohort=(w/'first/cao.cohort').read_text().splitlines()
    assert cohort[0]=='CAO-COHORT\t3\tx86-64\t4\t2' and cohort[-2:]==[h(arc1),h(arc2)],cohort
    plan=(w/'first/plan/build.csp').read_bytes();assert b'ARC1\n' in plan
    # Check exact native explicit-object oracle without archive discovery.
    pair=[]
    for raw in (spark,helper,constants,ret):
        lock=w/(raw.stem+'.lock');lock.write_bytes(run(native/'cao-sha256',target,raw,'--emit-object-lock',aid,digest));pair += [raw,lock]
    run(native/'cao-bound-schedule','--native-bound-many',G1,w/'oracle',R/'examples/native/static-provider.cao',bind,abi,al,*pair,entry)
    assert (w/'oracle').read_bytes()==(w/'first/app').read_bytes()
    changed=assemble('changed',(fix/'constants.S').read_bytes().replace(b'.long 3',b'.long 4'))
    arc3=archive('updated',changed,helper)
    rows.append(package('pkg-b','1.1.0',[('arc-data',arc3)]));write_registry()
    author(G2,'upgrade');new=run(w/'upgrade/app',inp=b'\x01');assert new!=out;print('upgrade',new.hex(),flush=True)
    replay(G1,'older','first');assert tree(w/'first')==tree(w/'older')
    replay(G1,'up-replay','upgrade');assert tree(w/'upgrade')==tree(w/'up-replay')
    def refuse(g,name,approved=None,**kwargs):
        if approved:replay(g,name,approved,False,**kwargs)
        else:author(g,name,False)
        assert not (w/name).exists()
    refuse(G2,'stale','first',lock=w/'upgrade/cao.resolved')
    src=reg/'pkg-b-1.0.0/fragments/arc-data.cao';orig=src.read_bytes();src.write_bytes(orig+b'\n')
    refuse(G2,'tampered','first');src.write_bytes(orig)
    bad=w/'bad-cohort';bad.write_text('\n'.join(cohort[:-1]+['0'*64])+'\n')
    refuse(G2,'tampered-archive-hash','first',cohort=bad)
    # New selected version missing a strong member; malformed and ambiguous archives.
    rows.append(package('pkg-b','1.2.0',[('arc-data',archive('missing',constants))]));write_registry();refuse(G2,'missing')
    rows.pop();rows.append(package('pkg-b','1.3.0',[('arc-data',archive('duplicate',constants,helper,spark))]));write_registry();refuse(G2,'duplicate')
    rows.pop()
    # Malformed ordinary object source is not an acceptable mixed input.
    rows.append(package('pkg-b','1.4.0',[('arc-data',arc2),('obj-mixed',spark.read_bytes()),('obj-duplicate',spark.read_bytes())]));write_registry();refuse(G2,'mixed-duplicate')
    rows.pop();write_registry()
    # Full archive hash changes when only an unused member changes, even if image is identical.
    unused2=assemble('unused2',b'.text\n.globl ignored_unused\nignored_unused: ret\n')
    arc4=archive('unused-changed',unused2,spark,ret)
    rows.append(package('pkg-a','1.1.0',[('arc-core',arc4)],['pkg-b']));write_registry();author(G1,'unused-upgrade')
    assert (w/'unused-upgrade/app').read_bytes()==(w/'upgrade/app').read_bytes()
    assert (w/'unused-upgrade/cao.cohort').read_bytes()!=(w/'upgrade/cao.cohort').read_bytes()
    refuse(G2,"unused-old-cohort","upgrade",lock=w/"unused-upgrade/cao.resolved")
    # The entry discovers a different closure size without an arity argument.
    ret5=assemble('return5',(fix/'return.S').read_bytes().replace(b'jmp cao_bias_core',b'jmp managed_extra'))
    extra=assemble('extra',b'.text\n.globl managed_extra\nmanaged_extra: jmp cao_bias_core\n')
    arc5=archive('five-members',unused2,spark,ret5,extra)
    rows.append(package('pkg-a','1.2.0',[('arc-core',arc5)],['pkg-b']));write_registry();author(G2,'five')
    assert run(w/'five/app',inp=b'\x01')==new
    assert (w/'five/cao.cohort').read_text().splitlines()[0]=='CAO-COHORT\t3\tx86-64\t5\t2'
    replay(G1,'five-replay','five');assert tree(w/'five')==tree(w/'five-replay')
    # Explicit root and data objects, plus archive dependencies. Extra explicit
    # object requires a member that is not reachable from the root.
    aux=assemble('aux',b'.text\n.globl aux_entry\naux_entry: jmp aux_target\n')
    aux_target=assemble('aux-target',b'.text\n.globl aux_target\naux_target: ret\n')
    arc6=archive('mixed-core',unused2,ret,helper,aux_target)
    rows.append(package('pkg-a','1.3.0',[('obj-root',spark.read_bytes()),('arc-core',arc6)],['pkg-b']))
    rows.append(package('pkg-b','1.5.0',[('obj-constants',changed.read_bytes()),('obj-aux',aux.read_bytes())]));write_registry()
    author(G1,'mixed');assert run(w/'mixed/app',inp=b'\x01')==new
    replay(G2,'mixed-replay','mixed');assert tree(w/'mixed')==tree(w/'mixed-replay')
    mc=(w/'mixed/cao.cohort').read_text().splitlines()
    assert mc[0]=='CAO-COHORT\t3\tx86-64\t6\t1' and mc[-1]==h(arc6),mc
    assert (w/'mixed/plan/build.csp').read_bytes().count(b'ARC1\n')==1
    pair=[]
    for raw in (spark,aux,changed,helper,aux_target,ret):
        lock=w/(raw.stem+'-mixed.lock');lock.write_bytes(run(native/'cao-sha256',target,raw,'--emit-object-lock',aid,digest));pair += [raw,lock]
    run(native/'cao-bound-schedule','--native-bound-many',G1,w/'mixed-oracle',R/'examples/native/static-provider.cao',bind,abi,al,*pair,entry)
    assert run(w/'mixed-oracle',inp=b'\x01')==new
    assert (w/'mixed-oracle').read_bytes()==(w/'mixed/app').read_bytes()
    # The old archive-only lock remains replayable even after both source
    # packages change roles. Missing explicit dependency and stale mixed lock fail.
    replay(G1,'archive-old','first');assert tree(w/'first')==tree(w/'archive-old')
    refuse(G2,'mixed-stale','first',lock=w/'mixed/cao.resolved')
    rows.append(package('pkg-a','1.4.0',[('obj-root',spark.read_bytes()),('arc-core',archive('mixed-missing',ret,helper))],['pkg-b']));write_registry()
    refuse(G2,'mixed-missing')
    result={'runtime' :'linux-x86-64','path_empty':True,'managed_archive_source_packages':2,'members_selected':[4,5],'members_unused':1,'fresh_and_replay_two_generations':True,'explicit_object_image_identical':True,'original_stdout_hex':out.hex(),'upgrade_stdout_hex':new.hex(),'full_archive_hash_pinned':True,'unused_member_change_rejected_old_cohort':True,'negative_cases':9,'old_lock_replayed':True,'mixed_object_archive_profile':True,'mixed_objects_selected':6,'explicit_transitive_demand':True}
    a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
