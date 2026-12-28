#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Canonical RV64 RELAX metadata without instruction shrinking.

Compare real Clang objects with their hint-stripped forms; both must produce
identical executables. Exercise malformed companions with fresh independent
locks, not just stale hashes.
"""
import argparse, hashlib, json, struct, subprocess, tempfile
from pathlib import Path

here=Path(__file__).resolve().parent
root=here.parents[1]
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('qemu', type=Path)
p.add_argument('--tool', type=Path, default=root/'native-toolchain/experimental/linux-riscv64/cao-prel-link-trio')
p.add_argument('--baseline', type=Path)
p.add_argument('--receipt', type=Path)
a=p.parse_args()
assert __debug__
q=a.qemu.resolve()/'qemu-riscv64'
tool=a.tool.resolve()
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
roles=['app','stdlib','provider']
fix=here/'fixtures'
def h(b): return hashlib.sha256(b).hexdigest()
def run(exe, data, *args):
    r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
    return r.returncode,r.stdout
def lock(i,parts):
    return struct.pack('<4sIIIII',b'CBL3',243,i+1,*map(len,parts))+b''.join(h(x).encode() for x in parts)+b''.join(parts)
def packet(parts): return struct.pack('<4sIII',b'CBI3',*map(len,parts))+b''.join(parts)
def author(i,parts):
    rec=lock(i,parts)
    assert run(tool,packet(parts),'--author-'+roles[i])==(0,rec)
    return rec
def sections(obj):
    sh=struct.unpack_from('<Q',obj,40)[0]; n,st=struct.unpack_from('<HH',obj,60)
    hdr=[struct.unpack_from('<IIQQQQIIQQ',obj,sh+64*i) for i in range(n)]
    names=obj[hdr[st][4]:hdr[st][4]+hdr[st][5]]
    return {names[x[0]:].split(b'\0')[0].decode():(sh+64*i,x) for i,x in enumerate(hdr)}
def rels(obj,name):
    _,x=sections(obj)[name];assert x[1]==4 and x[5]%24==0
    return list(struct.iter_unpack('<QIIq',obj[x[4]:x[4]+x[5]]))
def rel_names(obj):
    return [n for n,(_,x) in sections(obj).items() if x[1]==4]
def replace_rows(obj,name,rows):
    # Preserve the input's section offsets where practical. Appending a
    # relocation section is safe for these bounded fixture objects.
    pos,x=sections(obj)[name]
    raw=b''.join(struct.pack('<QIIq',*r) for r in rows)
    b=bytearray(obj)
    if len(raw)<=x[5]:
        b[x[4]:x[4]+len(raw)]=raw
        struct.pack_into('<Q',b,pos+32,len(raw))
    else:
        b+=bytes((-len(b))%8)
        struct.pack_into('<QQ',b,pos+24,len(b),len(raw))
        b+=raw
    return bytes(b)
def strip(obj):
    for n in rel_names(obj):
        rows=rels(obj,n)
        obj=replace_rows(obj,n,[r for r in rows if r[1]!=51])
    return obj
def fixture(kind):
    return [((fix/f'rv-{role}-{kind}-object.cao').read_bytes(),abi,(fix/f'rv-{role}-{kind}.o').read_bytes()) for role in roles]
def with_obj(parts,obj):return parts[:2]+(obj,)
parts=fixture('relax-hints')
count={};locations=[]
for i,part in enumerate(parts):
    for name in rel_names(part[2]):
        for j,r in enumerate(rels(part[2],name)):
            if r[1]!=51:continue
            prev=rels(part[2],name)[j-1]
            assert j and r==(prev[0],51,0,0)
            count[prev[1]]=count.get(prev[1],0)+1
            locations.append((i,name,j))
assert set(count)=={19,23,24,25} and sum(count.values())==11
records=[author(i,x) for i,x in enumerate(parts)]
stripped=[with_obj(x,strip(x[2])) for x in parts]
clean=[author(i,x) for i,x in enumerate(stripped)]
rc,img=run(tool,b''.join(records));assert rc==0 and img
assert run(tool,b''.join(clean))==(0,img)
baseline_refusals=0
if a.baseline:
    old=a.baseline.resolve()
    for i,x in enumerate(parts):
        assert run(old,packet(x),'--author-'+roles[i])==(1,b'')
        assert run(old,packet(stripped[i]),'--author-'+roles[i])==(0,clean[i])
        baseline_refusals+=1
    assert run(old,b''.join(records))==(1,b'');baseline_refusals+=1
    assert run(old,b''.join(clean))==(0,img)
# Accept canonical CALL as well as CALL_PLT using the same full-width pair.
i,name,j=next(x for x in locations if rels(parts[x[0]][2],x[1])[x[2]-1][1]==19)
rows=rels(parts[i][2],name);r=rows[j-1];rows[j-1]=(r[0],18,r[2],r[3])
call=author(i,with_obj(parts[i],replace_rows(parts[i][2],name,rows)))
assert run(tool,b''.join(records[:i]+[call]+records[i+1:]))==(0,img)
# GOT_HI20 companion is metadata only; all canonical static GOT checks still
# apply. Exercise both high/low companions using existing real GOT objects.
got=fixture('got-address');got_records=[author(i,x) for i,x in enumerate(got)]
got_hinted=[];got_hints=0
for i,x in enumerate(got):
    obj=x[2]
    for name in rel_names(obj):
        rows=rels(obj,name);new=[]
        for r in rows:
            new.append(r)
            if r[1] in (20,24):
                new.append((r[0],51,0,0));got_hints+=1
        if len(new)!=len(rows):obj=replace_rows(obj,name,new)
    got_hinted.append(author(i,with_obj(x,obj)))
rc,got_img=run(tool,b''.join(got_records));assert rc==0
assert got_hints and run(tool,b''.join(got_hinted))==(0,got_img)
# Provider upgrade and old-lock replay, with the unchanged hint metadata.
prov=parts[2][2];b=bytearray(prov)
struct.pack_into('<I',b,sections(prov)['.rodata'][1][4],24)
up=author(2,with_obj(parts[2],bytes(b)))
rc,upgrade=run(tool,b''.join(records[:2])+up);assert rc==0 and upgrade!=img
assert run(tool,b''.join(records))==(0,img)
runs=0
with tempfile.TemporaryDirectory() as d:
    exe=Path(d)/'app'
    for image,bias in [(img,59),(upgrade,60),(img,59),(got_img,59)]:
        exe.write_bytes(image);exe.chmod(0o700)
        for x,y in [(0,0),(9,10),(255,1),(1000,1000),(65500,5)]:
            assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535))
            runs+=1
        assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
        assert run(exe,b'')==(1,b'');runs+=2
# Every actual companion must reject a nonzero symbol/addend, a different
# location, a duplicate companion and an orphan/reordered companion. Also
# check that unsupported primary/ALIGN/duplicate real relocation fails.
refusals=0
for i,name,j in locations:
    original=parts[i][2];rows=rels(original,name);r=rows[j]
    variants=[
      rows[:j]+[(r[0],51,1,0)]+rows[j+1:],
      rows[:j]+[(r[0],51,0,1)]+rows[j+1:],
      rows[:j]+[(r[0]+4,51,0,0)]+rows[j+1:],
      rows[:j]+[r,r]+rows[j+1:],
      rows[:j-1]+[r]+rows[j-1:j]+rows[j+1:],
      rows[:j-1]+rows[j:], # orphan
      rows[:j-1]+[(r[0],52,0,0)]+rows[j:],
      rows[:j]+[(r[0],43,0,0)]+rows[j+1:], # ALIGN isn't harmless metadata
      rows[:j]+[rows[j-1]]+rows[j:], # duplicate primary
    ]
    for bad in variants:
        new=with_obj(parts[i],replace_rows(original,name,bad))
        assert run(tool,packet(new),'--author-'+roles[i])==(1,b''),(i,name,j,bad)
        assert run(tool,b''.join(records[:i]+[lock(i,new)]+records[i+1:]))==(1,b'')
        refusals+=2
    # Keep the primary and hint intact, but damage the primary instruction.
    # The hint must not make a noncanonical slot acceptable.
    code_name=name[len('.rela'):]
    damaged=bytearray(original)
    struct.pack_into('<I',damaged,sections(original)[code_name][1][4]+r[0],0)
    new=with_obj(parts[i],bytes(damaged))
    assert run(tool,packet(new),'--author-'+roles[i])==(1,b'')
    assert run(tool,b''.join(records[:i]+[lock(i,new)]+records[i+1:]))==(1,b'')
    refusals+=2
# RELAX is only accepted for the stated executable-section primary types.
# A real data relocation with an appended companion must be refused.
data_parts=fixture('data-origin')
data_records=[author(i,p) for i,p in enumerate(data_parts)]
data_found=False
for i,part in enumerate(data_parts):
    for name in rel_names(part[2]):
        if name.startswith('.rela.text') or not rels(part[2],name):continue
        rows=rels(part[2],name);r=rows[0]
        bad=with_obj(part,replace_rows(part[2],name,[r,(r[0],51,0,0)]+rows[1:]))
        assert run(tool,packet(bad),'--author-'+roles[i])==(1,b'')
        assert run(tool,b''.join(data_records[:i]+[lock(i,bad)]+data_records[i+1:]))==(1,b'')
        refusals+=2;data_found=True
assert data_found
assert run(tool,b''.join(records[:2])+records[2][:-len(prov)]+bytes(b))==(1,b'');refusals+=1
receipt={'schema':'cao-riscv64-relax-hints-v1','runtime':'QEMU-user','empty_path':True,
 'physical_hardware_verified':False,'linker_sha256':h(tool.read_bytes()),
 'actual_assembler_companions':count,'synthetic_got_pair_companions':got_hints,
 'call_variant_equal':True,'stripped_exact_elf_equal':True,'elf_sha256':h(img),
 'got_exact_elf_equal':True,'runtime_cases':runs,'malformed_and_stale_refusals':refusals,
 'baseline_refusals':baseline_refusals,'upgrade_and_old_lock':[78,79,78],
 'instruction_shrinking':False,'align_relocation_supported':False}
if a.receipt:a.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
