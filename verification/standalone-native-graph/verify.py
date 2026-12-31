#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the independent native range/exact/locked source SDK, not caolib/CDP2."""
from pathlib import Path
import argparse, hashlib, json, subprocess, tempfile, time
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--target',choices=('x64','arm64','riscv64'),required=True)
p.add_argument('--sdk',type=Path,required=True)
p.add_argument('--qemu-bin-dir',type=Path)
p.add_argument('--count',type=int,default=1024)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()
assert __debug__ and 3<=a.count<=4096
sdk=a.sdk.resolve();x64=a.target=='x64'
q=None if x64 else a.qemu_bin_dir.resolve()/('qemu-aarch64' if a.target=='arm64' else 'qemu-riscv64')
native=() if x64 else (q,)
runner=() if x64 else ('--runner',q)
integrity=sdk/('cao-integrity' if x64 else 'cao-workspace-integrity')
compiler=sdk/('cao' if x64 else 'compiler')
replay=sdk/'cao-workspace-replay'
resolver=sdk/'cao-workspace-range'
builder=sdk/'cao-workspace-build'
def h(data):return hashlib.sha256(data).hexdigest()
def run(*cmd,ok=True):
    t=time.monotonic()
    r=subprocess.run(cmd,env={'PATH':'/nonexistent'},capture_output=True,timeout=1800)
    assert (r.returncode==0)==ok,(cmd,r.returncode,r.stderr,r.stdout)
    return r.stdout,round(time.monotonic()-t,3)
