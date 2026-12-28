#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""AArch64 literal data loads: execute ELF and independently decode every relocated slot."""
import argparse,hashlib,json,struct,subprocess,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent;root=here.parents[1];fix=here/'fixtures'
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--tool',type=Path,default=root/'native-toolchain/experimental/linux-arm64/cao-prel-link-trio');p.add_argument('--baseline',type=Path);p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();assert __debug__
q=a.qemu.resolve()/'qemu-aarch64';tool=a.tool.resolve()
roles=('app','stdlib','provider');abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
parts=[((fix/f'arm-{r}-literal-address-object.cao').read_bytes(),abi,(fix/f'arm-{r}-literal-address.o').read_bytes()) for r in roles]
def run(exe,data,*args):
 r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=90);return r.returncode,r.stdout
def sha(x):return hashlib.sha256(x).hexdigest()
def request(v):return struct.pack('<4sIII',b'CBI3',*map(len,v))+b''.join(v)
def lock(i,v):return struct.pack('<4sIIIII',b'CBL3',183,i+1,*map(len,v))+b''.join(sha(x).encode() for x in v)+b''.join(v)
def author(i,v):
 x=lock(i,v);assert run(tool,request(v),'--author-'+roles[i])==(0,x);return x
def sections(raw):
 start=struct.unpack_from('<Q',raw,40)[0];n,st=struct.unpack_from('<HH',raw,60)
 h=[struct.unpack_from('<IIQQQQIIQQ',raw,start+64*i) for i in range(n)]
 names=raw[h[st][4]:h[st][4]+h[st][5]]
 return start,h,[names[s[0]:].split(b'\0',1)[0].decode() for s in h]
def align(v,n):return (v+n-1)&~(n-1)
def signed(v,bits):return v-(1<<bits) if v&(1<<(bits-1)) else v
def addresses(pp,image):
 # Independent layout: ELF permissions group, then each piece's aligned
 # section offsets, then program-header virtual bases. No linker source.
 ph=[struct.unpack_from('<II6Q',image,64+56*i) for i in range(struct.unpack_from('<H',image,56)[0])]
 ro=next(x for x in ph if x[:2]==(1,4));rw=next(x for x in ph if x[:2]==(1,6))
 bases=[ro[3],rw[3],None,0x400000+4096];infos=[];cursors=[0]*4;bss_align=4
 for _,_,raw in pp:
  _,hs,names=sections(raw);offs={};sz=[0]*4;al=[4]*4
  for k,s in enumerate(hs):
   kind,flags,n,alignment=s[1],s[2],s[5],s[8]
   if not n or not flags&2:continue
   group=3 if flags==6 else 2 if kind==8 else flags&1
   sz[group]=align(sz[group],alignment);offs[k]=(group,sz[group]);sz[group]+=n;al[group]=max(al[group],alignment)
  starts=[align(cursors[j],al[j]) if sz[j] else cursors[j] for j in range(4)]
  cursors=[starts[j]+sz[j] for j in range(4)];bss_align=max(bss_align,al[2])
  sym=next(s for s in hs if s[1]==2);strings=hs[sym[6]];ns=raw[strings[4]:strings[4]+strings[5]]
  syms=[]
  for i in range(sym[5]//24):
   k,it,ot,section,at,extent=struct.unpack_from('<IBBHQQ',raw,sym[4]+24*i)
   name=ns[k:].split(b'\0',1)[0].decode();syms.append((name,section,at,extent))
  infos.append((raw,hs,names,offs,starts,syms))
 bases[2]=align(rw[3]+rw[5],bss_align)
 symbols={}
 for raw,hs,names,offs,starts,syms in infos:
  for n,idx,at,size in syms:
   if n and idx in offs:
    g,off=offs[idx];symbols[n]=bases[g]+starts[g]+off+at
 return bases,symbols,infos

def oracle(pp,image):
 bases,symbols,infos=addresses(pp,image);checks=0;ops=set()
 for raw,hs,names,offs,starts,syms in infos:
  for s in hs:
   if s[1]!=4 or s[7] not in offs:continue
   g,off=offs[s[7]]
   if g!=3:continue
   for at,t,idx,addend in [struct.unpack_from('<QIIq',raw,s[4]+j) for j in range(0,s[5],24)]:
    if t!=273:continue
    before=struct.unpack_from('<I',raw,hs[s[7]][4]+at)[0]
    site=bases[3]+starts[3]+off+at
    word=struct.unpack_from('<I',image,site-0x400000)[0]
    assert word&~0x00ffffe0==before
    assert site+4*signed(word>>5&0x7ffff,19)==symbols[syms[idx][0]]+addend
    checks+=1;ops.add(before&~31)
 return checks,ops
def mutate(raw,edits):
 b=bytearray(raw)
 for at,fmt,v in edits:struct.pack_into('<'+fmt,b,at,v)
 return bytes(b)
def sec(raw,name):
 _,hs,n=sections(raw);return hs[n.index(name)]
locks=[author(i,v) for i,v in enumerate(parts)]
if a.baseline:
 for i,v in enumerate(parts):assert run(a.baseline.resolve(),request(v),'--author-'+roles[i])==(1,b'')
 assert run(a.baseline.resolve(),b''.join(locks))==(1,b'')
app,std,provider=[v[2] for v in parts]
changed=parts[2][:2]+(mutate(provider,[(sec(provider,'.rodata')[4],'I',24)]),)
fresh=author(2,changed)
r=sec(app,'.rela.text.app_data')
reordered=bytearray(app);reordered[r[4]:r[4]+r[5]]=b''.join(app[r[4]+i:r[4]+i+24] for i in range(r[5]-24,-1,-24))
ordered=parts[0][:2]+(bytes(reordered),);rl=author(0,ordered)
runs=checks=0;ops=set()
with tempfile.TemporaryDirectory() as td:
 exe=Path(td)/'app';base=None
 for records,pp,bias,unchanged in [(locks,parts,59,True),([rl,*locks[1:]],[ordered,*parts[1:]],59,True),([*locks[:2],fresh],[*parts[:2],changed],60,False),(locks,parts,59,True)]:
  rc,img=run(tool,b''.join(records));assert rc==0,rc
  if base is None:base=img
  assert (img==base)==unchanged
  n,o=oracle(pp,img);checks+=n;ops|=o
  exe.write_bytes(img);exe.chmod(0o700)
  for x,y in [(0,0),(9,10),(255,1),(1000,1000),(65500,5)]:
   assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535)),(x,y,bias,run(exe,struct.pack('<HH',x,y)))
   runs+=1
  assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
  assert run(exe,b'')==(1,b'');runs+=2
