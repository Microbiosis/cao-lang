#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise CDL2 through the real caolib commands with independently authored expected locks."""
import argparse, hashlib, json, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('work',type=Path)
p.add_argument('target',choices=['x64','arm64','riscv64'])
p.add_argument('receipt',type=Path)
a=p.parse_args()
root=Path(__file__).resolve().parents[2]
work=a.work.resolve(); target=a.target
isa={'arm64':'aarch64','riscv64':'riscv64'}.get(target)
q=[work/'qemu/usr/bin'/('qemu-'+isa)] if isa else []
mgr=[*q,work/'managers'/('caolib-'+target)]
writer=work/('cdl2-'+target); compare=work/('clc1-'+target)
wflags=['--native-lock-writer',writer,*(['--native-lock-runner',q[0]] if q else [])]
cflags=['--native-lock-compare',compare,*wflags]
h=lambda b: hashlib.sha256(b).hexdigest()
def run(*cmd, fail=False):
    start=time.monotonic()
    r=subprocess.run([str(x) for x in cmd],env={'PATH':'/nonexistent'},capture_output=True,timeout=600)
    assert (r.returncode!=0)==fail,(cmd,r.returncode,r.stderr[:500])
    return r.stdout,r.stderr,round(time.monotonic()-start,3)
rows=[]
with tempfile.TemporaryDirectory(prefix='cdl2-') as tmp:
    d=Path(tmp);reg=d/'registry';reg.mkdir();ws=d/'workspace';idx=reg/'cao.registry'
    lic=(root/'LICENSE').read_bytes();inc='草·\n'.encode();emit='？艹\n'.encode()
    names=[f'p-{i:04d}-'+'x'*55 for i in range(1024)]
    for i,name in enumerate(names):
        pack=reg/name;(pack/'fragments').mkdir(parents=True)
        (pack/'LICENSE').write_bytes(lic)
        payload=emit if i==0 else inc
        (pack/'fragments/emit.cao').write_bytes(payload)
        (pack/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\temit\t{h(payload)}\n')
    for n in (48,49,256,1024):
        for i in range(n):
            dep=reg/names[i]/'cao.deps'
            if i+1<n: dep.write_text(f'CAO-DEPS\t1\nrequire\t{names[i+1]}\t1.0.0\n')
            else: dep.unlink(missing_ok=True)
        idx.write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{x}\t1.0.0\t{x}\n' for x in reversed(names[:n])))
        ws.write_text(f'CAO-WORKSPACE\t1\nrequire\t{names[0]}\t1.0.0\nuse\t{names[n-1]}\tfragment\temit\nuse\t{names[0]}\tfragment\temit\n')
        expected=f'CAO-DEPS-LOCK\t1\nworkspace\t{h(ws.read_bytes())}\n'
        for name in names[:n]:
            loc=reg/name;dep=loc/'cao.deps'
            expected+=f'package\t{name}\t1.0.0\t{h((loc/"cao.package").read_bytes())}\t{h(dep.read_bytes()) if dep.exists() else "-"}\n'
        expected+=f'use\t{names[n-1]}\t1.0.0\tfragment\temit\t{h(inc)}\nuse\t{names[0]}\t1.0.0\tfragment\temit\t{h(emit)}\n'
        data=expected.encode();lock=d/f'lock-{n}'
        _,_,elapsed=run(*mgr,'deps-lock',reg,ws,lock,*wflags)
        assert lock.read_bytes()==data
        baseline=d/f'baseline-{n}';_,_,base_elapsed=run(*mgr,'deps-lock',reg,ws,baseline);assert baseline.read_bytes()==data
        _,_,check_elapsed=run(*mgr,'deps-check',reg,ws,lock,*cflags)
        src=d/f'source-{n}.cao';run(*mgr,'deps-build',reg,ws,lock,src,*cflags);assert src.read_bytes()==inc+emit
        app=d/f'app-{n}';run(*mgr,'deps-exe',reg,ws,lock,root,app,*(['--runner',q[0]] if q else []),*cflags);assert run(*q,app)[0]==b'1\n'
        rows.append({'packages':n,'lock_bytes':len(data),'comparison_min_bytes':2*len(data),'lock_sha256':h(data),'native_lock_seconds':elapsed,'default_lock_seconds':base_elapsed,'native_check_seconds':check_elapsed,'output':'1'})
        print(target,rows[-1],flush=True)
    assert len(data)>65536 and 2*len(data)>3*65536
    bad=d/'bad';bad.write_bytes(data[:-1])
    out=d/'refused.cao';run(*mgr,'deps-build',reg,ws,bad,out,*cflags,fail=True);assert not out.exists()
    bad.write_bytes(data.replace(b'\tfragment\temit\t',b'\tfragment\temit\t',1)+b'\n')
    run(*mgr,'deps-check',reg,ws,bad,*cflags,fail=True)
    run(*mgr,'deps-lock',reg,ws,lock,*wflags,fail=True);assert lock.read_bytes()==data
    # An old CDL1 executable must fail, never fall back to a Zig-generated lock.
    legacy_flags=['--native-lock-writer',work/'legacy'/f'linux-{target}'/'lock-write',*(['--native-lock-runner',q[0]] if q else [])]
    run(*mgr,'deps-lock',reg,ws,out,*legacy_flags,fail=True);assert not out.exists()
    # Comparison must reject a same-length altered use digest.
    wrong=bytearray(data);wrong[-2]=ord('0') if wrong[-2]!=ord('0') else ord('1');bad.write_bytes(wrong)
    run(*mgr,'deps-check',reg,ws,bad,*cflags,fail=True)
a.receipt.write_text(json.dumps({'target':target,'rows':rows,'negative_cases':5},indent=2)+'\n')