def tree(d):return {str(f.relative_to(d)):f.read_bytes() for f in d.rglob('*') if f.is_file()}
results={}
with tempfile.TemporaryDirectory(prefix='cao-large-standalone-') as tmp:
    d=Path(tmp);reg=d/'registry';reg.mkdir();ws=d/'workspace';index=reg/'cao.registry'
    names=['a-app','b-base']+[f'p{i:06d}-'+('x'*55) for i in range(a.count-2)]
    rows=[];pins={};digests={};requires=0
    lic=b'development fixture license\n';version='1.0.0'
    def pkg(name,ver,folder,dependencies,code='草·',effect='pure'):
        global requires
        loc=reg/folder;(loc/'fragments').mkdir(parents=True)
        (loc/'LICENSE').write_bytes(lic)
        src=(code+'\n').encode();(loc/'fragments/part.cao').write_bytes(src)
        manifest=f'CAO-PACKAGE\t1\npackage\t{name}\t{ver}\nlicense\t{h(lic)}\nfile\tfragment\tpart\t{h(src)}\n'.encode()
        (loc/'cao.package').write_bytes(manifest)
        dep=('CAO-DEPS\t2\n'+''.join(f'require\t{k}\t{v}\n' for k,v in dependencies)
             +f'effect\tfragment\tpart\t{effect}\n').encode()
        (loc/'cao.deps').write_bytes(dep)
        rows.append(f'package\t{name}\t{ver}\t{folder}\n')
        pins[name,ver]=f'package\t{name}\t{ver}\t{h(manifest)}\t{h(dep)}\n'.encode()
        digests[name,ver]=h(src)
        if ver==version and name in names:requires+=len(dependencies)
        return loc
    rootdeps=[(k,version) for k in reversed(names[1:])]
    app=pkg(names[0],version,'app',rootdeps,'草·？艹','write')
    pkg(names[1],version,'base',[])
    for i,k in enumerate(names[2:],2):
        # Long chain plus reconvergent DAG edges, not a flat registry-only test.
        pkg(k,version,f'd{i}',[(names[j],version) for j in reversed(range(i+1,min(i+4,len(names))))])
    # Highest compatible root candidate is invalid because its graph contains a cycle.
    pkg(names[0],'1.1.0','cyclic',rootdeps+[(names[0],'^1.0.0')],'草·草·？艹','write')
    for i in range(65):
        pkg('unused',f'1.0.{i}',f'u{i}',[])
    index.write_text('CAO-REGISTRY\t1\n'+''.join(reversed(rows)))
    def workspace(wide,range_mode):
        ws.write_text('CAO-WORKSPACE\t2\nallow\twrite\n'+
            f'require\t{names[0]}\t'+('^1.0.0' if range_mode else version)+'\n'+
            (''.join(f'require\t{k}\t{version}\n' for k in names[1:]) if wide else '')+
            f'use\t{names[1]}\tfragment\tpart\nuse\t{names[0]}\tfragment\tpart\n')
    def oracle():
        return b'CAO-DEPS-LOCK\t1\nworkspace\t'+h(ws.read_bytes()).encode()+b'\n'+b''.join(pins[k,version] for k in sorted(names))+b''.join(
            f'use\t{k}\t{version}\tfragment\tpart\t{digests[k,version]}\n'.encode() for k in (names[1],names[0]))
    def call(mode,out,lock=None,ok=True):
        if x64:
            args=(builder,'--sdk-'+mode,sdk,reg,ws)
            extra=(lock,) if mode=='locked' else ()
        else:
            args=(*native,builder,*runner,'--'+mode,replay,compiler,integrity,reg,ws)
            extra=(resolver,) if mode=='range' else (lock,) if mode=='locked' else ()
        _,elapsed=run(*args,*extra,out,ok=ok)
        if not ok:assert not out.exists()
        return elapsed
    workspace(True,False);expected=oracle();wide_size=ws.stat().st_size
    out=d/'exact';results['exact_seconds']=call('exact',out)
    assert (out/'cao.resolved').read_bytes()==expected
    assert run(*native,out/'app')[0]==b'2\n'
    # Independently replay the wide metadata lock.
    old=d/'exact-replay';results['exact_replay_seconds']=call('locked',old,out/'cao.resolved')
    assert tree(old)==tree(out)
    print(a.target,'exact and reviewed',a.count,'selected',flush=True)
    workspace(False,True);expected2=oracle();ranged=d/'ranged'
    results['range_seconds']=call('range',ranged)
    assert (ranged/'cao.resolved').read_bytes()==expected2 and run(*native,ranged/'app')[0]==b'2\n'
    print(a.target,'range backtracked from cyclic highest version',flush=True)
    # Real lock with a valid extra package is not a valid closure.
    bad=d/'bad.lock';absent=d/'absent'
    lines=expected2.splitlines(keepends=True);start=next(i for i,x in enumerate(lines) if x.startswith(b'use\t'))
    bad.write_bytes(b''.join(lines[:start])+pins['unused','1.0.0']+b''.join(lines[start:]))
    results['extra_pin_refusal_seconds']=call('locked',absent,bad,False)
    # Incorrect dependency hash/omitted pin and malformed LF controls are rejected.
    bad.write_bytes(expected2.replace(pins[names[1],version],b''))
    call('locked',absent,bad,False)
    bad.write_bytes(expected2+b'\x00')
    call('locked',absent,bad,False)
    bad.write_bytes(expected2.replace(pins[names[1],version],pins[names[1],version]*2))
    call('locked',absent,bad,False)
    # Last leaf depends on root; supply genuine new hash to test the graph,
    # not simply reject a mismatched manifest digest.
    leaf=reg/f'd{len(names)-1}'/'cao.deps'
    original=leaf.read_bytes();mutation=original+f'require\t{names[0]}\t{version}\n'.encode()
    leaf.write_bytes(mutation)
    pin=pins[names[-1],version]
    bad.write_bytes(expected2.replace(pin,pin.replace(h(original).encode(),h(mutation).encode())))
    call('locked',absent,bad,False)
    leaf.write_bytes(original)
    assert not list(d.rglob('*.cao-replay.*'))
    results.update(selected=a.count,candidates=len(rows),requirements=requires,
       wide_workspace_bytes=wide_size,wide_dependency_bytes=(app/'cao.deps').stat().st_size,
       registry_bytes=index.stat().st_size,lock_bytes=len(expected2),lock_sha256=h(expected2),
       wide_lock_sha256=h(expected),app_stdout='2\n',invalid=5,range_backtracking=True,deep_cycle=True,
       target=a.target,execution='native-linux' if x64 else 'qemu-user')
a.output.write_text(json.dumps(results,indent=2)+'\n')
print(json.dumps(results),flush=True)
