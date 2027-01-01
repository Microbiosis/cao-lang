#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Real pinned package discovery, source emission, reviewed linking, and failures."""
import hashlib,json,os,pathlib,statistics,subprocess,sys,tempfile,time
P=pathlib.Path
R=P(__file__).resolve().parents[2]
OLD,G1,G2,L=map(lambda p:P(p).resolve(),sys.argv[1:5])
counts=list(map(int,sys.argv[5:])) or [4,8,9,17,65,129,257]
def h(b):return hashlib.sha256(b).hexdigest()
def run(*args,ok=True,inp=None):
    r=subprocess.run(list(map(str,args)),input=inp,env={'PATH':'/nonexistent'},capture_output=True,timeout=3600)
    assert (r.returncode==0)==ok,(args[0],args[1],r.returncode,r.stderr[-500:])
    return r.stdout
def tree(p):return {str(x.relative_to(p)):h(x.read_bytes()) for x in p.rglob('*') if x.is_file()}
def absent(p):
    assert not p.exists(),p
    assert not list(p.parent.glob(p.name+'.cao-replay.*')),p
with tempfile.TemporaryDirectory(prefix='cao-native-managed-many-') as td:
    w=P(td);native=L/'native-toolchain/experimental/linux-x64';target=L/'native-toolchain/linux-x64'
    bind=R/'examples/native/static-provider.caobind'; abi=R/'examples/native/provider/spark.tsv'
    app=R/'examples/native/static-provider.cao'
    aid=w/'id';d=w/'digest';al=w/'abi.lock'
    d.write_bytes(run(native/'cao-sha256',target,abi));run(native/'cao-abi-envelope',target,abi,aid)
    al.write_bytes(run(native/'cao-sha256',target,abi,'--emit-lock',aid))
    lic=(R/'LICENSE').read_bytes()
    receipt={'counts':[],'refusals':[]}
    def fixture(n):
        base=w/f'n{n}';base.mkdir();reg=base/'registry';reg.mkdir()
        def assemble(name,code):
            raw=base/(name+'.o')
            subprocess.run(['as','--64','-o',raw],input=code.encode(),check=True)
            return raw
        fix=R/'verification/four-object'
        objs=[assemble(x,(fix/(x+'.S')).read_text()) for x in ['spark','helper','constants']]
        folded=(fix/'return.S').read_text()
        if n>4:folded=folded.replace('jmp cao_bias_core','jmp chain_1')
        objs.append(assemble('return',folded))
        for i in range(1,n-3):
            nxt=f'chain_{i+1}' if i<n-4 else 'cao_bias_core'
            code=f'.intel_syntax noprefix\n.text\n.globl chain_{i}\nchain_{i}: add eax,1\n jmp {nxt}\n'
            objs.append(assemble(f'chain{i}',code));folded+=code
        # Localize the folded oracle labels so its symbol table does not
        # become the bottleneck when testing a large real cross-object chain.
        folded='\n'.join(line for line in folded.splitlines() if not line.startswith('.globl chain_'))+'\n'
        folded=folded.replace('chain_','.Lchain_')
        oracle=[*objs[:3],assemble('folded',folded)]
        rows=[]
        def pack(name,items,deps=()):
            root=reg/(name+'-1.0.0');(root/'fragments').mkdir(parents=True)
            (root/'LICENSE').write_bytes(lic)
            m=f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\n'
            for entry,raw,isobj in items:
                dst=root/'fragments'/(entry+'.cao')
                if isobj:subprocess.run([sys.executable,R/'verification/armrv-pair/emit.py',raw,dst],check=True)
                else:dst.write_bytes(raw.read_bytes())
                m+=f'file\tfragment\t{entry}\t{h(dst.read_bytes())}\n'
            (root/'cao.package').write_text(m)
            if deps:(root/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t^1.0.0\n' for x in deps))
            rows.append(f'package\t{name}\t1.0.0\t{root.name}\n')
            return root
        # Group independent live providers into packages; reach all via deps.
        groups=[(f'pkg-{i//8:04d}',list(enumerate(objs[i:i+8],i))) for i in range(0,n,8)]
        pack('app',[('app',app,False)],[groups[0][0]])
        for j,(name,group) in enumerate(groups):
            pack(name,[(f'obj-{i:05d}',raw,True) for i,raw in reversed(group)], [groups[j+1][0]] if j+1<len(groups) else [])
        pack('unused',[('obj-unused',objs[0],True)])
        (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(reversed(rows)))
        ws=base/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t^1.0.0\nuse\tapp\tfragment\tapp\n')
        def author(sdk,out,ok=True):return run(sdk/'cao-workspace-build','--sdk-managed-author',sdk,L,reg,ws,out,bind,abi,al,'cao_spark_provider',ok=ok)
        def replay(sdk,out,lock,cohort,ok=True):return run(sdk/'cao-workspace-build','--sdk-managed-replay',sdk,L,reg,ws,out,bind,abi,al,'cao_spark_provider',lock,cohort,ok=ok)
        def direct(providers,out):
            pairs=[]
            for raw in providers:
                lock=raw.with_suffix('.lock')
                if not lock.exists():lock.write_bytes(run(native/'cao-sha256',target,raw,'--emit-object-lock',aid,d))
                pairs.extend((raw,lock))
            run(native/'cao-bound-schedule','--native-bound-many',L,out,app,bind,abi,al,*pairs,'cao_spark_provider')
            return run(out,inp=b'\x01')
        first=base/'first';second=base/'second';legacy=base/'legacy';fold=base/'folded-app';raw=base/'raw-app'
        start=time.monotonic();author(G1,first);elapsed=round(time.monotonic()-start,3)
        replay(G2,second,first/'cao.resolved',first/'cao.cohort')
        assert tree(first)==tree(second)
        expected=direct(oracle,fold)
        assert run(first/'app',inp=b'\x01')==expected==direct(objs,raw)
        assert (first/'app').read_bytes()==raw.read_bytes()
        lock=first/'cao.resolved';cohort=first/'cao.cohort'
        uses=[r.split('\t') for r in lock.read_text().splitlines() if r.startswith('use\t')]
        assert len(uses)==n+1 and [(r[1],r[4]) for r in uses[1:]]==sorted((r[1],r[4]) for r in uses[1:])
        assert 'unused' not in lock.read_text()
        plan=first/'plan/build.csp';assert len(plan.read_bytes())==5+65*(n+1)
        for j in range(n+1):
            assert h((first/f'plan/{j:03d}.cao').read_bytes())==plan.read_text().splitlines()[j+1]
        assert cohort.read_text().splitlines()[0]==f'CAO-COHORT\t1\tx86-64\t{n}'
        assert len(cohort.read_text().splitlines())==7+2*n
        if n<=8:
            author(OLD,legacy);assert tree(first)==tree(legacy)
        elif n==9:
            author(OLD,legacy,False);absent(legacy)
        assert not list(base.glob('*.cao-replay.*'))
        if n==8 and os.getenv('CAO_TEST_BENCH')=='1':
            timings={'old':[],'new':[]}
            # Alternating identical author workloads, process-tree wait4
            # resource samples. Concurrent SDK gates can add timing noise.
            for j in range(3):
                for tag,sdk in [('old',OLD),('new',G1)]:
                    out=base/f'bench-{tag}-{j}'
                    args=list(map(str,[sdk/'cao-workspace-build','--sdk-managed-author',sdk,L,reg,ws,out,bind,abi,al,'cao_spark_provider']))
                    begin=time.monotonic()
                    pid=os.posix_spawn(args[0],args,{'PATH':'/nonexistent'})
                    _,status,usage=os.wait4(pid,0)
                    assert status==0 and tree(out)==tree(first)
                    timings[tag].append({'seconds':round(time.monotonic()-begin,3),'max_rss_kib':usage.ru_maxrss})
            receipt['same_eight_object_benchmark']={tag:{'samples':samples,'median_seconds':statistics.median([v['seconds'] for v in samples]),'max_rss_kib':max(v['max_rss_kib'] for v in samples)} for tag,samples in timings.items()}
        record={'objects':n,'packages':len(groups)+1,'result_hex':expected.hex(),'app_sha256':h(raw.read_bytes()),'plan_bytes':plan.stat().st_size,'cohort_bytes':cohort.stat().st_size,'dependency_lock_bytes':lock.stat().st_size,'legacy_exact':n<=8,'author_seconds':elapsed,'replay_exact':True}
        receipt['counts'].append(record);print(json.dumps(record),flush=True)
        if n==max(counts) and os.getenv('CAO_TEST_POSITIVE_ONLY')!='1':
            def bad(tag,lockfile=lock,cohortfile=cohort):
                out=base/('bad-'+tag);replay(G2,out,lockfile,cohortfile,False);absent(out);receipt['refusals'].append(tag)
            l=lock.read_text().splitlines(); c=cohort.read_text().splitlines()
            f=base/'bad-lock';f.write_text('\n'.join(l[:-1])+'\n');bad('missing-last-use',f)
            l[-1],l[-2]=l[-2],l[-1];f.write_text('\n'.join(l)+'\n');bad('reordered-last-use',f)
            f=base/'bad-cohort';c[-1]='0'*64;f.write_text('\n'.join(c)+'\n');bad('late-cohort-digest',cohortfile=f)
            last=reg/(groups[-1][0]+'-1.0.0')/'fragments'/f'obj-{n-1:05d}.cao'
            src=last.read_bytes();last.write_bytes(src+b' ');bad('last-source-changed');last.write_bytes(src)
            before=tree(first);author(G2,first,False);assert tree(first)==before and not list(base.glob('first.cao-replay.*'));receipt['refusals'].append('no-overwrite')
            if n>8:
                # A plain object emitter is not an archive. DSO-mixed discovery
                # still has its independent eight-object bound.
                for kind,group in [('arc',groups[0][0]),('dso',groups[-1][0])]:
                    pkg=reg/(group+'-1.0.0');m=pkg/'cao.package';prior=m.read_text()
                    extra=pkg/'fragments'/f'{kind}-capacity.cao';extra.write_bytes(src)
                    m.write_text(prior+f'file\tfragment\t{kind}-capacity\t{h(src)}\n')
                    out=base/f'bad-mixed-{kind}';author(G2,out,False);absent(out)
                    m.write_text(prior);extra.unlink();receipt['refusals'].append('invalid-archive-emitter' if kind=='arc' else 'bounded-mixed-dso')
        return record
    for n in counts: fixture(n)
    print(json.dumps(receipt,indent=2),flush=True)
