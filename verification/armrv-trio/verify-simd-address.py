#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""AArch64 scaled SIMD/FP and LDRSW relocations: run ELF and decode every relocated slot."""
import argparse,hashlib,json,struct,subprocess,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent;root=here.parents[1];fix=here/'fixtures'
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--tool',type=Path,default=root/'native-toolchain/experimental/linux-arm64/cao-prel-link-trio');p.add_argument('--baseline',type=Path);p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();assert __debug__
q=a.qemu.resolve()/'qemu-aarch64';tool=a.tool.resolve()
roles=('app','stdlib','provider');abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
parts=[((fix/f'arm-{r}-simd-address-object.cao').read_bytes(),abi,(fix/f'arm-{r}-simd-address.o').read_bytes()) for r in roles]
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
 bases,symbols,infos=addresses(pp,image);checks=0;ops=set();nonzero=0
 scales={278:1,284:2,285:4,286:8,299:16}
 for raw,hs,names,offs,starts,syms in infos:
  for s in hs:
   if s[1]!=4 or s[7] not in offs:continue
   g,off=offs[s[7]]
   if g!=3:continue
   rows=[struct.unpack_from('<QIIq',raw,s[4]+j) for j in range(0,s[5],24)]
   for at,t,idx,addend in rows:
    if t not in scales:continue
    origin=hs[s[7]][4]+at;before=struct.unpack_from('<I',raw,origin)[0]
    if not (before&0x04000000 or before&0xfffffc00==0xb9800000):continue
    reg=before>>5&31
    hi=max(z[0] for z in rows if z[1]==275 and z[2]==idx and z[3]==addend and z[0]<at and struct.unpack_from('<I',raw,hs[s[7]][4]+z[0])[0]&31==reg)
    site=bases[3]+starts[3]+off+at;pc=bases[3]+starts[3]+off+hi
    word=struct.unpack_from('<I',image,site-0x400000)[0];high=struct.unpack_from('<I',image,pc-0x400000)[0]
    pages=signed(((high>>5&0x7ffff)<<2)|(high>>29&3),21)
    offset=(word>>10&4095)*scales[t]
    assert (word&~0x003ffc00)==before
    assert (pc&~4095)+pages*4096+offset==symbols[syms[idx][0]]+addend,(syms[idx],t,offset)
    checks+=1;ops.add((t,('vector-store' if not before&0x00400000 else 'vector-load') if before&0x04000000 else 'signed-word'))
    nonzero+=offset!=0
 return checks,ops,nonzero
def mutate(raw,edits):
 b=bytearray(raw)
 for at,fmt,v in edits:struct.pack_into('<'+fmt,b,at,v)
 return bytes(b)
def sec(raw,name):
 start,hs,n=sections(raw);return hs[n.index(name)]
locks=[author(i,v) for i,v in enumerate(parts)]
if a.baseline:
 for i,v in enumerate(parts):assert run(a.baseline.resolve(),request(v),'--author-'+roles[i])==(1,b'')
 assert run(a.baseline.resolve(),b''.join(locks))==(1,b'')
app,std,provider=[v[2] for v in parts]
up=mutate(provider,[(sec(provider,'.rodata')[4],'I',24)])
changed=parts[2][:2]+(up,);fresh=author(2,changed)
# Sort relocation rows in reverse order; site pairing is independent of table order.
r=sec(app,'.rela.text.app_data');reordered=bytearray(app);reordered[r[4]:r[4]+r[5]]=b''.join(app[r[4]+i:r[4]+i+24] for i in range(r[5]-24,-1,-24))
ordered=parts[0][:2]+(bytes(reordered),);rel=author(0,ordered)
runs=decodes=offsets=0;opset=set()
with tempfile.TemporaryDirectory() as td:
 exe=Path(td)/'app';base=None
 for records,pp,bias,same in [(locks,parts,59,True),([rel,*locks[1:]],[ordered,*parts[1:]],59,True),([*locks[:2],fresh],[*parts[:2],changed],60,False),(locks,parts,59,True)]:
  rc,img=run(tool,b''.join(records));assert rc==0
  if base is None:base=img
  assert (img==base)==same
  n,ops,nonzero=oracle(pp,img);decodes+=n;opset|=ops;offsets+=nonzero
  exe.write_bytes(img);exe.chmod(0o700)
  for x,y in ((0,0),(9,10),(255,1),(1000,1000),(65500,5)):
   assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535));runs+=1
  assert run(exe,struct.pack('<HH',65535,1))==(6,b'');assert run(exe,b'')==(1,b'');runs+=2
assert opset=={(t,kind) for t in (278,284,285,286,299) for kind in ('vector-load','vector-store')}|{(285,'signed-word')}
# Local Q, its shared high, and cross-object Q store; all mutations get fresh locks.
rr=sec(app,'.rela.text.app_data')[4];cc=sec(app,'.text.app_data')[4]
bad=[[(rr+24+8,'I',286)], # 128-bit slot labelled 64
     [(cc+4,'I',0x3d800129)], # Q store into RO
     [(cc+4,'I',0x3dc00529)], # initial immediate must be zero
     [(rr+24+16,'q',16)], # mismatch high/low
     [(rr+24,'Q',2)], # unaligned instruction
     [(rr+24,'Q',0)], # overlaps high
     [(cc+4,'I',0xf9400129),(rr+24+8,'I',286)], # GPR LDR x9 clobbers shared high
     [(rr+16,'q',32)]+[(rr+24*i+16,'q',32) for i in range(1,7)], # one-past
     [(rr+16,'q',1)]+[(rr+24*i+16,'q',1) for i in range(1,7)], # misaligned Q
     [(rr+16,'q',-16)]+[(rr+24*i+16,'q',-16) for i in range(1,7)]]
refusals=0
for ed in bad:
 v=parts[0][:2]+(mutate(app,ed),)
 assert run(tool,request(v),'--author-app')==(1,b''),ed
 assert run(tool,lock(0,v)+b''.join(locks[1:]))==(1,b''),ed;refusals+=2
rs=sec(std,'.rela.text.std_extra');rows=[struct.unpack_from('<QIIq',std,rs[4]+j) for j in range(0,rs[5],24)]
idx=len(rows)-1;assert rows[idx][1]==299 and rows[idx-1][1]==275
v=parts[1][:2]+(mutate(std,[(rs[4]+24*i+16,'q',16) for i in (idx-1,idx)]),)
new=author(1,v);assert run(tool,locks[0]+new+locks[2])==(1,b'');refusals+=1
assert run(tool,b''.join(locks[:2])+locks[2][:-len(provider)]+up)==(1,b'');refusals+=1
receipt={'schema':'cao-arm64-simd-address-v1','runtime':'QEMU-user','physical_hardware_verified':False,'path_empty':True,'native_runtime_checks':runs,'decoded_relocations':decodes,'nonzero_low_offsets':offsets,'accepted_widths_and_operations':sorted([list(x) for x in opset]),'reorder_byte_identical':True,'provider_upgrade_and_old_replay':True,'malformed_or_stale_refusals':refusals,'prior_refusals':4 if a.baseline else 0,'tool_sha256':sha(tool.read_bytes())}
a.receipt.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt))
