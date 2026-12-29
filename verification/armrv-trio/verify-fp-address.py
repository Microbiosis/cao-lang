#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""RV64 F/D memory relocations: run ELF and independently decode every slot."""
import argparse,hashlib,json,struct,subprocess,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent;root=here.parents[1];fix=here/'fixtures'
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--tool',type=Path,default=root/'native-toolchain/experimental/linux-riscv64/cao-prel-link-trio');p.add_argument('--baseline',type=Path);p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();assert __debug__
q=a.qemu.resolve()/'qemu-riscv64';tool=a.tool.resolve()
roles=('app','stdlib','provider');abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
parts=[((fix/f'rv-{r}-fp-address-object.cao').read_bytes(),abi,(fix/f'rv-{r}-fp-address.o').read_bytes()) for r in roles]
def run(exe,data,*args):
 r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=90);return r.returncode,r.stdout
def sha(x):return hashlib.sha256(x).hexdigest()
def request(v):return struct.pack('<4sIII',b'CBI3',*map(len,v))+b''.join(v)
def lock(i,v):return struct.pack('<4sIIIII',b'CBL3',243,i+1,*map(len,v))+b''.join(sha(x).encode() for x in v)+b''.join(v)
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
def relocations(raw):
 start,hs,names=sections(raw)
 for s in hs:
  if s[1]!=4:continue
  for j in range(0,s[5],24):
   at,t,idx,addend=struct.unpack_from('<QIIq',raw,s[4]+j)
   yield s[7],s[4]+j,at,t,idx,addend
def pairs(raw):
 _,hs,names=sections(raw)
 sym=next(s for s in hs if s[1]==2)
 rows=list(relocations(raw))
 for section,row,at,t,idx,addend in rows:
  if t not in (24,25):continue
  word=struct.unpack_from('<I',raw,hs[section][4]+at)[0]
  if word&127 not in (7,39):continue
  hiat=struct.unpack_from('<Q',raw,sym[4]+idx*24+8)[0]
  hi=next(z for z in rows if z[0]==section and z[2]==hiat and z[3]==23)
  yield section,row,at,t,word,hi
def oracle(pp,image):
 bases,symbols,infos=addresses(pp,image);checks=0;ops=set();nonzero=0
 for raw,hs,names,offs,starts,syms in infos:
  for section,row,at,t,before,hi in pairs(raw):
   g,off=offs[section];assert g==3
   _,_,hiat,_,idx,addend=hi
   pc=bases[3]+starts[3]+off+hiat
   site=bases[3]+starts[3]+off+at
   word=struct.unpack_from('<I',image,site-0x400000)[0]
   high=struct.unpack_from('<I',image,pc-0x400000)[0]
   high_before=struct.unpack_from('<I',raw,hs[section][4]+hiat)[0]
   assert high&0xfff==high_before
   if t==24:
    assert word&0xfffff==before
    imm=signed(word>>20,12)
   else:
    assert word&~0xfe000f80==before
    imm=signed((word>>25)*32+(word>>7&31),12)
   assert pc+signed(high>>12,20)*4096+imm==symbols[syms[idx][0]]+addend
   checks+=1;ops.add((before&127,before>>12&7));nonzero+=imm!=0
 return checks,ops,nonzero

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
r=sec(app,'.rela.text.app_data');reordered=bytearray(app);reordered[r[4]:r[4]+r[5]]=b''.join(app[r[4]+i:r[4]+i+24] for i in range(r[5]-24,-1,-24))
ordered=parts[0][:2]+(bytes(reordered),);rl=author(0,ordered)
# Add canonical RELAX metadata exclusively to real HI/LO records.
# The layout and bytes cannot change. This also exercises F/S companions
# with shared high instructions and nonzero final displacements.
hinted=[]
for i,(src,contract,raw) in enumerate(parts):
 b=bytearray(raw);sh,hs,names=sections(raw)
 for j,sec_hdr in enumerate(hs):
  if sec_hdr[1]!=4:continue
  rows=list(struct.iter_unpack('<QIIq',raw[sec_hdr[4]:sec_hdr[4]+sec_hdr[5]]))
  expanded=[]
  for row in rows:
   expanded.append(row)
   if row[1] in (23,24,25):expanded.append((row[0],51,0,0))
  if len(expanded)==len(rows):continue
  b+=bytes((-len(b))%8)
  payload=b''.join(struct.pack('<QIIq',*row) for row in expanded)
  struct.pack_into('<QQ',b,sh+j*64+24,len(b),len(payload));b+=payload
 hinted.append(author(i,(src,contract,bytes(b))))
runs=checks=nonzero=0;ops=set()
with tempfile.TemporaryDirectory() as td:
 exe=Path(td)/'app';base=None
 for records,pp,bias,same in [(locks,parts,59,True),([rl,*locks[1:]],[ordered,*parts[1:]],59,True),([*locks[:2],fresh],[*parts[:2],changed],60,False),(locks,parts,59,True)]:
  rc,img=run(tool,b''.join(records));assert rc==0
  if base is None:
   base=img
   assert run(tool,b''.join(hinted))==(0,base)
  assert (img==base)==same
  n,o,z=oracle(pp,img);checks+=n;ops|=o;nonzero+=z
  exe.write_bytes(img);exe.chmod(0o700)
  for x,y in [(0,0),(9,10),(255,1),(1000,1000),(65500,5)]:
   assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535))
   runs+=1
  assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
  assert run(exe,b'')==(1,b'');runs+=2
