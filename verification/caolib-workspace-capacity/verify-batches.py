#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Small real fixture probes CEP1 batch seams, order, and empty policy."""
import argparse, hashlib, json, subprocess, tempfile
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('manager',type=Path);p.add_argument('profile',type=Path);p.add_argument('receipt',type=Path)
a=p.parse_args();h=lambda b:hashlib.sha256(b).hexdigest();m=a.manager.resolve();profile=a.profile.resolve()
with tempfile.TemporaryDirectory() as td:
    d=Path(td);r=d/'r';pkg=r/'p';(pkg/'fragments').mkdir(parents=True)
    lic=b'fixture\n';src='草·\n'.encode()
    (pkg/'LICENSE').write_bytes(lic)
    for n in ('pure','write','spawn','missing'):(pkg/'fragments'/f'{n}.cao').write_bytes(src)
    (pkg/'cao.package').write_text('CAO-PACKAGE\t1\npackage\tp\t1.0.0\nlicense\t'+h(lic)+'\n'+''.join(f'file\tfragment\t{n}\t{h(src)}\n' for n in ('pure','write','spawn','missing')))
    (pkg/'cao.deps').write_text('CAO-DEPS\t2\neffect\tfragment\tpure\tpure\neffect\tfragment\twrite\twrite\neffect\tfragment\tspawn\tspawn\n')
    (r/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tp\t1.0.0\tp\n')
    w=d/'w';flags=['--native-workspace',profile];cases=[]
    for n in (0,1,127,128,129,255,256,257,385):
        rows=['pure']*n
        for bad in (None,'write','spawn','missing'):
            if n==0 and bad is not None:continue
            use=rows.copy()
            if bad:use[-1]=bad
            w.write_text('CAO-WORKSPACE\t2\nallow\tpure\nrequire\tp\t1.0.0\n'+''.join(f'use\tp\tfragment\t{k}\n' for k in use))
            o=d/'default';v=d/'native'
            results=[]
            for path,f in ((o,[]),(v,flags)):
                rr=subprocess.run([m,'deps-lock',r,w,path,*f],env={'PATH':'/nonexistent'},capture_output=True,timeout=30)
                assert (rr.returncode!=0)==bool(bad),(n,bad,rr.stderr)
                if bad:assert (f'/{bad}' in rr.stderr.decode()) and (b'MissingEffectDeclaration' if bad=='missing' else b'EffectNotAllowed') in rr.stderr and not path.exists()
                else:results.append(path.read_bytes());path.unlink()
            if not bad:assert results[0]==results[1]
            cases.append([n,bad])
    # Exact zero/near-boundary lock and old CSP1 generation were unchanged.
    w.write_text('CAO-WORKSPACE\t1\nrequire\tp\t1.0.0\n'+'use\tp\tfragment\tpure\n'*128)
    subprocess.run([m,'deps-lock',r,w,d/'lock'],env={'PATH':'/nonexistent'},check=True,timeout=30)
    subprocess.run([m,'deps-replay-plan',r,w,d/'lock',d/'plan'],env={'PATH':'/nonexistent'},check=True,timeout=30)
    assert (d/'plan/build.csp').read_text()=='CSP1\n'+(h(src)+'\n')*128
    assert all((d/'plan'/f'{i:03}.cao').read_bytes()==src for i in range(128))
    a.receipt.write_text(json.dumps({'cases':cases,'native_default_agree':True,'replay_128_exact':True},indent=2)+'\n')
