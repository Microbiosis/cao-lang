#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the exact old row boundary and metadata symlink refusal."""
import argparse, pathlib, tempfile, subprocess
parser=argparse.ArgumentParser()
parser.add_argument('new',type=pathlib.Path);parser.add_argument('old',type=pathlib.Path)
a=parser.parse_args()
new,old=a.new.resolve(),a.old.resolve()
with tempfile.TemporaryDirectory() as td:
    p=pathlib.Path(td);(p/'fragments').mkdir();(p/'LICENSE').write_text('license\n')
    def run(m,*args,ok=True):
        q=subprocess.run([m,*args],env={'PATH':'/nonexistent'},capture_output=True)
        assert (q.returncode==0)==ok,(q.returncode,q.stderr)
        return q.stderr
    idx=p/'idx'
    for i in range(129):(p/'fragments'/f'f{i:03d}.cao').write_text('草·\n')
    base='CAO-INDEX\t1\npackage\twide\t1.0.0\n'
    def index(n):return base+''.join(f'file\tfragment\tf{i:03d}\n' for i in range(n))
    idx.write_text(index(128))
    run(new,'pack',p,idx,p/'new');run(old,'pack',p,idx,p/'old')
    assert (p/'new').read_bytes()==(p/'old').read_bytes()
    idx.write_text(index(129));run(new,'pack',p,idx,p/'wide')
    err=run(old,'pack',p,idx,p/'refused',ok=False)
    assert b'TooManyRows' in err and not (p/'refused').exists()
    (p/'sym').symlink_to(idx);run(new,'pack',p,p/'sym',p/'symlink-output',ok=False)
    assert not (p/'symlink-output').exists()
    print('128 entries exact predecessor; 129 succeeds, prior rejected; symlink index refused')