assert ops=={(7,2),(7,3),(39,2),(39,3)} and nonzero>0
refusals=0
def bad(i,raw):
 global refusals
 v=parts[i][:2]+(raw,)
 assert run(tool,request(v),'--author-'+roles[i])==(1,b'')
 assert run(tool,b''.join(locks[:i]+[lock(i,v)]+locks[i+1:]))==(1,b'')
 refusals+=2
for i,(_,_,raw) in enumerate(parts):
 _,hs,_=sections(raw)
 for section,row,at,t,word,hi in pairs(raw):
  site=hs[section][4]+at
  # Alter width to unsupported quad or half, nonzero immediate,
  # mismatched integer base, wrong low record kind, nonzero label addend.
  for edits in [[(site,'I',(word&~0x7000)|0x4000)],
                [(site,'I',(word&~0x7000)|0x1000)],
                [(site,'I',word|(1<<20 if t==24 else 1<<7))],
                [(site,'I',word^(1<<15))],
                [(row+8,'I',25 if t==24 else 24)],
                [(row+16,'q',1)]]:
   bad(i,mutate(raw,edits))
# Local RO target may not be written. Change a canonical load to S format
# with identical base and correct floating register source; independently
# recompute lock so the permission barrier, rather than hash, is tested.
section,row,at,t,word,hi=next(p for p in pairs(app) if p[3]==24)
_,hs,_=sections(app);site=hs[section][4]+at
store=(word&0xfff000)|((word>>7&31)<<20)|0x27
bad(0,mutate(app,[(site,'I',store),(row+8,'I',25)]))
# Shrink the local object below its 8-byte FLD extent.
_,hs,names=sections(app);sym=hs[names.index('.symtab')];strs=hs[sym[6]]
strings=app[strs[4]:strs[4]+strs[5]]
sym_at=next(sym[4]+i for i in range(0,sym[5],24) if strings[struct.unpack_from('<I',app,sym[4]+i)[0]:].split(b'\0',1)[0]==b'app_const')
bad(0,mutate(app,[(sym_at+16,'Q',4)]))
# Retain eight in-bounds data bytes but relocate the symbol to an address
# four bytes off its natural alignment. The individual object may reject
# early or the final static link must refuse without publishing bytes.
sh,hs,names=sections(app);idx=names.index('.rodata.app');hdr=hs[idx]
b=bytearray(app);b+=bytes((-len(b))%8);at=len(b)
b+=bytes(4)+app[hdr[4]:hdr[4]+hdr[5]]
struct.pack_into('<QQ',b,sh+idx*64+24,at,hdr[5]+4)
struct.pack_into('<Q',b,sh+idx*64+48,4)
struct.pack_into('<Q',b,sym_at+8,4)
v=parts[0][:2]+(bytes(b),);rc,rec=run(tool,request(v),'--author-app')
assert (rc,rec)==(1,b'') or (rc==0 and run(tool,rec+locks[1]+locks[2])==(1,b''))
assert run(tool,lock(0,v)+locks[1]+locks[2])==(1,b'');refusals+=2
# Cross-object valid-shaped reference still refuses out-of-extent at link.
_,hs,_=sections(std)
section,row,at,t,word,hi=max((p for p in pairs(std) if p[3]==25 and p[4]>>12&7==2),key=lambda p:p[2])
# The final FSW targets provider_zero (4 bytes).
v=parts[1][:2]+(mutate(std,[(hi[1]+16,'q',4)]),)
rec=author(1,v)
assert run(tool,locks[0]+rec+locks[2])==(1,b'');refusals+=1
# Cross-object RO store: a well-shaped FSW against cao_provider_bias
# is accepted in an individual source lock but rejected at final link.
section,row,at,t,word,hi=max(pairs(app),key=lambda p:p[2])
assert t==24 and word>>12&7==2
_,hs,_=sections(app);site=hs[section][4]+at
store=(word&0xfff000)|((word>>7&31)<<20)|0x27
v=parts[0][:2]+(mutate(app,[(site,'I',store),(row+8,'I',25)]),)
rec=author(0,v)
assert run(tool,rec+locks[1]+locks[2])==(1,b'');refusals+=1
# Hardware floating-point ABI flags are not enabled by this feature.
for flags in (2,4,6,8):
 bad(0,mutate(app,[(48,'I',flags)]))
# Tampered stale object hash cannot be accepted.
assert run(tool,b''.join(locks[:2])+locks[2][:-len(provider)]+changed[2])==(1,b'');refusals+=1
receipt={'schema':'cao-riscv64-fp-memory-acceptance-v1','runner':'QEMU-user','empty_path':True,'linker_sha256':sha(tool.read_bytes()),'runtime_cases':runs,'decoded_relocations':checks,'nonzero_low_offsets':nonzero,'opcodes':sorted(ops),'refusals':refusals,'old_linker_refusals':4 if a.baseline else 0,'canonical_relax_output_identical':True,'upgrade_and_old_lock':[78,79,78]}
a.receipt.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
