#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Real pinned package discovery, source emission, reviewed linking, and failures."""
import hashlib,json,os,pathlib,statistics,subprocess,sys,tempfile,time
P=pathlib.Path
R=P(__file__).resolve().parents[2]
OLD,G1,G2,L=map(lambda p:P(p).resolve(),sys.argv[1:5])
counts=list(map(int,sys.argv[5:])) or [4,8,9,17,65,129,257]
wide=os.getenv("CAO_TEST_OBJECT_BYTES")=="1"
loaded=os.getenv("CAO_TEST_LOADED_PAYLOAD")=="1"
if wide or loaded:assert counts==[4]
assert not(wide and loaded)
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
        small=objs[1]
        if loaded:
            # Real loaded text and read-only data, rather than inert debug bytes.
            objs[0]=assemble('spark-loaded',(fix/'spark.S').read_text().replace('cao_spark_provider:', '    .space 65536,0\ncao_spark_provider:'))
            objs[2]=assemble('constants-loaded',(fix/'constants.S').read_text().replace('cao_ro_bias:', '    .zero 2097152\ncao_ro_bias:'))
        if wide:
            # Ordinary nonallocated debug bytes are not the provider payload,
            # but the actual symtab/relocation table must still be read and pinned.
            payload=int(os.getenv('CAO_TEST_OBJECT_PAYLOAD','1048576'));assert payload>=1048576
            objs[1]=assemble('helper-wide',(fix/'helper.S').read_text()+f'\n.section .debug_cao,"",@progbits\n.zero {payload}\n.byte 0x5a\n')
            import struct
            b=objs[1].read_bytes();sh=struct.unpack_from('<Q',b,40)[0];num=struct.unpack_from('<H',b,60)[0]
            tables=[struct.unpack_from('<IIQQQQIIQQ',b,sh+64*i) for i in range(num)]
            sym=[x[4] for x in tables if x[1]==2];rela=[x[4] for x in tables if x[1]==4]
            assert sh>32768 and len(sym)==1 and sym[0]>32768 and max(rela)>32768
            print(f'Actual ET_REL {len(b)} bytes; symtab {sym[0]}, rela {max(rela)}, section headers {sh}',flush=True)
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
        oracle=[objs[0],small,objs[2],assemble('folded',folded)]
        rows=[]
        def pack(name,items,deps=()):
            root=reg/(name+'-1.0.0');(root/'fragments').mkdir(parents=True)
            (root/'LICENSE').write_bytes(lic)
            m=f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\n'
            for entry,raw,isobj in items:
                dst=root/'fragments'/(entry+'.cao')
                if isobj:
                    encoder=R/('verification/workspace-replay/emit-zero-runs.py' if raw.stat().st_size>=65536 else 'verification/armrv-pair/emit.py')
                    subprocess.run([sys.executable,encoder,raw,dst],check=True)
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
        def direct(providers,out,linkroot=L,ok=True):
            pairs=[]
            for raw in providers:
                lock=raw.with_suffix('.lock')
                if not lock.exists():lock.write_bytes(run(native/'cao-sha256',target,raw,'--emit-object-lock',aid,d))
                pairs.extend((raw,lock))
            run(linkroot/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound-many',linkroot,out,app,bind,abi,al,*pairs,'cao_spark_provider',ok=ok)
            if not ok:absent(out);return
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
        if wide:
            if OLD!=G1:
                author(OLD,legacy,False);absent(legacy)
                old_link=os.getenv('CAO_TEST_OLD_LINK')
                if old_link:direct(objs,base/'large-old',P(old_link).resolve(),False)
            else:old_link=None
            for size in (32767,32768):
                padded=base/f'helper-{size}.o';padded.write_bytes(small.read_bytes()+bytes(size-small.stat().st_size))
                providers=[objs[0],padded,*objs[2:]]
                out=base/f'boundary-{size}';assert direct(providers,out)==expected and out.read_bytes()==raw.read_bytes()
                if old_link:
                    prior=base/f'boundary-old-{size}'
                    result=direct(providers,prior,P(old_link).resolve(),size==32767)
                    if size==32767:assert result==expected and prior.read_bytes()==raw.read_bytes()
            # A fresh lock for a malformed section table still must fail.
            bad=base/'bad-object.o';bad.write_bytes(objs[1].read_bytes()[:-16])
            direct([objs[0],bad,*objs[2:]],base/'truncated',ok=False)
            # Late nonalloc payload is inert to runtime, but covered by the exact lock.
            original=objs[1].read_bytes();mut=bytearray(original);mut[32768]^=1;objs[1].write_bytes(mut)
            direct(objs,base/'late-mutation',ok=False);objs[1].write_bytes(original)
            fifo=base/'nonregular.o';os.mkfifo(fifo);fifo.with_suffix('.lock').write_bytes(objs[1].with_suffix('.lock').read_bytes())
            direct([objs[0],fifo,*objs[2:]],base/'fifo',ok=False)
            # The archive candidate ceiling was 64 KiB, independent of the
            # selected-object snapshot. Validate standalone selection on both
            # sides of its old boundary, then link a genuine larger member.
            for size in (65536,65537):
                member=base/f'archive-helper-{size}.o'
                member.write_bytes(small.read_bytes()+bytes(size-small.stat().st_size))
                arcpath=base/f'boundary-archive-{size}.a'
                subprocess.run(['ar','rcs',arcpath,member],check=True)
                selector=f'ar:{arcpath}:{member.name}'
                extract=base/f'extract-{size}.o'
                run(native/'cao-archive',selector,extract)
                assert extract.read_bytes()==member.read_bytes()
                if old_link:
                    prior=base/f'extract-old-{size}.o'
                    run(P(old_link).resolve()/'native-toolchain/experimental/linux-x64/cao-archive',selector,prior,ok=size==65536)
                    if size==65536:assert prior.read_bytes()==member.read_bytes()
                    else:absent(prior)
            arcpath=base/'wide-member.a';subprocess.run(['ar','rcs',arcpath,objs[1]],check=True)
            extracted=base/'real-extracted.o';selector=f'ar:{arcpath}:{objs[1].name}'
            run(native/'cao-archive',selector,extracted);assert extracted.read_bytes()==original
            pairs=[]
            for j,x in enumerate(objs):pairs.extend((selector if j==1 else x,x.with_suffix('.lock')))
            out=base/'archive-app'
            run(native/'cao-bound-schedule','--native-bound-many',L,out,app,bind,abi,al,*pairs,'cao_spark_provider')
            assert out.read_bytes()==raw.read_bytes() and run(out,inp=b'\x01')==expected
            if old_link:
                # Same small four-object profile and identical output, alternating old/new.
                profile={'old':[],'new':[]}
                for i in range(3):
                    for tag,root in [('old',P(old_link).resolve()),('new',L)]:
                        out=base/f'profile-{tag}-{i}'
                        args=list(map(str,[root/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound-many',root,out,app,bind,abi,al,*[v for x in oracle for v in (x,x.with_suffix('.lock'))],'cao_spark_provider']))
                        start=time.monotonic();pid=os.posix_spawn(args[0],args,{'PATH':'/nonexistent'})
                        _,status,usage=os.wait4(pid,0);assert status==0 and out.read_bytes()==raw.read_bytes()
                        profile[tag].append({'seconds':round(time.monotonic()-start,3),'max_rss_kib':usage.ru_maxrss})
                receipt['small_fixed_input_profile']={tag:{'samples':samples,'median_seconds':statistics.median([v['seconds'] for v in samples]),'max_rss_kib':max(v['max_rss_kib'] for v in samples)} for tag,samples in profile.items()}
            receipt['archive_boundary_checked']=bool(old_link);receipt['archive_member_matches']=True
            receipt['object_file_bytes']=len(original);receipt['old_snapshot_boundary']=32767
            receipt['object_source_bytes']=(reg/(groups[0][0]+'-1.0.0')/'fragments/obj-00001.cao').stat().st_size
            receipt['refusals']+=['truncated_object','late_object_mutation','nonregular_object']
            receipt['old_boundary_checked']=bool(old_link)
        elif loaded:
            import struct
            srcs=[reg/(groups[0][0]+'-1.0.0')/'fragments'/f'obj-{i:05d}.cao' for i in range(n)]
            # Validate the loaded section in the locked raw prelink product.
            pairs=[v for x in objs for v in (x,x.with_suffix('.lock'))]
            merged=run(native/'cao-two-object','--locked-rel-many',L,app,bind,abi,al,*pairs,'cao_spark_provider')
            size=struct.unpack_from('<Q',merged,64+64+32)[0]
            assert size>2162688 and len(merged)==544+size
            old_link=os.getenv('CAO_TEST_OLD_LINK')
            if old_link:direct(objs,base/'large-old',P(old_link).resolve(),False)
            # One ordinary archive selector still resolves the exact wide live member.
            arcpath=base/'live.a'
            subprocess.run(['ar','rcs',arcpath,objs[2]],check=True)
            pairs=[]
            for i,x in enumerate(objs):pairs.extend((f'ar:{arcpath}:{x.name}' if i==2 else x,x.with_suffix('.lock')))
            out=base/'archive-app'
            run(native/'cao-bound-schedule','--native-bound-many',L,out,app,bind,abi,al,*pairs,'cao_spark_provider')
            assert out.read_bytes()==raw.read_bytes() and run(out,inp=b'\x01')==expected
            # Stale late byte of a loaded constant must refuse without output.
            data=bytearray(objs[2].read_bytes())
            hdr=struct.unpack_from('<Q',data,40)[0]
            sections=[struct.unpack_from('<IIQQQQIIQQ',data,hdr+64*i) for i in range(struct.unpack_from('<H',data,60)[0])]
            ro=[x for x in sections if x[1]==1 and x[2]==2 and x[5]>2097152]
            assert len(ro)==1
            data[ro[0][4]+2097152]^=1
            original=objs[2].read_bytes();objs[2].write_bytes(data)
            direct(objs,base/'late-loaded-mutation',ok=False)
            objs[2].write_bytes(original)
            receipt['loaded_payload_bytes']=size;receipt['merged_object_bytes']=len(merged)
            receipt['loaded_fixture_source_bytes']=[x.stat().st_size for x in srcs]
            receipt['archive_exact']=True;receipt['old_bound_refused']=bool(old_link)
            receipt['refusals'].append('late-loaded-mutation')
            print(f'Actual loaded payload {size}, merged ET_REL {len(merged)}; raw/managed/archive exact',flush=True)
        elif n<=8:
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
        record={'objects':n,'packages':len(groups)+1,'result_hex':expected.hex(),'app_sha256':h(raw.read_bytes()),'plan_bytes':plan.stat().st_size,'cohort_bytes':cohort.stat().st_size,'dependency_lock_bytes':lock.stat().st_size,'legacy_exact':n<=8 and not wide and not loaded,'author_seconds':elapsed,'replay_exact':True}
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
                # A plain ET_REL emitter is neither an archive nor an ELF DSO.
                for kind,group in [('arc',groups[0][0]),('dso',groups[-1][0])]:
                    pkg=reg/(group+'-1.0.0');m=pkg/'cao.package';prior=m.read_text()
                    extra=pkg/'fragments'/f'{kind}-capacity.cao';extra.write_bytes(src)
                    m.write_text(prior+f'file\tfragment\t{kind}-capacity\t{h(src)}\n')
                    out=base/f'bad-mixed-{kind}';author(G2,out,False);absent(out)
                    m.write_text(prior);extra.unlink();receipt['refusals'].append('invalid-archive-emitter' if kind=='arc' else 'invalid-dso-emitter')
        return record
    for n in counts: fixture(n)
    print(json.dumps(receipt,indent=2),flush=True)