assert ops=={0x18000000,0x58000000,0x98000000,0x1c000000,0x5c000000,0x9c000000}
c=sec(app,'.text.app_data')[4];r=r[4]
fn=sec(app,'.rela.text.calc')[4]
bad=[
 [(c,'I',0xd8000009)], # PRFM
 [(c,'I',0xdc000009)], # reserved SIMD form
 [(c,'I',0x18000029)], # nonzero immediate
 [(c,'I',0x1800001f)], # WZR
 [(c,'I',0x94000000)], # branch not literal
 [(r,'Q',1)], # unaligned site
 [(r+12,'I',0)], # zero symbol
 [(r+16,'q',-4)], # negative addend
 [(r+16,'q',32)], # one past
 [(r+24+16,'q',4)], # misaligned 64-bit load
 [(r+4*24+16,'q',32)], # Q out of extent
 [(r+4*24+16,'q',4)], # Q unaligned
 [(r+24,'Q',0)], # duplicate slot
 [(fn+8,'I',273)], # function target not data
 [(fn+8,'I',273),(sec(app,'.text.calc')[4]+4,'I',0x18000009)], # canonical literal but function target
]
refusals=0
for edits in bad:
 obj=mutate(app,edits);v=parts[0][:2]+(obj,)
 assert run(tool,request(v),'--author-app')==(1,b''),edits
 assert run(tool,lock(0,v)+b''.join(locks[1:]))==(1,b''),edits
 refusals+=2
# Valid external addend in shape, outside resolved object, fails at link.
for addend in (8,4092):
 v=parts[0][:2]+(mutate(app,[(r+7*24+16,'q',addend)]),)
 rec=author(0,v)
 assert run(tool,rec+b''.join(locks[1:]))==(1,b'');refusals+=1
# A natural-width load must also be aligned at its final address, not
# merely have an aligned addend. Move app_const four bytes within its pool.
_,hs,names=sections(app);sym=hs[names.index('.symtab')];strs=hs[sym[6]]
strings=app[strs[4]:strs[4]+strs[5]]
sym_at=next(sym[4]+i for i in range(0,sym[5],24)
 if strings[struct.unpack_from('<I',app,sym[4]+i)[0]:].split(b'\0',1)[0]==b'app_const')
misaligned=parts[0][:2]+(mutate(app,[(sym_at+8,'Q',4),(sym_at+16,'Q',28),(r+4*24+16,'q',0)]),)
rec=author(0,misaligned)
assert run(tool,rec+b''.join(locks[1:]))==(1,b'');refusals+=1
assert run(tool,b''.join(locks[:2])+locks[2][:-len(provider)]+changed[2])==(1,b'');refusals+=1
receipt={'schema':'cao-arm64-literal-load-acceptance-v1','runner':'QEMU-user','empty_path':True,'linker_sha256':sha(tool.read_bytes()),'runtime_cases':runs,'decoded_literal_relocations':checks,'literal_opcodes':[hex(i) for i in sorted(ops)],'refusals':refusals,'old_linker_refusals':4 if a.baseline else 0,'upgrade_and_old_lock':[78,79,78]}
a.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
