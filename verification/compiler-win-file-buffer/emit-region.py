#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Development-only regeneration of the exact Win64 prefix emission region."""
from pathlib import Path
import sys,re,itertools,importlib.util,hashlib
spec=importlib.util.spec_from_file_location('opt',Path(__file__).resolve().parents[1]/'compiler-core/optimize.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
delta=m.delta_paths()
# exact contiguous Win64 runtime block; the initial and final states are known
# from the independent prefix trace; both scratch cells begin/end zero.
original=Path(sys.argv[1]).read_bytes();assert hashlib.sha256(original).hexdigest()=='e838c98b49db0fc0c16c86259db6b7594c1ec65c28e8e4a7748ef9826baeec0f';source=original.decode();matches=list(re.finditer(r'\S+',source));tokens=[x.group() for x in matches];start,end=2752,12524;assert tokens[start:end][:9]==['艹草']*7+['曹曹','曹·'];assert tokens[end]=='艹草'
raw=Path(sys.argv[2]).read_bytes();assert len(raw)==4096
a=[];cur=0
def assign(v):
 global cur
 a.extend(min((delta[(v-cur)%256],('··',)+delta[v],('曹？',)+delta[(v+1)%256],('操？',)+delta[(v-1)%256]),key=lambda p:m.cost(p,m.ARITH)))
 cur=v
right=['曹曹']+['艹草']*7;left=['操操']+['艹艹']*7
a+=right
for v,g in itertools.groupby(raw):
 n=len(list(g));assign(v)
 # Reuse same scratch cell as original, moving 15 cells in each direction.
 # Last byte stays in cell 10; count goes back to zero at cell -5.
 while n>=10:
  k=min(n,255);a+=left
  a.extend(delta[k]);a+=['？草','草艹']+right+['·艹']+left+['？？']+right
  n-=k
 a+=['·艹']*n
assign(0);a+=left
new='\n  '.join(' '.join(a[i:i+14]) for i in range(0,len(a),14))
result=source[:matches[start].start()]+new+source[matches[end-1].end():]
Path(sys.argv[3]).write_text(result)
print('old/new glyphs in emitter',end-start,len(a))
