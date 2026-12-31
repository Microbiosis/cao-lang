#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual source plans beyond 128 rows and three decimal digits."""
import argparse, hashlib, json, shutil, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('target',choices=['x64','arm64','riscv64'])
for n in ('sdk','manager','qemu','receipt'):p.add_argument(n,type=Path)
p.add_argument('--count',type=int,default=1026)
p.add_argument('--direct-author',action='store_true')
p.add_argument('--boundaries',action='store_true')
p.add_argument('--capture-positive',type=Path,help='copy the actual verified large fixture for verify-cross-author.py')
a=p.parse_args();root=Path(__file__).resolve().parents[2];sdk=a.sdk.resolve();manager=a.manager.resolve()
q=[] if a.target=='x64' else [a.qemu.resolve()/('qemu-aarch64' if a.target=='arm64' else 'qemu-riscv64')]
runner=['--runner',q[0]] if q else []
rep=sdk/'cao-workspace-replay';ran=sdk/'cao-workspace-range';build=sdk/'cao-workspace-build'
cc=sdk/('compiler' if q else 'cao');sha=sdk/('cao-workspace-integrity' if q else 'cao-integrity')
h=lambda b:hashlib.sha256(b).hexdigest();env={'PATH':'/nonexistent'}
def run(*cmd,fail=False):
    r=subprocess.run(cmd,env=env,capture_output=True,timeout=900)
    assert (r.returncode!=0)==fail,(cmd[:10],r.returncode,r.stderr[:1000])
    return r
def m(*cmd,fail=False):return run(*q,manager,*cmd,fail=fail)
def rr(*cmd,fail=False):return run(*q,rep,*runner,*cmd,fail=fail)
def b(mode,reg,ws,dest,lock=None,compiler=cc,fail=False):
    ex=[lock] if mode=='locked' else ([ran] if mode=='range' and q else [])
    if q:return run(*q,build,*runner,'--'+mode,rep,compiler,sha,reg,ws,*ex,dest,fail=fail)
    if compiler==cc:return run(build,'--sdk-'+mode,sdk,reg,ws,*ex,dest,fail=fail)
    return run(build,'--'+mode,rep,compiler,sha,reg,ws,*([lock] if mode=='locked' else [ran] if mode=='range' else []),dest,fail=fail)
def check_plan(d,blobs,lock=None):
    expect=b'CSP1\n'+b''.join(h(s).encode()+b'\n' for s in blobs)
    assert (d/'build.csp').read_bytes()==expect
    expected={f'{i:03}.cao' for i in range(len(blobs))}|{'build.csp'}
    if lock is not None:
        expected.add('cao.resolved');assert (d/'cao.resolved').read_bytes()==lock
    assert set(p.name for p in d.iterdir())==expected
    assert all((d/f'{i:03}.cao').read_bytes()==s for i,s in enumerate(blobs))
    return h(expect)
