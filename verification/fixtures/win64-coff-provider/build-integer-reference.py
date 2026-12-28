#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Assemble x86-64 instruction references, convert their .text and symbols to bounded COFF."""
import argparse, hashlib, struct, subprocess, tempfile
from pathlib import Path
from linalg_coff import obj, emitter
here=Path(__file__).resolve().parent;repo=here.parents[2]
p=argparse.ArgumentParser();p.add_argument('--assembler',default='as');a=p.parse_args()
methods='uadd usub umul sadd ssub smul sneg sabs ucmp scmp udivmod sdivmod ugcd uisqrt uand uor uxor unot ushiftl ushiftr sshiftr upopcount uclz uctz urotl urotr umin umax smin smax'.split()
names=[('cao_number_'+m).encode() for m in methods]
def convert(raw, exports,imports):
    assert raw[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<HH',raw,16)==(1,62)
    sh=struct.unpack_from('<Q',raw,40)[0];size,n,si=struct.unpack_from('<HHH',raw,58)
    assert size==64
    sections=[struct.unpack_from('<IIQQQQIIQQ',raw,sh+64*i) for i in range(n)]
    def bytes_s(s):return raw[s[4]:s[4]+s[5]]
    def name(tab,off):return tab[off:].split(b'\0',1)[0]
    st=bytes_s(sections[si]);table={name(st,s[0]):(i,s) for i,s in enumerate(sections)}
    tid,ts=table[b'.text'];sy=table[b'.symtab'][1];strings=bytes_s(sections[sy[6]])
    sym={};index={}
    for k in range(sy[5]//24):
        no,info,other,sec,val,sz=struct.unpack_from('<IBBHQQ',raw,sy[4]+24*k)
        if info>>4==1:
            nm=name(strings,no);assert nm not in sym
            assert (nm in exports and sec==tid and info&15==2) or (nm in imports and sec==0 and val==0)
            sym[nm]=(nm,val,1 if sec else 0,0x20 if nm!=b'test_vectors' else 0);index[k]=nm
    order=exports+imports;assert set(order)==set(sym)
    code=bytes_s(ts);rels=[]
    for nm,(i,s) in table.items():
        if s[1]==4:
            assert nm==b'.rela.text' and s[7]==tid and s[9]==24
            for k in range(s[5]//24):
                off,info,add=struct.unpack_from('<QQq',raw,s[4]+24*k)
                assert info&0xffffffff in (2,4) and add==-4 and code[off:off+4]==b'\0'*4
                rels.append((off,order.index(index[info>>32]),4))
        elif i!=tid and s[2]&2:assert s[5]==0
    assert len(rels)==len(imports)
    return obj(b'.text',code,[sym[nm] for nm in order],rels)
with tempfile.TemporaryDirectory() as tmp:
    d=Path(tmp);pkg=repo/'stdlib/native/win64/number';lib=d/'lib.o';test=d/'app.o'
    for source,path in ((pkg/'number-integer.reference.S',lib),(here/'integer-test.reference.S',test)):
        subprocess.run([a.assembler,'--64','-o',path,source],check=True)
    raw=convert(lib.read_bytes(),names,[]);app=convert(test.read_bytes(),[b'cao_pfn'],[b'test_vectors',*names,b'test_provider'])
    src=pkg/'objects/number.cao';src.write_bytes(emitter(raw));(here/'integer-test.obj').write_bytes(app)
    h=lambda b:hashlib.sha256(b).hexdigest()
    (pkg/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\tcao-number\t1.6.0\nlicense\t{h((pkg/"LICENSE").read_bytes())}\nfile\tobject-source\tnumber\t{h(src.read_bytes())}\n')
    print(h(raw))
