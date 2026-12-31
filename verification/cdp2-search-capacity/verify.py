#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify ordered indexed search, exact closure and genuine alternate-work budget."""
import argparse, hashlib, json, struct, subprocess, time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('solver',type=Path);p.add_argument('receipt',type=Path);p.add_argument('--runner',type=Path);p.add_argument('--old',type=Path);a=p.parse_args()
def words(v):return struct.pack(f'<{len(v)}I',*v)
def frame(counts,roots,uses,rows):
    data=bytearray(b'CDP2'+words([len(counts),sum(counts),len(roots),len(uses),*roots,*uses,*counts]))
    for req in rows:
        data+=words([len(req)])
        for slot,allowed in req:data+=words([slot,len(allowed),*allowed])
    return bytes(data)
def run(raw,expected,status=0,old=False):
    args=[a.old.resolve()] if old else [*([a.runner.resolve()] if a.runner else []),a.solver.resolve()]
    t=time.monotonic();r=subprocess.run(args,input=raw,capture_output=True,env={'PATH':'/nonexistent'},timeout=180)
    assert (r.returncode,r.stdout,r.stderr)==(status,expected,b''),(r.returncode,len(r.stdout),r.stderr[:300])
    return round(time.monotonic()-t,4)
receipt={}
n=100001
raw=frame([1]*n,[0],[n-1], [[(i+1,[i+1])] if i+1<n else [] for i in range(n)])
expected=b'\xa7'+words(range(n))
receipt['chain']={'slots':n,'input_bytes':len(raw),'receipt_bytes':len(expected),'sha256':hashlib.sha256(expected).hexdigest(),'seconds':run(raw,expected)}
if a.old:receipt['chain']['old_refusal_seconds']=run(raw,b'',3,True)
# Wide active frontier, all roots, preserves ascending slot selection.
raw=frame([1]*n,list(range(n)),[],[[] for _ in range(n)])
receipt['all_roots']={'slots':n,'seconds':run(raw,expected)}
# One genuine alternative after a deep cyclic completion and full unwind.
raw=frame([2]+[1]*(n-1),[0],[n-1],[[(0,[0]),(1,[2])],[(1,[2])]]+[[(i+1,[i+2])] if i+1<n else [] for i in range(1,n)])
receipt['deep_rollback']={'slots':n,'seconds':run(raw,b'\xa7'+words(range(1,n+1)))}
# 511/512/513 eligible alternate selections, with deliberately cyclic
# candidates before a valid candidate; each excluded candidate is skipped.
for retries in (511,512,513):
    total=retries+1
    raw=frame([total],[0],[],[[(0,[i])] for i in range(retries)]+[[]])
    status=0 if retries<=512 else 3
    receipt[f'retries_{retries}']={'status':status,'seconds':run(raw,b'\xa7'+words([retries]) if not status else b'',status)}
# A huge blocked prefix is not a branch attempt.
raw=frame([1,4097],[0],[],[[(1,[4097])]]+[[] for _ in range(4097)])
receipt['blocked_prefix']={'skipped':4096,'seconds':run(raw,b'\xa7'+words([0,4097]))}
# Earlier selection invalidated by later constraints; inactive zero groups OK.
raw=frame([2,1,0],[0,1],[],[[],[],[(0,[1])]])
receipt['invalidated_selection']={'seconds':run(raw,b'\xa7'+words([1,2,0xffffffff]))}
a.receipt.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt),flush=True)
