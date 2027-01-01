#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Real static archive capacity and reviewed native build; host tools only make fixtures."""
from pathlib import Path
from hashlib import sha256
import json, os, resource, statistics, subprocess, tempfile, sys, time
R=Path(__file__).resolve().parents[2]
OLD,NEW=map(lambda x:Path(x).resolve(),sys.argv[1:3])
WS=tuple(Path(x).resolve() for x in sys.argv[3:6])
def run(args,inp=None,ok=True,limit=None):
    def bound():resource.setrlimit(resource.RLIMIT_AS,(limit,limit))
    p=subprocess.run(list(map(str,args)),input=inp,env={'PATH':'/nonexistent'},
        capture_output=True,preexec_fn=bound if limit else None,timeout=1200)
    assert (p.returncode==0)==ok,(args[0],args[1],p.returncode,p.stderr[-400:])
    return p.stdout
def sha(path):return sha256(path.read_bytes()).hexdigest()
def tool(root,name):return root/'native-toolchain/experimental/linux-x64'/name
def member(name,b):
    h=name.encode().ljust(16)+b'0'.ljust(12)+b'0'.ljust(6)+b'0'.ljust(6)+b'644'.ljust(8)+str(len(b)).encode().ljust(10)+b'`\n'
    assert len(h)==60
    return h+b+(b'\n' if len(b)&1 else b'')
def archive(path,items):
    with path.open('wb') as out:
        out.write(b'!<arch>\n')
        for name,b in items:out.write(member(name,b))
    return path
