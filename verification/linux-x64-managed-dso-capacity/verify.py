#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Declared source objects, archive closure and DSO pins through G1/G2."""
import hashlib,json,os,pathlib,subprocess,sys,tempfile,time
P=pathlib.Path
R=P(__file__).resolve().parents[2]
OLD,G1,G2,L1,L2,OLD_L=map(lambda p:P(p).resolve(),sys.argv[1:7])
# archives=None means ordinary-only; 0 means archive-only; positive mixed.
cases=[(8,None),(9,None),(65,None),(8,2),(9,0),(65,33),(129,65)]
if os.getenv('CAO_DSO_GATE'):cases=[(17,None),(17,9)]
if os.getenv('CAO_DSO_LARGE'):cases=[(1001,None)]
if os.getenv('CAO_DSO_SMOKE'):cases=[(8,None),(9,None),(8,2),(9,0),(65,33)]
def h(b):return hashlib.sha256(b).hexdigest()
def run(*args,ok=True,inp=None,lib=None):
    env={'PATH':'/nonexistent'}
    if lib:env['LD_LIBRARY_PATH']=str(lib)
    r=subprocess.run(list(map(str,args)),input=inp,env=env,capture_output=True,timeout=3600)
    assert (r.returncode==0)==ok,(args[0],args[1],r.returncode,r.stderr[-500:])
    return r.stdout
def tree(p):return {str(x.relative_to(p)):h(x.read_bytes()) for x in p.rglob('*') if x.is_file()}
def absent(p):
    assert not p.exists(),p
    assert not list(p.parent.glob(p.name+'.cao-replay.*')),p
