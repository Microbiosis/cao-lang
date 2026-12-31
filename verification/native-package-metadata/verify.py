#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native pack/install/registry workspace closure for large per-package metadata."""
import argparse, hashlib, json, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('--target',choices=('x64','arm64','riscv64'),required=True)
p.add_argument('--sdk',type=Path,required=True)
p.add_argument('--qemu-bin-dir',type=Path)
p.add_argument('--count',type=int,required=True)
p.add_argument('--requirements',type=int,default=129)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args();assert __debug__ and a.count>=129
sdk=a.sdk.resolve();x64=a.target=='x64'
q=None if x64 else a.qemu_bin_dir.resolve()/('qemu-aarch64' if a.target=='arm64' else 'qemu-riscv64')
native=() if x64 else (q,)
prefix=(sdk/'cao-workspace-build',) if x64 else (q,sdk/'cao-workspace-sdk','--runner',q)
def h(b):return hashlib.sha256(b).hexdigest()
def run(*cmd,ok=True):
    r=subprocess.run(cmd,env={'PATH':'/nonexistent'},capture_output=True,timeout=3600)
    assert (r.returncode==0)==ok,(str(cmd[:8]),r.returncode,r.stderr,r.stdout)
    return r.stdout
def call(verb,*args,ok=True):return run(*prefix,('--sdk-' if x64 else '--')+verb,sdk,*args,ok=ok)
def tree(d):return {str(f.relative_to(d)):h(f.read_bytes()) for f in d.rglob('*') if f.is_file()}
start=time.monotonic()
with tempfile.TemporaryDirectory(prefix='cao-package-metadata-') as tmp:
    d=Path(tmp);loc=d/'wide';loc.mkdir();lic=b'fixture license\n';(loc/'LICENSE').write_bytes(lic)
    kinds=('fragment','tool','example')
    for k,folder in zip(kinds,('fragments','tools','examples')):(loc/folder).mkdir()
    names=[f'f{i:06d}-'+('x'*54) for i in range(a.count)]
    records=[];effects=[];manifest=[];selected=[]
    for i,name in enumerate(names):
        k='fragment' if i in (0,a.count-1) else kinds[i%3]
        folder={'fragment':'fragments','tool':'tools','example':'examples'}[k]
        code=('草·？艹' if i==a.count-1 else '草·')+'\n'
        data=code.encode();(loc/folder/f'{name}.cao').write_bytes(data)
        records.append(f'file\t{k}\t{name}\n');effects.append(f'effect\t{k}\t{name}\t'+('write' if i==a.count-1 else 'pure')+'\n')
        manifest.append(f'file\t{k}\t{name}\t{h(data)}\n')
        if i in (0,a.count-1):selected.append((name,h(data)))
    # Same logical name in a different kind is legal.
    (loc/'tools'/f'{names[0]}.cao').write_bytes('草·\n'.encode())
    records.append(f'file\ttool\t{names[0]}\n')
    manifest.append(f'file\ttool\t{names[0]}\t{h("草·".encode()+bytes([10]))}\n')
    effects.append(f'effect\ttool\t{names[0]}\tpure\n')
    index=('CAO-INDEX\t1\npackage\twide\t1.0.0\n'+''.join(records)).encode()
    expected=('CAO-PACKAGE\t1\npackage\twide\t1.0.0\nlicense\t'+h(lic)+'\n'+''.join(manifest)).encode()
    (loc/'cao.index').write_bytes(index)
    call('pack',loc,loc/'cao.index',loc/'cao.package')
    assert (loc/'cao.package').read_bytes()==expected
    print(a.target,'authored',len(records),'metadata rows',len(index),len(expected),flush=True)
    deps=[];triples=[];pins={}
    for i in range(a.requirements):
        name=f'p{i:06d}-'+('q'*54);dep=d/f'd{i}';(dep/'fragments').mkdir(parents=True)
        (dep/'LICENSE').write_bytes(lic);(dep/'fragments/part.cao').write_bytes('草·\n'.encode())
        (dep/'cao.index').write_text(f'CAO-INDEX\t1\npackage\t{name}\t1.0.0\nfile\tfragment\tpart\n')
        call('pack',dep,dep/'cao.index',dep/'cao.package')
        digest=h((dep/'cao.package').read_bytes());triples.extend((dep,digest,'-'))
        pins[name]=f'package\t{name}\t1.0.0\t{digest}\t-\n'
        deps.append(f'require\t{name}\t1.0.0\n')
    depdata=('CAO-DEPS\t2\n'+''.join(deps)+''.join(effects)).encode()
    (loc/'cao.deps').write_bytes(depdata)
    pins['wide']=f'package\twide\t1.0.0\t{h(expected)}\t{h(depdata)}\n'
    approved=(loc,h(expected),h(depdata));installed=d/'installed'
    call('install',*approved[:1],installed,*approved[1:])
    assert tree(installed)=={k:v for k,v in tree(loc).items() if k!='cao.index'}
    ws=d/'workspace';body=('CAO-WORKSPACE\t2\nallow\twrite\nrequire\twide\t1.0.0\n'+''.join(f'use\twide\tfragment\t{k}\n' for k,v in selected)).encode();ws.write_bytes(body)
    lock=('CAO-DEPS-LOCK\t1\nworkspace\t'+h(body)+'\n'+''.join(pins[k] for k in sorted(pins))+''.join(f'use\twide\t1.0.0\tfragment\t{k}\t{v}\n' for k,v in selected)).encode()
    bundle=d/'bundle';call('registry-build',ws,bundle,*approved,*triples)
    assert (bundle/'build/cao.resolved').read_bytes()==lock and run(*native,bundle/'build/app')==b'2\n'
    assert tree(bundle/'registry/pkg-000')==tree(installed)
    reviewed=d/'reviewed'
    if x64:call('locked',bundle/'registry',bundle/'workspace',bundle/'build/cao.resolved',reviewed)
    else:call('source-locked',bundle/'registry',bundle/'workspace',bundle/'build',reviewed)
    assert tree(reviewed)==tree(bundle/'build')
    exact=d/'exact'
    if x64:call('exact',bundle/'registry',bundle/'workspace',exact)
    else:run(q,sdk/'cao-workspace-build','--runner',q,'--exact',sdk/'cao-workspace-replay',sdk/'compiler',sdk/'cao-workspace-integrity',bundle/'registry',bundle/'workspace',exact)
    assert tree(exact)==tree(bundle/'build')
    print(a.target,'install/range/exact/reviewed output 2',len(depdata),len(lock),flush=True)
    # Metadata rejection after traversing the large table; test independent direct consumers
    # after corrupting a late manifest row while keeping the ordinary source files intact.
    bad=d/'absent';refused=0
    def absent():assert not bad.exists() and not list(d.rglob('*.cao-replay.*'))
    def badpack(data):
        global refused
        (loc/'cao.index').write_bytes(data);call('pack',loc,loc/'cao.index',bad,ok=False);absent();refused+=1
    badpack(index+records[-2].encode());badpack(index+b'\x00\n');badpack(index[:-1]);(loc/'cao.index').write_bytes(index)
    def reject(m,dep,mp=None,dp=None):
        global refused
        (loc/'cao.package').write_bytes(m);(loc/'cao.deps').write_bytes(dep)
        call('install',loc,bad,mp or h(m),dp or h(dep),ok=False);absent();refused+=1
    reject(expected+manifest[-2].encode(),depdata)
    reject(expected+b'\x00\n',depdata)
    reject(expected,depdata+effects[-2].encode())
    reject(expected,depdata+b'effect\tfragment\tunknown\tpure\n')
    reject(expected,depdata[:-1])
    reject(expected,depdata,mp='0'*64);reject(expected,depdata,dp='0'*64)
    # Late wrong source digest in a valid, approved manifest.
    reject(expected.replace(manifest[-2].encode(),manifest[-2].replace(selected[-1][1],'0'*64).encode()),depdata)
    dest=bundle/'registry/pkg-000/cao.package';dest.write_bytes(expected+manifest[-2].encode())
    if x64:
        call('range',bundle/'registry',ws,bad,ok=False);absent();refused+=1
        call('exact',bundle/'registry',ws,bad,ok=False);absent();refused+=1
        call('locked',bundle/'registry',ws,bundle/'build/cao.resolved',bad,ok=False);absent();refused+=1
    else:
        call('source',bundle/'registry',ws,bad,ok=False);absent();refused+=1
        run(q,sdk/'cao-workspace-build','--runner',q,'--exact',sdk/'cao-workspace-replay',sdk/'compiler',sdk/'cao-workspace-integrity',bundle/'registry',ws,bad,ok=False);absent();refused+=1
        call('source-locked',bundle/'registry',ws,bundle/'build',bad,ok=False);absent();refused+=1
    dest.write_bytes(expected)
    result={'target':a.target,'manifest_entries':len(records),'dependency_requirements':len(deps),'effect_entries':len(effects),
            'index_bytes':len(index),'manifest_bytes':len(expected),'deps_bytes':len(depdata),'lock_bytes':len(lock),'lock_sha256':h(lock),
            'output':'2\\n','exact_range_reviewed_equal':True,'installed_exact':True,'refusals':refused,'seconds':round(time.monotonic()-start,2)}
    a.output.write_text(json.dumps(result,indent=2)+'\n');print(result,flush=True)
