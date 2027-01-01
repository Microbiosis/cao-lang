#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare independently locked live object chains on old and new SDKs."""
from pathlib import Path
from hashlib import sha256
import json, os, resource, statistics, subprocess, tempfile, time, sys
R=Path(__file__).resolve().parents[2]
old,new=map(lambda p:Path(p).resolve(),sys.argv[1:3])
def run(args,input=None,ok=True,env=None,limit=None):
    def bounded():
        resource.setrlimit(resource.RLIMIT_AS,(limit,limit))
    p=subprocess.run(list(map(str,args)),input=input,preexec_fn=bounded if limit else None,env=env or {'PATH':'/nonexistent'},capture_output=True,timeout=300)
    assert (p.returncode==0)==ok,(args[0],p.returncode,p.stderr[-400:])
    return p.stdout
def tool(root,name):
    return root/'native-toolchain/experimental/linux-x64'/name
def digest(p):
    return sha256(p.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(prefix='cao-live-many-') as td:
    w=Path(td)
    s=R/'examples/native/static-provider.cao'
    bind=R/'examples/native/static-provider.caobind'
    abi=R/'examples/native/provider/spark.tsv'
    t=new/'native-toolchain/linux-x64'
    aid=w/'id'; d=w/'digest'; a=w/'abi.lock'
    d.write_bytes(run([tool(new,'cao-sha256'),t,abi]))
    run([tool(new,'cao-abi-envelope'),t,abi,aid])
    a.write_bytes(run([tool(new,'cao-sha256'),t,abi,'--emit-lock',aid]))
    def obj(name,code):
        p=w/(name+'.o'); l=w/(name+'.lock')
        subprocess.run(['as','--64','-o',str(p)],input=code.encode(),check=True)
        l.write_bytes(run([tool(new,'cao-sha256'),t,p,'--emit-object-lock',aid,d]))
        return [p,l]
    def direct(root,out,pairs,ok=True,suffix=(),limit=None):
        return run([tool(root,'cao-bound-schedule'),'--native-bound-many',root,out,s,bind,abi,a,*pairs,'cao_spark_provider',*suffix],ok=ok,limit=limit)
    def raw(root,mode,pairs,ok=True):
        return run([tool(root,'cao-two-object'),mode,root,s,bind,abi,a,*pairs,'cao_spark_provider'],ok=ok)
    receipt={'counts':[], 'refusals':[]}
    workspace_enabled=len(sys.argv)>=6
    manager_enabled=len(sys.argv)==7
    if manager_enabled: oldmanager=Path(sys.argv[6]).resolve()
    if workspace_enabled:
        oldw,g1,g2=map(lambda p:Path(p).resolve(),sys.argv[3:6])
        pkg=w/'pkg';(pkg/'fragments').mkdir(parents=True)
        (pkg/'LICENSE').write_bytes((R/'LICENSE').read_bytes())
        (pkg/'fragments/app.cao').write_bytes(s.read_bytes())
        (pkg/'cao.index').write_text('CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n')
        run([g1/'cao-workspace-build','--sdk-pack',g1,pkg,pkg/'cao.index',pkg/'cao.package'])
        pin=run([g1/'cao-integrity','sha256',pkg/'cao.package']).decode().strip()
        reg=w/'registry';run([g1/'cao-workspace-build','--sdk-registry',g1,reg,pkg,pin,'-'])
        ws=w/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n')
        locked=w/'locked';run([g1/'cao-workspace-range',g1/'cao-workspace-replay',g1/'cao-integrity',reg,ws,locked])
        dep=locked/'cao.resolved'
        def workbuild(sdk,link,verb,out,pairs,tail=(),ok=True):
            return run([sdk/'cao-workspace-build',verb,sdk,link,reg,ws,dep,out,bind,abi,a,*pairs,'cao_spark_provider',*tail],ok=ok)
        receipt['workspace']=[]

    # Preserve the real Cao provider ABI and execute every distinct object's
    # cross-object relocation. Compare an independent folded fixture oracle.
    prefix=[]
    for name in ['spark','helper','constants']:
        prefix+=obj(name,(R/f'verification/four-object/{name}.S').read_text())
    for n in [4,8,9,17,65,129,257]:
        oracle=(R/'verification/four-object/return.S').read_text().replace('jmp cao_bias_core','jmp chain_1') if n>4 else (R/'verification/four-object/return.S').read_text()
        pairs=prefix+obj(f'return{n}',oracle)
        for i in range(1,n-3):
            target=f'chain_{i+1}' if i<n-4 else 'cao_bias_core'
            code=f'.intel_syntax noprefix\n.text\n.globl chain_{i}\nchain_{i}: add eax,1\n jmp {target}\n'
            pairs+=obj(f'ch{n}-{i}',code)
            oracle+=code
        first=w/f'app{n}'; replay=w/f'replay{n}'
        direct(new,first,pairs); direct(new,replay,pairs)
        folded=w/f'folded{n}'; direct(old,folded,prefix+obj(f'oracle{n}',oracle))
        expected=run([folded],b'\x01')
        assert run([first],b'\x01')==expected
        assert run([replay],b'\x01')==expected and first.read_bytes()==replay.read_bytes()
        rawbytes=raw(new,'--locked-rel-many',pairs)
        assert rawbytes==raw(new,'--locked-rel-many',pairs)
        legacy=w/f'old{n}'
        if n<=8:
            direct(old,legacy,pairs)
            assert first.read_bytes()==legacy.read_bytes()
            assert rawbytes==raw(old,'--locked-rel-many',pairs)
        elif n==9:
            direct(old,legacy,pairs,ok=False); assert not legacy.exists()
        if workspace_enabled and n in (4,8,9,17,65,257):
            managed=w/f'workspace{n}'; reviewed=w/f'review{n}'; locked_only=w/f'locked{n}'; old_out=w/f'oldwork{n}'
            workbuild(g1,new,'--sdk-cohort-author-many',managed,pairs)
            approved=managed/'cao.cohort'
            workbuild(g2,new,'--sdk-cohort-replay-many',reviewed,pairs,[approved])
            workbuild(g2,new,'--sdk-locked-bound-many',locked_only,pairs)
            assert first.read_bytes()==(managed/'app').read_bytes()==(reviewed/'app').read_bytes()==(locked_only/'app').read_bytes()
            assert run([reviewed/'app'],b'\x01')==expected
            assert approved.read_bytes()==(reviewed/'cao.cohort').read_bytes()
            lines=approved.read_text().splitlines()
            assert lines[0]==f'CAO-COHORT\t1\tx86-64\t{n}' and len(lines)==7+2*n
            if n==8:
                workbuild(oldw,old,'--sdk-cohort-author-many',old_out,pairs)
                assert approved.read_bytes()==(old_out/'cao.cohort').read_bytes()
                assert first.read_bytes()==(old_out/'app').read_bytes()
            elif n==9:
                workbuild(oldw,old,'--sdk-cohort-author-many',old_out,pairs,ok=False)
                assert not old_out.exists()
            if manager_enabled:
                def manager(tool,link,out,pairs,tail=(),ok=True):
                    return run([tool,'deps-exe',reg,ws,dep,link,out,bind,'--provider-objects',abi,a,*pairs,'cao_spark_provider',*tail],ok=ok)
                result=w/f'manager{n}'
                manager(R/'linux-x64/caolib',new,result,pairs)
                assert first.read_bytes()==result.read_bytes()
                assert run([result],b'\x01')==expected
                prior=w/f'oldmanager{n}'
                if n==4:
                    manager(oldmanager,old,prior,pairs)
                    assert prior.read_bytes()==result.read_bytes()
                if n==8:
                    manager(oldmanager,old,prior,pairs,ok=False);assert not prior.exists()
                if n==17:
                    selected=list(pairs)
                    for j in range(9):
                        archive=w/f'select{j}.a';objpath=Path(pairs[2*j])
                        subprocess.run(['ar','rcs',str(archive),str(objpath)],check=True)
                        selected[2*j]=f'ar:{archive}:{objpath.name}'
                    arout=w/'manager17-archive'
                    manager(R/'linux-x64/caolib',new,arout,selected)
                    assert arout.read_bytes()==result.read_bytes()
                    receipt['archive_manager']={'separate_archives':9,'objects':17,'app_sha256':digest(arout)}
                receipt.setdefault('manager',[]).append({'objects':n,'app_sha256':digest(result),'matches_native':True})
            receipt['workspace'].append({'objects':n,'lock_bytes':approved.stat().st_size,'lock_sha256':digest(approved),'replay_exact':True,'app_sha256':digest(managed/'app')})
        if n==8:
            samples={}
            for tag,root in [('old',old),('new',new)]:
                elapsed=[];rss=[]
                for j in range(5):
                    result=w/f'bench-{tag}-{j}'
                    argv=list(map(str,[tool(root,'cao-two-object'),'--locked-rel-many',root,s,bind,abi,a,*pairs,'cao_spark_provider']))
                    start=time.perf_counter_ns()
                    pid=os.posix_spawn(argv[0],argv,{'PATH':'/nonexistent'},file_actions=[(os.POSIX_SPAWN_OPEN,1,str(result),os.O_CREAT|os.O_WRONLY|os.O_EXCL,0o600)])
                    _,status,usage=os.wait4(pid,0)
                    elapsed.append((time.perf_counter_ns()-start)/1e6)
                    rss.append(usage.ru_maxrss)
                    assert status==0 and result.read_bytes()==rawbytes
                samples[tag]={'median_ms':round(statistics.median(elapsed),3),'max_rss_kib':max(rss)}
            receipt['same_8_object_benchmark']=samples
        print(n,expected.hex(),digest(first),flush=True)
        receipt['counts'].append({'objects':n,'result_hex':expected.hex(),'app_sha256':digest(first),'rel_sha256':sha256(rawbytes).hexdigest(),'legacy_exact':n<=8})
    # Same last 257-object graph exercises late mismatched locks, unresolved
    # symbols, duplicate strong symbols, malformed pairs and output collision.
    for name,bad in [('late_lock',pairs[:-1]+[pairs[1]]),('missing',pairs[:-2]),('duplicate',pairs+pairs[:2]),('odd_pair',pairs[:-1])]:
        out=w/f'bad-{name}'; direct(new,out,bad,ok=False); assert not out.exists(); receipt['refusals'].append(name)
    before=first.read_bytes(); direct(new,first,pairs,ok=False); assert first.read_bytes()==before; receipt['refusals'].append('no_overwrite')
    out=w/'allocation-refused';direct(new,out,pairs,ok=False,limit=4*1024*1024)
    assert not out.exists()
    receipt['refusals'].append('allocation_limit')
    # Independent caps remain visible rather than indexing past the old storage.
    for name,tail in [('shared_discovery',['--shared',w/'missing.so']),('archive_closure',())]:
        out=w/f'bad-{name}'
        args=pairs
        if name=='archive_closure': args=['ar-closure:/missing.a:entry',pairs[1],*pairs[2:]]
        direct(new,out,args,ok=False,suffix=tail); assert not out.exists(); receipt['refusals'].append(name)
    if workspace_enabled:
        for tag,wrong in [('late_digest',approved.read_bytes()[:-2]+b'a\n'),('truncated',approved.read_bytes()[:-1]),('appended',approved.read_bytes()+b'\n'),('wrong_count',approved.read_bytes().replace(b'\t257\n',b'\t256\n',1))]:
            if wrong==approved.read_bytes():
                wrong=wrong[:-2]+b'b\n'
            bad=w/f'bad-cohort-{tag}';bad.write_bytes(wrong)
            dest=w/f'bad-review-{tag}';workbuild(g2,new,'--sdk-cohort-replay-many',dest,pairs,[bad],ok=False);assert not dest.exists()
            assert not list(w.glob(dest.name+'.cao-replay.*'))
            receipt['refusals'].append('cohort_'+tag)
        before=reviewed/'app'; prev=before.read_bytes()
        workbuild(g2,new,'--sdk-cohort-replay-many',reviewed,pairs,[approved],ok=False);assert before.read_bytes()==prev
        receipt['refusals'].append('cohort_no_overwrite')
    # Explicit imports have a separate count bound, not an object-count bound.
    spark=(R/'verification/two-object-ro/spark.S').read_text().replace('call cao_test_bias','call dyn_chain_1')
    thunk=(R/'verification/dynamic-bound/thunk.S').read_text()
    dynpairs=obj('dynspark',spark)+obj('thunk',thunk)
    folded=thunk
    for i in range(1,16):
        target=f'dyn_chain_{i+1}' if i<15 else 'cao_test_bias'
        code=f'.intel_syntax noprefix\n.text\n.globl dyn_chain_{i}\ndyn_chain_{i}: add eax,1\n jmp {target}\n'
        dynpairs+=obj(f'dynchain{i}',code)
        folded+=code
    suffix=['--dynamic','libcao_capacity.so','candidate_bias']
    dyn=w/'dynamic17'; oracle=w/'dynamic2'
    direct(new,dyn,dynpairs,suffix=suffix)
    folded_pairs=dynpairs[:2]+obj('dynfolded',folded)
    direct(old,oracle,folded_pairs,suffix=suffix)
    parity=w/'dynamic2-new'
    direct(new,parity,folded_pairs,suffix=suffix)
    assert parity.read_bytes()==oracle.read_bytes()
    so=w/'libcao_capacity.so'
    env={'PATH':'/nonexistent','LD_LIBRARY_PATH':str(w)}
    results=[]
    for bias in (11,12):
        asm=f'.text\n.globl candidate_bias\n.type candidate_bias,@function\ncandidate_bias:\n lea {bias}(%rax,%rax,2),%eax\n ret\n'
        libsrc=w/'lib.S';libsrc.write_text(asm)
        subprocess.run(['cc','-nostdlib','-shared','-fPIC','-Wl,-soname,libcao_capacity.so',str(libsrc),'-o',str(so)],check=True)
        out=run([dyn],b'\x01',env=env)
        assert out==run([oracle],b'\x01',env=env)
        results.append(out.hex())
    assert results[0]!=results[1]
    if workspace_enabled:
        dynws=w/'dyn-workspace17'
        workbuild(g2,new,'--sdk-locked-bound-many',dynws,dynpairs,suffix)
        assert (dynws/'app').read_bytes()==dyn.read_bytes()
        assert run([dynws/'app'],b'\x01',env=env).hex()==results[-1]
        if manager_enabled:
            dynmanager=w/'dyn-manager17'
            manager(R/'linux-x64/caolib',new,dynmanager,dynpairs,suffix)
            assert dynmanager.read_bytes()==dyn.read_bytes()
    receipt['explicit_imports']={'objects':17,'outputs':results}
    # A real independently locked writable/BSS ET_EXEC chain, not merely
    # comparing serialized bytes.
    fixed=obj('entry','.text\n.globl cao_spark_provider\ncao_spark_provider: xor %eax,%eax\n call fixed_1\n mov %eax,%edi\n mov $60,%eax\n syscall\n')
    for i in range(1,64):
        nextcode=f'add $1,%eax\n jmp fixed_{i+1}' if i<63 else 'add value(%rip),%eax\n incl counter(%rip)\n add counter(%rip),%eax\n ret\n.data\nvalue: .long 2\n.bss\n.p2align 3\ncounter: .zero 8'
        fixed+=obj(f'fx{i}',f'.text\n.globl fixed_{i}\nfixed_{i}: {nextcode}\n')
    # 62 increments + initialized 2 + first BSS increment.
    exe=w/'fixed64'; exe.write_bytes(raw(new,'--locked-exec-many',fixed));exe.chmod(0o755)
    for _ in range(2):
        p=subprocess.run([exe],env={'PATH':'/nonexistent'},capture_output=True)
        assert p.returncode==65
    assert not raw(new,'--locked-rel-many',fixed,ok=False)
    receipt['fixed_exec']={'objects':64,'exit':65,'writable_rel_refused':True}
    print(json.dumps(receipt,indent=2))