def spec(paths):return ':'.join(['ar-closure','|'.join(map(str,paths)),'cao_spark_provider'])
def helper_spec(paths):return 'ar-symbol:'+spec(paths)[11:]
with tempfile.TemporaryDirectory(prefix='cao-ac-') as temp:
    w=Path(temp); t=NEW/'native-toolchain/linux-x64'
    s=R/'examples/native/static-provider.cao';bind=R/'examples/native/static-provider.caobind';abi=R/'examples/native/provider/spark.tsv'
    aid=w/'id';d=w/'digest';al=w/'abi.lock'
    d.write_bytes(run([tool(NEW,'cao-sha256'),t,abi]))
    run([tool(NEW,'cao-abi-envelope'),t,abi,aid]);al.write_bytes(run([tool(NEW,'cao-sha256'),t,abi,'--emit-lock',aid]))
    def assemble(path,code):
        subprocess.run(['as','--64','-o',path],input=code.encode(),check=True);return path
    def lock(raw):
        lk=raw.with_suffix('.lock')
        lk.write_bytes(run([tool(NEW,'cao-sha256'),t,raw,'--emit-object-lock',aid,d]))
        return lk
    def direct(root,out,pairs,ok=True):
        return run([tool(root,'cao-bound-schedule'),'--native-bound-many',root,out,s,bind,abi,al,*pairs,'cao_spark_provider'],ok=ok)
    def pairs_for(paths,locks):
        result=[]
        for j,lk in enumerate(locks):result.extend([spec(paths) if j==0 else 'ar-next',lk])
        return result
    def closure(root,paths,count,out,ok=True,limit=None,arity=None):
        return run([tool(root,'cao-archive'),'--closure',helper_spec(paths),str(count) if arity is None else arity,out],ok=ok,limit=limit)
    receipt={'counts':[],'refusals':[]}
    if WS:
        oldw,g1,g2=WS
        pkg=w/'pkg';(pkg/'fragments').mkdir(parents=True);(pkg/'LICENSE').write_bytes((R/'LICENSE').read_bytes())
        (pkg/'fragments/app.cao').write_bytes(s.read_bytes())
        (pkg/'cao.index').write_text('CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n')
        run([g1/'cao-workspace-build','--sdk-pack',g1,pkg,pkg/'cao.index',pkg/'cao.package'])
        pin=run([g1/'cao-integrity','sha256',pkg/'cao.package']).decode().strip()
        reg=w/'registry';run([g1/'cao-workspace-build','--sdk-registry',g1,reg,pkg,pin,'-'])
        ws=w/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n')
        locked=w/'locked';run([g1/'cao-workspace-range',g1/'cao-workspace-replay',g1/'cao-integrity',reg,ws,locked]);dep=locked/'cao.resolved'
        def workbuild(sdk,root,verb,out,pairs,tail=(),ok=True):
            return run([sdk/'cao-workspace-build',verb,sdk,root,reg,ws,dep,out,bind,abi,al,*pairs,'cao_spark_provider',*tail],ok=ok)
        def tree(p):return {str(x.relative_to(p)):sha(x) for x in p.rglob('*') if x.is_file()}
    counts=[4,8,9,17,65,129,257] if not os.getenv('CAO_ARCHIVE_SMOKE') else [4,9,17]
    if os.getenv('CAO_ARCHIVE_LARGE'):counts=[1001]
    gate=bool(os.getenv('CAO_ARCHIVE_GATE'))
    if gate:counts=[17]
    for n in counts:
        folder=w/f'chain-{n}';folder.mkdir()
        fix=R/'verification/four-object'
        objs=[assemble(folder/(x+'.o'),(fix/(x+'.S')).read_text()) for x in ['spark','helper','constants']]
        end=(fix/'return.S').read_text()
        if n>4:end=end.replace('jmp cao_bias_core','jmp chain_1')
        objs.append(assemble(folder/'return.o',end))
        for i in range(1,n-3):
            nxt=f'chain_{i+1}' if i<n-4 else 'cao_bias_core'
            objs.append(assemble(folder/f'chain{i}.o',f'.intel_syntax noprefix\n.text\n.globl chain_{i}\nchain_{i}: add eax,1\n jmp {nxt}\n'))
        locks=[lock(x) for x in objs]; raw_pairs=[v for p in zip(objs,locks) for v in p]
        # Every distinct archive contains a demanded member (and no other one).
        paths=[archive(folder/f'ar-{j:04d}.a',[(f'a{j:04d}.o/',o.read_bytes())]) for j,o in enumerate(objs)]
        sel=folder/'selected';sel.mkdir()
        closure(NEW,paths,n,sel)
        for j,o in enumerate(objs):assert (sel/f'archive-{j}.o').read_bytes()==o.read_bytes()
        raw=folder/'raw';a=folder/'closure';b=folder/'reordered'
        direct(NEW,raw,raw_pairs);direct(NEW,a,pairs_for(paths,locks));direct(NEW,b,pairs_for(paths[::-1],locks))
        out=run([raw],b'\x01');assert a.read_bytes()==b.read_bytes()==raw.read_bytes()
        assert run([a],b'\x01')==run([b],b'\x01')==out
        if n<=8:
            old=folder/'old';direct(OLD,old,pairs_for(paths,locks));assert old.read_bytes()==raw.read_bytes()
        elif n==9:
            old=folder/'old';direct(OLD,old,pairs_for(paths,locks),False);assert not old.exists()
        if n==17:
            individual=[v for j in range(n) for v in [f'ar:{paths[j]}:a{j:04d}.o',locks[j]]]
            chosen=folder/'individual';direct(NEW,chosen,individual);assert chosen.read_bytes()==raw.read_bytes()
        row={'selected_objects':n,'distinct_archive_files':n,'selector_bytes':len(spec(paths).encode()),'app_sha256':sha(raw),'output_hex':out.hex(),'old_exact':n<=8}
        if WS:
            wa=folder/'ws-author';wb=folder/'ws-replay';direct_ws=folder/'ws-locked';p=pairs_for(paths,locks)
            workbuild(g1,NEW,'--sdk-cohort-author-many',wa,p)
            workbuild(g2,NEW,'--sdk-cohort-replay-many',wb,pairs_for(paths[::-1],locks),[wa/'cao.cohort'])
            workbuild(g2,NEW,'--sdk-locked-bound-many',direct_ws,p)
            assert tree(wa)==tree(wb);assert (direct_ws/'app').read_bytes()==raw.read_bytes()==(wa/'app').read_bytes()
            if n==8:
                prev=folder/'ws-old';workbuild(oldw,OLD,'--sdk-cohort-author-many',prev,p);assert tree(wa)==tree(prev)
            row['cohort_bytes']=(wa/'cao.cohort').stat().st_size;row['reviewed_exact']=True
        receipt['counts'].append(row);print(json.dumps(row),flush=True)
        if n==counts[-1] and not os.getenv('CAO_ARCHIVE_LARGE'):
            # Late malformed/missing/duplicate identity, wrong lock, count and
            # collision must not leave private output or change existing bytes.
            late=folder/'bad.a';late.write_bytes(b'!<arch>\n' + b'bad')
            duplicate=folder/'alias.a';os.link(paths[-1],duplicate)
            ambiguity=archive(folder/'ambiguous.a',[('duplicate.o/',objs[-1].read_bytes())])
            for tag,bad in [('late_malformed',paths+[late]),('late_duplicate_inode',paths+[duplicate]),
                            ('late_ambiguous',paths+[ambiguity]),('missing_dependency',paths[:-1])]:
                dest=folder/('rejected-'+tag);direct(NEW,dest,pairs_for(bad,locks),False);assert not dest.exists()
                receipt['refusals'].append(tag)
            wrong=list(locks);wrong[-1]=locks[0];dest=folder/'wrong-lock'
            direct(NEW,dest,pairs_for(paths,wrong),False);assert not dest.exists();receipt['refusals'].append('late_wrong_lock')
            for arity in [str(n-1),str(n+1),'0'+str(n),'2147483648']:
                slots=folder/('bad-arity-'+arity);slots.mkdir();closure(NEW,paths,n,slots,False,arity=arity)
                assert not list(slots.iterdir());receipt['refusals'].append('arity_'+arity)
            collision=folder/'collision';collision.mkdir();slot=collision/'archive-12.o';slot.write_bytes(b'keep')
            closure(NEW,paths,n,collision,False);assert list(collision.iterdir())==[slot] and slot.read_bytes()==b'keep';receipt['refusals'].append('late_output_collision')
            before=a.read_bytes();direct(NEW,a,pairs_for(paths,locks),False);assert a.read_bytes()==before;receipt['refusals'].append('no_app_overwrite')
            if WS:
                wrong_c=folder/'wrong-cohort';wrong_c.write_bytes((wa/'cao.cohort').read_bytes()[:-2]+b'0\n')
                if wrong_c.read_bytes()==(wa/'cao.cohort').read_bytes():wrong_c.write_bytes((wa/'cao.cohort').read_bytes()[:-2]+b'1\n')
                dest=folder/'wrong-review'
                workbuild(g2,NEW,'--sdk-cohort-replay-many',dest,p,[wrong_c],False);assert not dest.exists() and not list(folder.glob(dest.name+'.cao-replay.*'));receipt['refusals'].append('late_review_digest')
    if gate:
        print(json.dumps(receipt,indent=2),flush=True)
        sys.exit(0)
    # Use 4 known live providers with thousands of structurally valid but
    # unselected members; independently cross old record and byte limits.
    folder=w/'large';folder.mkdir()
    objs=[assemble(folder/(x+'.o'),(R/f'verification/four-object/{x}.S').read_text()) for x in ['spark','helper','constants','return']]
    locks=[lock(x) for x in objs];raw=folder/'raw';direct(NEW,raw,[v for p in zip(objs,locks) for v in p])
    live=[(f'l{j}.o/',o.read_bytes()) for j,o in enumerate(objs)]
    dummy=assemble(folder/'dummy.o','.text\n.globl unused_candidate\nunused_candidate: ret\n').read_bytes()
    pad=assemble(folder/'pad.o','.text\n.globl unused_padded\nunused_padded: ret\n.section .debug_cao,""\n.space 18000\n').read_bytes()
    records=archive(folder/'records.a',[(f'u{i:05d}.o/',dummy) for i in range(4100)]+live)
    bytes_archive=archive(folder/'bytes.a',[(f'b{i:05d}.o/',pad) for i in range(512)]+live)
    for tag,path,n in [('records',records,4104),('bytes',bytes_archive,516)]:
        out=folder/(tag+'-app');prior=folder/(tag+'-old')
        direct(NEW,out,pairs_for([path],locks));assert out.read_bytes()==raw.read_bytes()
        direct(OLD,prior,pairs_for([path],locks),False);assert not prior.exists()
        receipt[tag]={'records':n,'archive_bytes':path.stat().st_size,'app_sha256':sha(out),'output_hex':run([out],b'\x01').hex()}
    assert records.stat().st_size<8*1024*1024 and bytes_archive.stat().st_size>8*1024*1024
    slots=folder/'allocation';slots.mkdir()
    closure(NEW,[bytes_archive],4,slots,False,limit=4*1024*1024);assert not list(slots.iterdir());receipt['refusals'].append('allocation_limit')
    # Compare identical four-archive extraction, including process memory.
    paths=[archive(folder/f'small{j}.a',[live[j]]) for j in range(4)]
    samples={'old':[],'new':[]}
    for i in range(5):
      for label,root in [('old',OLD),('new',NEW)]:
        out=folder/f'bench-{label}-{i}';out.mkdir();args=list(map(str,[tool(root,'cao-archive'),'--closure',helper_spec(paths),'4',out]))
        begin=time.perf_counter_ns();pid=os.posix_spawn(args[0],args,{'PATH':'/nonexistent'})
        _,status,usage=os.wait4(pid,0);assert status==0
        assert all((out/f'archive-{j}.o').read_bytes()==o.read_bytes() for j,o in enumerate(objs))
        samples[label].append({'ms':(time.perf_counter_ns()-begin)/1e6,'max_rss_kib':usage.ru_maxrss})
    receipt['same_four_archive_benchmark']={k:{'samples':v,'median_ms':round(statistics.median(z['ms'] for z in v),3),'max_rss_kib':max(z['max_rss_kib'] for z in v)} for k,v in samples.items()}
    print(json.dumps(receipt,indent=2),flush=True)
