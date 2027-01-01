#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Real declared static archive discovery, ordinal plan and reviewed cohort."""
import hashlib,json,os,pathlib,subprocess,sys,tempfile,time
P=pathlib.Path
R=P(__file__).resolve().parents[2]
OLD,G1,G2,L,OLD_L=map(lambda p:P(p).resolve(),sys.argv[1:6])
cases=[(4,0),(8,0),(9,0),(17,0),(13,0),(65,33),(129,0)]
if os.getenv('CAO_MANAGED_ARCHIVE_LARGE'):cases=[(1001,0)]
if os.getenv('CAO_MANAGED_ARCHIVE_GATE'):cases=[(17,9)]
if os.getenv('CAO_MANAGED_ARCHIVE_SMOKE'):cases=[(4,0),(9,0),(17,9)]
def h(b):return hashlib.sha256(b).hexdigest()
def run(*args,ok=True,inp=None):
    r=subprocess.run(list(map(str,args)),input=inp,env={'PATH':'/nonexistent'},capture_output=True,timeout=3600)
    assert (r.returncode==0)==ok,(args[0],args[1],r.returncode,r.stderr[-500:])
    return r.stdout
def tree(p):return {str(x.relative_to(p)):h(x.read_bytes()) for x in p.rglob('*') if x.is_file()}
def absent(p):
    assert not p.exists(),p
    assert not list(p.parent.glob(p.name+'.cao-replay.*')),p