with tempfile.TemporaryDirectory(prefix='cao-managed-dso-capacity-') as td:
    w=P(td);native=L1/'native-toolchain/experimental/linux-x64';target=L1/'native-toolchain/linux-x64'
    bind=R/'examples/native/static-provider.caobind';abi=R/'examples/native/provider/spark.tsv';app=R/'examples/native/static-provider.cao'
    aid=w/'id';digest=w/'digest';al=w/'abi.lock'
    digest.write_bytes(run(native/'cao-sha256',target,abi));run(native/'cao-abi-envelope',target,abi,aid)
    al.write_bytes(run(native/'cao-sha256',target,abi,'--emit-lock',aid));lic=(R/'LICENSE').read_bytes()
    def as_obj(base,name,code):
        raw=base/(name+'.o');subprocess.run(['as','--64','-o',raw],input=code.encode(),check=True);return raw
    aa=as_obj(w,'a','.text\n.globl first_cao\n.type first_cao,@function\nfirst_cao: mov $4,%eax; ret\n.data\n.globl external_data\n.type external_data,@object\nexternal_data: .long 3\n.size external_data,4\n')
    bb=as_obj(w,'b','.text\n.globl old_impl\n.type old_impl,@function\nold_impl: mov $5,%eax; ret\n.symver old_impl,choice_cao@CAO_1\n')
    ver=w/'version';ver.write_text('CAO_1 { global: choice_cao; local: *; };\n')
    dsos=[]
    for name,obj,xtra in [('libcao_managed_a.so',aa,[]),('libcao_managed_b.so',bb,['--version-script',ver])]:
        out=w/name
        subprocess.run(['ld','-shared','-s','-z','noseparate-code','--hash-style=sysv','-soname',name,'-o',out,obj,*xtra],check=True)
        subprocess.run([sys.executable,R/'verification/dynamic-versioned/strip-sections.py',out],check=True)
        dsos.append(out)
    receipt={'cases':[],'refusals':[]}
    for n,explicit in cases:
        base=w/f'n{n}-{explicit}';base.mkdir();reg=base/'registry';reg.mkdir()
        spark=(R/'verification/two-object-ro/spark.S').read_text().replace('call cao_test_bias','call chain_1')
        objs=[as_obj(base,'spark',spark)]
        for i in range(1,n-2):
            nxt=f'chain_{i+1}' if i<n-3 else 'cao_test_bias'
            objs.append(as_obj(base,f'chain-{i:05d}',f'.text\n.globl chain_{i}\nchain_{i}: jmp {nxt}\n'))
        objs.append(as_obj(base,'bridge',(R/'verification/dynamic-auto/bridge.S').read_text()))
        objs.append(as_obj(base,'helper','.text\n.globl cao_external_bias\n.type cao_external_bias,@function\ncao_external_bias:\n push %rbx\n call first_cao\n mov %eax,%ebx\n mov external_data@GOTPCREL(%rip),%rax\n add (%rax),%ebx\n mov choice@GOTPCREL(%rip),%rax\n call *%rax\n add %ebx,%eax\n pop %rbx\n ret\n.symver choice,choice_cao@CAO_1\n'))
        assert len(objs)==n
        num_explicit=n if explicit is None else explicit
        arcs=[]
        for j in range(num_explicit,n):
            ar=base/f'arc-{j:05d}.a';subprocess.run(['ar','rcsD',ar,objs[j]],check=True);arcs.append(ar)
        rows=[]
        def pack(name,items,deps=()):
            root=reg/(name+'-1.0.0');(root/'fragments').mkdir(parents=True);(root/'LICENSE').write_bytes(lic)
            m=f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\n'
            for entry,raw in items:
                dst=root/'fragments'/(entry+'.cao')
                if entry=='app':dst.write_bytes(raw.read_bytes())
                else:subprocess.run([sys.executable,R/'verification/armrv-pair/emit.py',*(['--archive'] if entry.startswith('arc-') else []),raw,dst],check=True)
                m+=f'file\tfragment\t{entry}\t{h(dst.read_bytes())}\n'
            (root/'cao.package').write_text(m)
            if deps:(root/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t^1.0.0\n' for x in deps))
            rows.append(f'package\t{name}\t1.0.0\t{root.name}\n')
        inputs=[(f'obj-{j:05d}',o) for j,o in enumerate(objs[:num_explicit])]+[(f'arc-{j:05d}',a) for j,a in enumerate(arcs,num_explicit)]
        groups=[(f'p-{i//8:04d}',inputs[i:i+8]) for i in range(0,len(inputs),8)]
        pack('app',[('app',app)],[groups[0][0],'shared'])
        for j,(name,items) in enumerate(groups):pack(name,list(reversed(items)),[groups[j+1][0]] if j+1<len(groups) else [])
        pack('shared',[('dso-a',dsos[0]),('dso-b',dsos[1])])
        pack('unused',[('dso-unused',dsos[0])])
        (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(reversed(rows)))
        ws=base/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t^1.0.0\nuse\tapp\tfragment\tapp\n')
        def author(sdk,root,out,ok=True):
            return run(sdk/'cao-workspace-build','--sdk-managed-author',sdk,root,reg,ws,out,bind,abi,al,'cao_spark_provider',ok=ok)
        def replay(sdk,root,out,lock,cohort,ok=True):
            return run(sdk/'cao-workspace-build','--sdk-managed-replay',sdk,root,reg,ws,out,bind,abi,al,'cao_spark_provider',lock,cohort,ok=ok)
        first=base/'first';second=base/'second';legacy=base/'legacy';oracle=base/'oracle'
        begin=time.monotonic();author(G1,L1,first);elapsed=round(time.monotonic()-begin,3)
        replay(G2,L2,second,first/'cao.resolved',first/'cao.cohort');assert tree(first)==tree(second)
        pairs=[]
        for o in objs:
            lock=o.with_suffix('.lock');lock.write_bytes(run(native/'cao-sha256',target,o,'--emit-object-lock',aid,digest));pairs.extend([o,lock])
        pins=sum((['--shared-pin',p,h(p.read_bytes())] for p in dsos),[])
        run(native/'cao-bound-schedule','--native-bound-many',L1,oracle,app,bind,abi,al,*pairs,'cao_spark_provider',*pins)
        expected=run(oracle,inp=b'\x01',lib=w)
        assert expected==bytes.fromhex('8f06ffff')
        assert (first/'app').read_bytes()==oracle.read_bytes() and run(second/'app',inp=b'\x01',lib=second/'lib')==expected
        expected_files={p.name:h(p.read_bytes()) for p in dsos}
        assert tree(first/'lib')==expected_files
        cohort=first/'cao.cohort';lock=first/'cao.resolved';plan=first/'plan/build.csp'
        lines=cohort.read_text().splitlines()
        shape=f'CAO-COHORT\t4\tx86-64\t{n}\t{len(arcs)}\t2' if arcs else f'CAO-COHORT\t2\tx86-64\t{n}\t2'
        assert lines[0]==shape and len(lines)==7+2*n+4+len(arcs)
        tail=sum(([p.name,h(p.read_bytes())] for p in dsos),[])+[h(a.read_bytes()) for a in arcs]
        assert lines[-len(tail):]==tail
        uses=[r.split('\t') for r in lock.read_text().splitlines() if r.startswith('use\t')];assert len(uses)==len(inputs)+3 and 'unused' not in lock.read_text()
        assert plan.read_bytes().count(b'DSO1\n')==1 and len(plan.read_bytes())==(15 if arcs else 10)+65*(len(inputs)+3)
        old_elapsed=None
        if n<=8:
            old_begin=time.monotonic();author(OLD,OLD_L,legacy);old_elapsed=round(time.monotonic()-old_begin,3);assert tree(legacy)==tree(first)
        elif n==9:author(OLD,OLD_L,legacy,False);absent(legacy)
        record={'objects':n,'explicit_objects':num_explicit,'archives':len(arcs),'packages':len(groups)+2,'plan_bytes':plan.stat().st_size,'cohort_bytes':cohort.stat().st_size,'lock_bytes':lock.stat().st_size,'app_sha256':h(oracle.read_bytes()),'result_hex':expected.hex(),'author_seconds':elapsed,'old_author_seconds':old_elapsed,'reviewed_exact':True,'old_exact':n<=8}
        receipt['cases'].append(record);print(json.dumps(record),flush=True)
        if (n,explicit)==cases[-1] and not os.getenv('CAO_DSO_LARGE'):
            def bad(tag,l=lock,c=cohort):
                dest=base/('bad-'+tag);replay(G2,L2,dest,l,c,False);absent(dest);receipt['refusals'].append(tag)
            f=base/'bad-lock';ls=lock.read_text().splitlines();f.write_text('\n'.join(ls[:-1])+'\n');bad('missing-last-role',f)
            f=base/'bad-cohort';f.write_text('\n'.join(lines[:-1]+['0'*64])+'\n');bad('late-digest',c=f)
            f=base/'bad-dso';badlines=list(lines);badlines[-len(tail)+1]='0'*64;f.write_text('\n'.join(badlines)+'\n');bad('dso-digest',c=f)
            s=reg/'shared-1.0.0/fragments/dso-b.cao';original=s.read_bytes();s.write_bytes(original+b' ');bad('last-dso-source-mutated');s.write_bytes(original)
            before=tree(first);author(G2,L2,first,False);assert tree(first)==before and not list(base.glob('first.cao-replay.*'));receipt['refusals'].append('no-overwrite')
    print(json.dumps(receipt,indent=2),flush=True)
