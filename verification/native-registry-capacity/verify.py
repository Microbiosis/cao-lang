#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native approved local package authoring, installation and registry transaction."""
import argparse, hashlib, json, shutil, subprocess, tempfile, time
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--target',choices=('x64','arm64','riscv64'),required=True)
p.add_argument('--sdk',type=Path,required=True)
p.add_argument('--qemu-bin-dir',type=Path)
p.add_argument('--count',type=int,required=True)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
assert __debug__ and a.count>=3
sdk=a.sdk.resolve()
x64=a.target=='x64'
q=None if x64 else a.qemu_bin_dir.resolve()/('qemu-aarch64' if a.target=='arm64' else 'qemu-riscv64')
native=() if x64 else (q,)
entry=sdk/('cao-workspace-build' if x64 else 'cao-workspace-sdk')
prefix=(entry,) if x64 else (q,entry,'--runner',q)
def h(b):return hashlib.sha256(b).hexdigest()
def run(*cmd,ok=True):
    r=subprocess.run(cmd,env={'PATH':'/nonexistent'},capture_output=True,timeout=3600)
    assert (r.returncode==0)==ok,(str(cmd[:8]),r.returncode,r.stderr,r.stdout)
    return r.stdout
def call(verb,*args,ok=True):return run(*prefix,('--sdk-' if x64 else '--')+verb,sdk,*args,ok=ok)
def tree(d):return {str(f.relative_to(d)):h(f.read_bytes()) for f in d.rglob('*') if f.is_file()}
start=time.monotonic()
with tempfile.TemporaryDirectory(prefix='cao-native-registry-capacity-') as tmp:
    d=Path(tmp);sources=d/'sources';sources.mkdir();ws=d/'workspace'
    names=['a-base','b-app']+[f'p{i:06d}-'+('x'*55) for i in range(a.count-2)]
    approved=[];digests={};pins={};rows=[]
    def package(i,name,dep,code,effect,version='1.0.0'):
        loc=sources/f's{i}';(loc/'fragments').mkdir(parents=True)
        lic=b'fixture license\n';src=(code+'\n').encode()
        (loc/'LICENSE').write_bytes(lic);(loc/'fragments/part.cao').write_bytes(src)
        (loc/'cao.index').write_text(f'CAO-INDEX\t1\npackage\t{name}\t{version}\nfile\tfragment\tpart\n')
        deps=('CAO-DEPS\t2\n'+f'effect\tfragment\tpart\t{effect}\n'+('' if dep is None else f'require\t{dep}\t1.0.0\n')).encode()
        (loc/'cao.deps').write_bytes(deps)
        call('pack',loc,loc/'cao.index',loc/'cao.package')
        actual=(loc/'cao.package').read_bytes()
        expected=f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\nfile\tfragment\tpart\t{h(src)}\n'.encode()
        assert actual==expected
        digests[name]=h(src);pins[name]=f'package\t{name}\t{version}\t{h(actual)}\t{h(deps)}\n'.encode()
        return (loc,h(actual),h(deps))
    for i,name in enumerate(names):
        dep=None if i==0 else names[i-1]
        approved.extend(package(i,name,dep,'草·？艹' if i==1 else '草·','write' if i==1 else 'pure'))
        rows.append(f'package\t{name}\t1.0.0\tpkg-{i:03}\n')
        if (i+1)%128==0:print(a.target,'native signed',i+1,flush=True)
    body=('CAO-WORKSPACE\t2\nallow\twrite\n'+''.join(f'require\t{k}\t1.0.0\n' for k in names)+
        f'use\t{names[0]}\tfragment\tpart\nuse\t{names[1]}\tfragment\tpart\n').encode()
    ws.write_bytes(body)
    expected_registry=('CAO-REGISTRY\t1\n'+''.join(rows)).encode()
    expected_lock=b'CAO-DEPS-LOCK\t1\nworkspace\t'+h(body).encode()+b'\n'+b''.join(pins[k] for k in sorted(names))+b''.join(
        f'use\t{k}\t1.0.0\tfragment\tpart\t{digests[k]}\n'.encode() for k in names[:2])
    out=d/'result'
    call('registry-build',ws,out,*approved)
    assert (out/'workspace').read_bytes()==body
    assert (out/'registry/cao.registry').read_bytes()==expected_registry
    assert (out/'build/cao.resolved').read_bytes()==expected_lock
    for i in range(a.count):
        source=sources/f's{i}';installed=out/'registry'/f'pkg-{i:03}'
        assert tree(installed)=={k:v for k,v in tree(source).items() if k!='cao.index'}
    assert run(*native,out/'build/app')==b'2\n'
    print(a.target,'transaction passed',a.count,len(body),len(expected_registry),len(expected_lock),flush=True)
    # Registry-only verifies the same files for the 129-package threshold.
    if a.count<200:
        reg=d/'registry';call('registry',reg,*approved);assert tree(reg)==tree(out/'registry')
    replay=d/'replay'
    if x64:call('locked',out/'registry',out/'workspace',out/'build/cao.resolved',replay)
    else:call('source-locked',out/'registry',out/'workspace',out/'build',replay)
    assert tree(replay)==tree(out/'build')
    bad=d/'absent';refused=0
    # Late failure after more than the old capacity, followed by full cleanup.
    subset=approved[:3*min(a.count,65)]
    def reject(*args,verb='registry-build',dest=bad,w=ws):
        global refused
        call(verb,*((w,dest) if verb=='registry-build' else (dest,)),*args,ok=False)
        if dest==bad:assert not dest.exists() and not dest.is_symlink()
        assert not list(d.rglob('*.cao-replay.*'));refused+=1
    reject(*subset,*subset[:3])
    alias=sources/'duplicate-copy';shutil.copytree(subset[0],alias)
    reject(*subset,alias,*subset[1:3])
    wrong=list(subset);wrong[-2]='0'*64;reject(*wrong)
    wrong=list(subset);wrong[-1]='0'*64;reject(*wrong,verb='registry')
    wrong=list(subset);wrong[-1]='-';reject(*wrong)
    reject(*subset[:-1])
    # Malformed metadata with the matching digest is rejected too.
    loc,mp,dp=subset[-3:]
    dep=loc/'cao.deps';old=dep.read_bytes();dep.write_bytes(b'CAO-DEPS\t2\ninvalid\n')
    wrong=list(subset);wrong[-1]=h(dep.read_bytes());reject(*wrong)
    dep.write_bytes(old)
    occupied=d/'occupied';occupied.mkdir();(occupied/'keep').write_text('keep')
    reject(*subset,dest=occupied);assert list(occupied.iterdir())==[occupied/'keep']
    badws=d/'invalid.workspace';badws.write_bytes(body+b'\x00')
    reject(*approved[:6],w=badws)
    # First few approved packages but an unresolved workspace cannot publish.
    reject(*approved[:3])
    result={'target':a.target,'approved_packages':a.count,'workspace_bytes':len(body),'registry_bytes':len(expected_registry),
            'lock_bytes':len(expected_lock),'lock_sha256':h(expected_lock),'app_output':'2\\n','reviewed_replay_equal':True,
            'registry_exact_snapshots':True,'refusals':refused,'seconds':round(time.monotonic()-start,2),
            'execution':'native' if x64 else 'qemu-user','child_path':'/nonexistent'}
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(result,flush=True)
