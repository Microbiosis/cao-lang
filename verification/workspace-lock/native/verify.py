#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare a standalone Cao lock serializer with real resolver output."""
import argparse
from pathlib import Path
import subprocess
import tempfile
from hashlib import sha256

p=argparse.ArgumentParser()
p.add_argument('writer',type=Path)
p.add_argument('--runner',type=Path)
a=p.parse_args()
root=Path(__file__).resolve().parents[3]
env={'PATH':'/nonexistent'}
manager=root/'linux-x64'/'caolib'
cmd=([str(a.runner.resolve())] if a.runner else [])+[str(a.writer.resolve())]

def writer(data):
    r=subprocess.run(cmd,input=data,env=env,capture_output=True,timeout=180)
    assert r.returncode==0, r.stderr
    return r.stdout

def lock_cmd(*args):
    subprocess.run([manager,*args],env=env,check=True,capture_output=True,timeout=60)

def hexfield(digest):
    assert len(digest)==64
    return bytes(int(chr(c),16)+1 for c in digest)

def field(s):
    assert 1<=len(s)<=255
    return bytes([len(s)])+s

def pkg(*rows):
    name,version,digest,deps=rows
    return field(name)+field(version)+hexfield(digest)+(b'\x01' if deps==b'-' else b'\x02'+hexfield(deps))

def use(*rows):
    return b''.join(map(field,rows[:4]))+hexfield(rows[4])

def make(ws, package_rows, use_rows):
    return b'CDL2'+hexfield(ws)+b''.join(b'\x01'+pkg(*r) for r in package_rows)+b''.join(b'\x02'+use(*r) for r in use_rows)+b'\xa5'

def digest(data):
    return sha256(data).hexdigest().encode()

with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    registry=b'CAO-REGISTRY\t1\n'
    for name in ('beta','alpha'):
        package=base/name
        (package/'fragments').mkdir(parents=True)
        (package/'LICENSE').write_bytes((root/'LICENSE').read_bytes())
        (package/'fragments'/'part.cao').write_bytes('草·\n'.encode())
        ix=package/'index'
        ix.write_text(f'CAO-INDEX\t1\npackage\t{name}\t1.0.0\nfile\tfragment\tpart\n')
        lock_cmd('pack',package,ix,package/'cao.package')
        registry+=f'package\t{name}\t1.0.0\t{name}\n'.encode()
    (base/'cao.registry').write_bytes(registry)
    w=base/'work'
    result=base/'resolved'
    for strict in (False,True):
        ext=(b'CAO-WORKSPACE\t2\nallow\tpure\n' if strict else b'CAO-WORKSPACE\t1\n')
        w.write_bytes(ext+b'require\tbeta\t1.0.0\nuse\tbeta\tfragment\tpart\nuse\talpha\tfragment\tpart\n')
        a_dep=(b'CAO-DEPS\t2\neffect\tfragment\tpart\tpure\n' if strict else None)
        b_dep=(b'CAO-DEPS\t2\n' if strict else b'CAO-DEPS\t1\n')+b'require\talpha\t1.0.0\n'
        if strict: b_dep+=b'effect\tfragment\tpart\tpure\n'
        if a_dep: (base/'alpha'/'cao.deps').write_bytes(a_dep)
        (base/'beta'/'cao.deps').write_bytes(b_dep)
        lock_cmd('deps-lock',base,w,result)
        pack=[(name,b'1.0.0',digest((base/name.decode()/'cao.package').read_bytes()),
               digest(meta) if meta else b'-') for name,meta in ((b'alpha',a_dep),(b'beta',b_dep))]
        entries=[(name,b'1.0.0',b'fragment',b'part',digest((base/name.decode()/'fragments'/'part.cao').read_bytes())) for name in (b'beta',b'alpha')]
        frame=make(digest(w.read_bytes()),pack,entries)
        got=writer(frame)
        assert got==result.read_bytes()+b'\xa8',(got,result.read_bytes())
        native=base/'native.resolved'
        native.write_bytes(got[:-1])
        lock_cmd('deps-check',base,w,native)
        composed=base/'assembled.cao'
        lock_cmd('deps-build',base,w,native,composed)
        assert composed.read_bytes().replace(b'\n',b'')=='草·草·'.encode()
        native.unlink()
        composed.unlink()
        result.unlink()

print('Ordinary and strict policy: byte-identical locks; independently selected exports retained in use order.')
rejects=0
def reject(f):
    global rejects
    assert not writer(f).endswith(b'\xa8'), f
    rejects+=1
for n in range(len(frame)):
    reject(frame[:n])
for pos,invalid in ((0,0),(3,1),(4,0),(4,17),(68,0),(68,3),(69,0),(70,9),(70,10),(len(frame)-1,0)):
    reject(frame[:pos]+bytes([invalid])+frame[pos+1:])
reject(frame+b'X')
zero=b'0'*64
allhex=b'0123456789abcdef'*4
stub=(b'pkg',b'1.0.0',allhex,b'-')
assert writer(make(zero,[stub],[]))==b'CAO-DEPS-LOCK\t1\nworkspace\t'+zero+b'\npackage\tpkg\t1.0.0\t'+allhex+b'\t-\n\xa8'
lots=[(f'p{i:02}'.encode(),b'1.0.0',zero,b'-') for i in range(1024)]
uses=[(b'p00',b'1.0.0',b'fragment',f'f{i:03}'.encode(),zero) for i in range(128)]
want=b'CAO-DEPS-LOCK\t1\nworkspace\t'+zero+b'\n'+b''.join(b'package\t'+b'\t'.join(row)+b'\n' for row in lots)+b''.join(b'use\t'+b'\t'.join(row)+b'\n' for row in uses)+b'\xa8'
assert writer(make(zero,lots,uses))==want
reject(make(zero,[],[]))
reject(make(zero,[],uses[:1]))
reject(make(zero,[stub],uses[:1])[:-1]+b'\x01'+pkg(*stub)+b'\xa5')
reject(b'CDL1'+bytes([1,0])+hexfield(zero)+pkg(*stub)+b'\xa5')
print(f'1024 packages, 128 exports, zero exports, all digest nibble values, {rejects} malformed frames rejected.')
