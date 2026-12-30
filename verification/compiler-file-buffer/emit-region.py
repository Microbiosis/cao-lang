#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Development-only regeneration of the exact x64 prefix emission region."""
from pathlib import Path
import sys,re,itertools,importlib.util,hashlib
spec=importlib.util.spec_from_file_location('opt',Path(__file__).resolve().parents[1]/'compiler-core/optimize.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
delta=m.delta_paths()
# exact contiguous x64 runtime block; the initial and final states are known
# from the independent prefix trace; both scratch cells begin/end zero.
original=Path(sys.argv[1]).read_bytes();assert hashlib.sha256(original).hexdigest()=='a4cb2a16562fc907af28544f6e92346a151edfd47815adc9fd534262be6a5832';source=original.decode();matches=list(re.finditer(r'\S+',source));tokens=[x.group() for x in matches];start,end=12935,19813;assert tokens[start:end][:9]==['艹草']*7+['曹曹','草·'];assert tokens[end]=='艹草'
raw=Path(sys.argv[2]).read_bytes();assert len(raw)==5376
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