with tempfile.TemporaryDirectory(prefix='cao-managed-arc-') as td:
    w=P(td);native=L/'native-toolchain/experimental/linux-x64';target=L/'native-toolchain/linux-x64'
    bind=R/'examples/native/static-provider.caobind';abi=R/'examples/native/provider/spark.tsv';app=R/'examples/native/static-provider.cao'
    aid=w/'id';d=w/'digest';al=w/'abi.lock'
    d.write_bytes(run(native/'cao-sha256',target,abi));run(native/'cao-abi-envelope',target,abi,aid)
    al.write_bytes(run(native/'cao-sha256',target,abi,'--emit-lock',aid));lic=(R/'LICENSE').read_bytes()
    receipt={'cases':[],'refusals':[]}
    for n,explicit in cases:
        base=w/f'n{n}';base.mkdir();reg=base/'registry';reg.mkdir()
        def assemble(name,code):
            raw=base/(name+'.o');subprocess.run(['as','--64','-o',raw],input=code.encode(),check=True);return raw
        fix=R/'verification/four-object'
        objs=[assemble(x,(fix/(x+'.S')).read_text()) for x in ['spark','helper','constants']]
        end=(fix/'return.S').read_text()
        if n>4:end=end.replace('jmp cao_bias_core','jmp chain_1')
        objs.append(assemble('return',end))
        for i in range(1,n-3):
            nxt=f'chain_{i+1}' if i<n-4 else 'cao_bias_core'
            objs.append(assemble(f'chain{i}', f'.intel_syntax noprefix\n.text\n.globl chain_{i}\nchain_{i}: add eax,1\n jmp {nxt}\n'))
        arcs=[]
        if n==13:
            ar=base/'single.a';subprocess.run(['ar','rcsD',ar,*reversed(objs)],check=True);arcs.append(ar)
        else:
            for j in range(explicit,n):
                ar=base/f'arc-{j:05d}.a';subprocess.run(['ar','rcsD',ar,objs[j]],check=True);arcs.append(ar)
        rows=[]
        def pack(name,items,deps=()):
            root=reg/(name+'-1.0.0');(root/'fragments').mkdir(parents=True);(root/'LICENSE').write_bytes(lic)
            m=f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\n'
            for entry,raw in items:
                dst=root/'fragments'/(entry+'.cao')
                if entry.startswith('arc-'):subprocess.run([sys.executable,R/'verification/armrv-pair/emit.py','--archive',raw,dst],check=True)
                elif entry.startswith('obj-'):subprocess.run([sys.executable,R/'verification/armrv-pair/emit.py',raw,dst],check=True)
                else:dst.write_bytes(raw.read_bytes())
                m+=f'file\tfragment\t{entry}\t{h(dst.read_bytes())}\n'
            (root/'cao.package').write_text(m)
            if deps:(root/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t^1.0.0\n' for x in deps))
            rows.append(f'package\t{name}\t1.0.0\t{root.name}\n')
        inputs=[(f'obj-{j:05d}',o) for j,o in enumerate(objs[:explicit])]+[(f'arc-{j:05d}',o) for j,o in enumerate(arcs,explicit)]
        groups=[(f'p-{i//8:04d}',inputs[i:i+8]) for i in range(0,len(inputs),8)]
        pack('app',[('app',app)],[groups[0][0]])
        for j,(name,items) in enumerate(groups):pack(name,list(reversed(items)),[groups[j+1][0]] if j+1<len(groups) else [])
        pack('unused',[('arc-ignored',arcs[0])])
        (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(reversed(rows)))
        ws=base/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t^1.0.0\nuse\tapp\tfragment\tapp\n')
        def author(sdk,root,out,ok=True):
            return run(sdk/'cao-workspace-build','--sdk-managed-author',sdk,root,reg,ws,out,bind,abi,al,'cao_spark_provider',ok=ok)
        def replay(sdk,out,lock,cohort,ok=True):
            return run(sdk/'cao-workspace-build','--sdk-managed-replay',sdk,L,reg,ws,out,bind,abi,al,'cao_spark_provider',lock,cohort,ok=ok)
        first=base/'first';second=base/'second';legacy=base/'old';oracle=base/'oracle'
        begin=time.monotonic();author(G1,L,first);elapsed=round(time.monotonic()-begin,3)
        replay(G2,second,first/'cao.resolved',first/'cao.cohort');assert tree(first)==tree(second)
        pairs=[]
        for o in objs:
            lock=o.with_suffix('.lock');lock.write_bytes(run(native/'cao-sha256',target,o,'--emit-object-lock',aid,d));pairs.extend([o,lock])
        run(native/'cao-bound-schedule','--native-bound-many',L,oracle,app,bind,abi,al,*pairs,'cao_spark_provider')
        expected=run(oracle,inp=b'\x01');assert (first/'app').read_bytes()==oracle.read_bytes() and run(second/'app',inp=b'\x01')==expected
        cohort=first/'cao.cohort';lock=first/'cao.resolved';plan=first/'plan/build.csp'
        lines=cohort.read_text().splitlines();assert lines[0]==f'CAO-COHORT\t3\tx86-64\t{n}\t{len(arcs)}' and len(lines)==7+2*n+len(arcs)
        assert lines[-len(arcs):]==[h(o.read_bytes()) for o in arcs]
        uses=[r.split('\t') for r in lock.read_text().splitlines() if r.startswith('use\t')];assert len(uses)==len(inputs)+1 and 'unused' not in lock.read_text()
        assert plan.read_bytes().count(b'ARC1\n')==1
        assert len(plan.read_bytes())==10+65*(len(inputs)+1)
        if n<=8:author(OLD,OLD_L,legacy);assert tree(legacy)==tree(first)
        elif n in (9,13):author(OLD,OLD_L,legacy,False);absent(legacy)
        assert not list(base.glob('*.cao-replay.*'))
        record={'objects':n,'explicit_objects':explicit,'archives':len(arcs),'packages':len(groups)+1,'plan_bytes':plan.stat().st_size,'cohort_bytes':cohort.stat().st_size,'lock_bytes':lock.stat().st_size,'app_sha256':h(oracle.read_bytes()),'result_hex':expected.hex(),'author_seconds':elapsed,'reviewed_exact':True,'old_exact':n<=8}
        receipt['cases'].append(record);print(json.dumps(record),flush=True)
        if (n,explicit)==cases[-1] and not os.getenv('CAO_MANAGED_ARCHIVE_LARGE'):
            def bad(tag,l=lock,c=cohort):
                dest=base/('bad-'+tag);replay(G2,dest,l,c,False);absent(dest);receipt['refusals'].append(tag)
            f=base/'bad-lock';ls=lock.read_text().splitlines()
            f.write_text('\n'.join(ls[:-1])+'\n');bad('missing-last-role',f)
            f=base/'bad-cohort';f.write_text('\n'.join(lines[:-1]+['0'*64])+'\n');bad('late-archive-digest',c=f)
            last=reg/(groups[-1][0]+'-1.0.0')/'fragments'/f'arc-{n-1:05d}.cao';src=last.read_bytes()
            last.write_bytes(src+b' ');bad('last-source-mutated');last.write_bytes(src)
            before=tree(first);author(G2,L,first,False);assert tree(first)==before and not list(base.glob('first.cao-replay.*'));receipt['refusals'].append('no-overwrite')
            # A non-ELF archive masquerading as a DSO must still be refused.
            m=last.parent.parent/'cao.package';orig=m.read_text();extra=last.parent/'dso-cap.cao';extra.write_bytes(src)
            m.write_text(orig+f'file\tfragment\tdso-cap\t{h(src)}\n')
            dest=base/'bad-dso-mixed';author(G2,L,dest,False);absent(dest);receipt['refusals'].append('mixed-dso-wrong-type')
            m.write_text(orig);extra.unlink()
    print(json.dumps(receipt,indent=2),flush=True)