start=time.monotonic()
with tempfile.TemporaryDirectory(prefix='cao-wide-csp-') as tmp:
    d=Path(tmp);reg=d/'registry';reg.mkdir();ws=d/'workspace';packages={};entries={}
    lic=b'fixture license\n'
    for pkg,names in [('core',('a','b','c','d')),('app',('e','f','g','emit'))]:
        loc=reg/pkg;(loc/'fragments').mkdir(parents=True);(loc/'LICENSE').write_bytes(lic)
        manifest=f'CAO-PACKAGE\t1\npackage\t{pkg}\t1.0.0\nlicense\t{h(lic)}\n'
        deps='CAO-DEPS\t2\n'+('require\tcore\t1.0.0\n' if pkg=='app' else '')
        for i,n in enumerate(names):
            raw=('草·？艹\n' if n=='emit' else ('草·草艹\n' if i%2 else '曹·操·\n')*(i+1)).encode()
            (loc/'fragments'/f'{n}.cao').write_bytes(raw);entries[(pkg,n)]=raw
            manifest+=f'file\tfragment\t{n}\t{h(raw)}\n'
            deps+=f'effect\tfragment\t{n}\t'+('write' if n=='emit' else 'pure')+'\n'
        (loc/'cao.package').write_text(manifest);(loc/'cao.deps').write_text(deps)
        packages[pkg]=(h(manifest.encode()),h(deps.encode()))
    (reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tcore\t1.0.0\tcore\npackage\tapp\t1.0.0\tapp\n')
    order=[x for x in entries if x!=('app','emit')]
    def fixture(count):
        uses=[order[i%len(order)] for i in range(count-1)]+[('app','emit')]
        raw=('CAO-WORKSPACE\t2\nallow\twrite\nrequire\tapp\t1.0.0\n'+''.join(f'use\t{pkg}\tfragment\t{n}\n' for pkg,n in uses)).encode()
        ws.write_bytes(raw)
        lock=('CAO-DEPS-LOCK\t1\nworkspace\t'+h(raw)+'\n'+''.join(f'package\t{pkg}\t1.0.0\t{packages[pkg][0]}\t{packages[pkg][1]}\n' for pkg in sorted(packages))+''.join(f'use\t{pkg}\t1.0.0\tfragment\t{n}\t{h(entries[pkg,n])}\n' for pkg,n in uses)).encode()
        return uses,[entries[u] for u in uses],raw,lock
    profiles=[]
    for count in ((127,128,129,1000,a.count) if a.boundaries else (a.count,)):
        uses,blobs,raw,expected=fixture(count);lock=d/f'lock-{count}';plan=d/f'export-{count}'
        m('deps-lock',reg,ws,lock);assert lock.read_bytes()==expected
        m('deps-replay-plan',reg,ws,lock,plan)
        plan_sha=check_plan(plan,blobs,expected)
        out=d/f'replay-{count}';rr(cc,sha,plan/'build.csp',plan,out);assert run(*q,out).stdout==b'1\n'
        if count==a.count:
            paths=[]
            for mode in ('exact','range','locked'):
                dst=d/mode;b(mode,reg,ws,dst,lock)
                assert (dst/'cao.resolved').read_bytes()==expected
                check_plan(dst/'plan',blobs)
                assert run(*q,dst/'app').stdout==b'1\n' and (dst/'app').read_bytes()==out.read_bytes()
                paths.append(dst)
                print(a.target,count,mode,'verified',flush=True)
            if a.direct_author:
                authored=d/'manual'
                rr('--author',sha,authored,*[reg/pkg/'fragments'/f'{n}.cao' for pkg,n in uses])
                assert check_plan(authored,blobs)==plan_sha
                app=d/'manual-app';rr(cc,sha,authored/'build.csp',authored,app)
                assert app.read_bytes()==out.read_bytes() and run(*q,app).stdout==b'1\n'
            if a.capture_positive:
                capture=a.capture_positive.resolve();capture.mkdir()
                shutil.copytree(reg,capture/'registry')
                shutil.copytree(plan,capture/plan.name)
                shutil.copy2(ws,capture/'workspace');shutil.copy2(lock,capture/lock.name)
            print(a.target,count,'all positive paths',flush=True)
        profiles.append({'uses':count,'plan_bytes':(plan/'build.csp').stat().st_size,'lock_bytes':len(expected),'plan_sha256':plan_sha,'app_sha256':h(out.read_bytes()),'output':'1'})
    assert a.count>1000 and len(raw)>0 and (plan/'1000.cao').exists()
    bad=d/'absent';refusals=0
    def clean():assert not bad.exists() and not list(d.rglob('*.cao-replay.*'))
    def refuse_replay(*args):
        global refusals
        rr(*args,fail=True);clean();refusals+=1
    cp=plan/'build.csp';saved=cp.read_bytes()
    # Wrong last digest, malformed tail, truncation and extra byte are distinct.
    for damaged in (saved[:-1],saved+b'!',saved[:-65]+b'G'+saved[-64:],saved[:-65]+b'0'*64+b'\n'):
        cp.write_bytes(damaged);refuse_replay(cc,sha,cp,plan,bad)
    cp.write_bytes(saved)
    late=plan/f'{a.count-1:03}.cao';orig=late.read_bytes()
    late.unlink();late.symlink_to(reg/'app/fragments/emit.cao');refuse_replay(cc,sha,cp,plan,bad)
    late.unlink();late.write_bytes(orig+b'\n');refuse_replay(cc,sha,cp,plan,bad)
    late.write_bytes(orig)
    # Failure after every fragment; cleanup must remove >999 plan files.
    b('locked',reg,ws,bad,lock,compiler=sha,fail=True);clean();refusals+=1
    old=out.read_bytes();rr(cc,sha,cp,plan,out,fail=True);assert out.read_bytes()==old;clean();refusals+=1
    # A malformed final reviewed use cannot be silently dropped or reordered.
    corrupt=d/'corrupt';corrupt.write_bytes(expected[:-1]);b('locked',reg,ws,bad,corrupt,fail=True);clean();refusals+=1
    forbidden=raw.replace(b'allow\twrite',b'allow\tpure')
    ws.write_bytes(forbidden);b('range',reg,ws,bad,fail=True);clean();refusals+=1
    ws.write_bytes(raw)
    if a.direct_author:
        rr('--author',sha,bad,*[reg/pkg/'fragments'/f'{n}.cao' for pkg,n in uses[:-1]],d/'missing',fail=True);clean();refusals+=1
    result={'target':a.target,'runtime':'QEMU-user' if q else 'Linux x64','profiles':profiles,'exact_range_locked_bundle_equal':True,'direct_author_verified':a.direct_author,'refusals':refusals,'seconds':round(time.monotonic()-start,2)}
    a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(result,flush=True)
