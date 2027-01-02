# SPDX-License-Identifier: MIT
"""Actual short-import variable symbol and DLL names, ordinary AMD64 references."""
import sys,struct
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'verification/win64-import-capacity'))
from fixtures import generate,frame,archive,imp,real,packet,obj
def nm(n,suffix=b'A',prefix=b'probe_'):
    assert n>=len(prefix)+len(suffix)
    return prefix+b'z'*(n-len(prefix)-len(suffix))+suffix
def dll(n,suffix=b'A'):
    return nm(n-4,suffix,b'cao-test-')+b'.DLL'
def cmx(*xs,both=True):return (b'CMX2' if both else b'CMX1')+frame(*xs)[4:]
def names(n,s,d):
    return [(nm(s,f'{i:07d}'.encode()),dll(d,b'X') if d!=12 else b'cao-test.dll',0) for i in range(n)]
def make(n,s,d,both=True,ordinals=False):
    rows=names(n,s,d);m,h,i=generate(rows,both,True,ordinals)
    expected=[(1000+j if ordinals and j%2 else x,y.lower()) for j,(x,y,_) in enumerate(rows)]
    return m,h,i,expected
real_long=b'GetCurrentApplicationUserModelId'
assert len(real_long)>31
def genuine(both):
    # The real long export is loaded through the IAT, not invoked with
    # fabricated arguments; the final real GetCurrentThreadId is called.
    rows=[(real_long,b'kernel32.dll',0),(b'GetCurrentThreadId',b'kernel32.dll',0)]
    m,h,i=generate(rows,both,False)
    return cmx(m,h,*i,both=both),[(x,y) for x,y,_ in rows]
