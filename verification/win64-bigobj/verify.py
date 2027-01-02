#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Genuine LLVM BigObj, full-width section indices and exact execution oracle."""
import argparse,gzip,hashlib,json,os,struct,subprocess as sp,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];here=repo/'verification/fixtures/win64-coff-provider';fixtures=Path(__file__).parent
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path,required=True);p.add_argument('--prior',type=Path);a=p.parse_args()
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve();dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
 for k in ('SystemRoot','WINDIR','TEMP','TMP'):
  if k in os.environ:env[k]=os.environ[k]
u32=lambda b,o:struct.unpack_from('<I',b,o)[0]
u16=lambda b,o:struct.unpack_from('<H',b,o)[0]
sha=lambda b:hashlib.sha256(b).hexdigest()
def mut(b,o,v,f='I'):
 b=bytearray(b);struct.pack_into('<'+f,b,o,v);return bytes(b)
def frame(*xs):return b'CMX1'+struct.pack('<I',len(xs))+b''.join(struct.pack('<I',len(x))+x for x in xs)
def obj(kind,data,align,rows,rels=()):
 symbols=bytearray();st=bytearray(4)
 for name,value,sec,typ in rows:
  if len(name)>8:
   field=struct.pack('<II',0,len(st));st+=name+b'\0'
  else:field=struct.pack('<8s',name)
  symbols+=field+struct.pack('<IhHBB',value,sec,typ,2,0)
 if len(st)==4:st+=b'\0'
 struct.pack_into('<I',st,0,len(st))
 if kind==b'.bss':size=data;raw=0;data=b'';assert not rels
 else:size=len(data);raw=60
 rel=b''.join(struct.pack('<IIH',*r) for r in rels);off=60+len(data)
 flags={b'.text':0x60000020,b'.data':0xc0000040,b'.bss':0xc0000080}[kind]
 return struct.pack('<HHIIIHH',0x8664,1,0,off+len(rel),len(rows),0,0)+struct.pack('<8sIIIIIIHHI',kind,0,0,size,raw,off if rel else 0,0,len(rels),0,flags|(align<<20))+data+rel+symbols+st
def app():
 code=bytearray(bytes.fromhex('4883ec38'));rels=[];rows=[(b'cao_pfn',0,1,0x20)]
 for sym in (b'a_tail',b'b_tail',b'high_fn'):
  if len(rows)>1:code+=bytes.fromhex('89442420')
  code+=b'\xe8'+bytes(4);rels.append((len(code)-4,len(rows),4));rows.append((sym,0,0,0x20))
  if len(rows)>2:code+=bytes.fromhex('03442420')
 for sym in (b'rw_tail',b'top_data'):
  code+=b'\x03\x05'+bytes(4);rels.append((len(code)-4,len(rows),4));rows.append((sym,0,0,0))
 code+=bytes.fromhex('4883c438c3')
 return obj(b'.text',code,1,rows,rels),len(code)
src=(here/'stdlib-small.cao').read_bytes();abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'compiler':'LLVM MC 19.1.7 x86_64-pc-windows-msvc','cases':[],'negative':[]}
with tempfile.TemporaryDirectory() as td:
 d=Path(td);runner=[]
 if not native:
  h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
 def run(exe,*args,data=b'',want=0,extra=None):
  with tempfile.TemporaryFile() as file:
   file.write(data);file.seek(0)
   r=sp.run([*runner,exe,*args],stdin=file,capture_output=True,env={**env,**(extra or {})},timeout=240)
  assert r.returncode==want,(str(exe),args,r.returncode,r.stderr[:300])
  if want==1:assert not r.stdout
  return r.stdout
 def tool(name,inp,want=0,extra=None):return run(dist/(name+'.exe'),data=inp,want=want,extra=extra)
 def build(packet):
  c=tool('cao-coff-multi-link',packet);assert c==tool('cao-coff-provider',packet)
  pe=tool('cao-coff-pe-link',c);assert pe==tool('cao-coff-build',packet);return c,pe
 def execute(pe,want):
  exe=d/'program.exe';exe.write_bytes(pe)
  assert run(exe,want=want,extra={'CAO_PE_ENFORCE_SECTIONS':'1'})==b''


 target=gzip.decompress((fixtures/'bigobj.obj.gz').read_bytes())
 n,so,ns=struct.unpack_from('<III',target,44)
 assert n==65538 and ns==131081
 ac,cs=app();packet=frame(ac,target)
 c,pe=build(packet);execute(pe,88)
 assert c[:4]==b'CWP2'
 rx,dl,mem=struct.unpack_from('<3I',c,8)
 assert dl==8 and mem==8 and c[24+rx:]==struct.pack('<II',7,9)
 # Stable name sort: highest sorts ahead of all numbered filler, then two tails.
 rw=((128+rx+4095)&~4095)-128
 highest=b'\x8b\x05'+struct.pack('<i',rw+4-cs-6)+bytes.fromhex('83c008c3')
 rel=u32(target,56+40*(n-1)+24)
 assert struct.unpack_from('<IIH',target,rel)==(2,ns-2,4)
 assert c[24+cs:24+rx]==highest+b''.join(struct.pack('<I',i) for i in range(1,n-7))+bytes.fromhex('b82a000000c3b80d000000c3')
 result['cases'].append({'sections':n,'object_bytes':len(target),'symbol_rows':ns,'PE_bytes':len(pe),'exit':88,'sha256':sha(pe),'object_sha256':sha(target)})
 # LLVM ordinary 16-bit section numbers use 1..0xfeff; the final
 # range 0xff00..0xffff is reserved. This covers the old signed cutoff.
 ordinary=gzip.decompress((fixtures/'ordinary-max.obj.gz').read_bytes())
 on=u16(ordinary,2);oso=u32(ordinary,8);ons=u32(ordinary,12)
 assert on==0xfeff and ons==130563
 oc,ope=build(frame(ac,ordinary));execute(ope,88)
 orx,odl,omem=struct.unpack_from('<3I',oc,8)
 orw=((128+orx+4095)&~4095)-128
 ohigh=b'\x8b\x05'+struct.pack('<i',orw+4-cs-6)+bytes.fromhex('83c008c3')
 assert odl==8 and omem==8 and oc[24+orx:]==struct.pack('<II',7,9)
 assert oc[24+cs:24+orx]==ohigh+b''.join(struct.pack('<I',i) for i in range(1,on-7))+bytes.fromhex('b82a000000c3b80d000000c3')
 result['ordinary_max']={'sections':on,'symbol_rows':ons,'object_bytes':len(ordinary),'PE_bytes':len(ope),'exit':88,'sha256':sha(ope),'object_sha256':sha(ordinary)}
 for label,bad in [('ordinary_reserved_section_count',mut(ordinary,2,0xff00,'H')),
                   ('ordinary_reserved_section_index',mut(ordinary,oso+(ons-1)*18+12,0xff00,'H'))]:
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
   tool(exe,frame(ac,bad),1)
  result['negative'].append(label)
 if a.prior:
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
   run(a.prior/(exe+'.exe'),data=frame(ac,ordinary),want=1)

 if a.prior:
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
   assert run(a.prior/(exe+'.exe'),data=packet,want=1)==b''
 def ar(*members):
  out=bytearray(b'!<arch>\n')
  for i,m in enumerate(members):
   head=(f'm{i}.obj/'.ljust(16)+'0'.ljust(12)+'0'.ljust(6)+'0'.ljust(6)+'644'.ljust(8)+str(len(m)).ljust(10)+'`\n').encode()
   assert len(head)==60;out.extend(head+m+(b'\n' if len(m)&1 else b''))
  return bytes(out)
 assert build(frame(ac,ar(target)))==(c,pe)
 # An indirect call through a DIR64 pointer to the highest-numbered
 # BigObj function. The function itself uses a high-row REL32.
 indirect=obj(b'.text',bytes.fromhex('4883ec28ff15000000004883c428c3'),1,
              [(b'cao_pfn',0,1,32),(b'ptr',0,0,0)],[(6,1,4)])
 pointer=obj(b'.data',bytes(8),4,[(b'ptr',0,1,0),(b'high_fn',0,0,32)],[(0,1,1)])
 rebased=b'CMX2'+frame(indirect,target,pointer)[4:]
 rc,rpe=build(rebased);assert rc[:4]==b'CWP3' and u32(rc,20)==1
 exe=d/'rebased.exe';exe.write_bytes(rpe)
 for base in (['preferred','alternate'] if not native else [None]):
  run(exe,want=17,extra={'CAO_PE_TEST_BASE':base,'CAO_PE_ENFORCE_SECTIONS':'1'} if base else {})
 result['cmx2_dir64_high_function']=True
 # Explicit -1/-2 section values must not alias real 65535/65534.
 # Add a BigObj FILE + auxiliary, an absolute primary, and weak alias.
 # These rows are inert in the main app; parsing must preserve its output.
 end=so+20*ns
 extras=struct.pack('<8sIiHBB',b'.file',0,-2,0,103,1)+b'bigobj-source.s'.ljust(20,b'\0')
 extras+=struct.pack('<8sIiHBB',b'scalar',17,-1,0,2,0)
 extras+=struct.pack('<8sIiHBB',b'weakfn',0,0,32,105,1)+struct.pack('<II12x',ns-1,3)
 special=mut(target[:end]+extras+target[end:],52,ns+5)
 assert build(frame(ac,special))==(c,pe)
 result['special_section_and_weak_rows_exact']=True
 result['archive_exact']=True
 aux={};i=0
 while i<ns:
  row=so+20*i;count=target[row+19];section=u32(target,row+12)
  if count and target[row+18]==3:aux[section]=row+20
  i+=count+1
 assert len(aux)==n
 # Convert two actual LLVM section definitions into an associative COMDAT
 # whose parent has a nonzero high half of its section number.
 b=bytearray(target)
 for section,selection,parent in ((65536,5,65538),(65538,2,65538)):
  h=56+40*(section-1);struct.pack_into('<I',b,h+36,u32(b,h+36)|0x1000)
  arw=aux[section];b[arw+14]=selection;struct.pack_into('<H',b,arw+12,parent&65535);struct.pack_into('<H',b,arw+16,parent>>16)
 assoc=bytes(b)
 assert build(frame(ac,assoc))==(c,pe)
 assert build(frame(ac,ar(assoc)))==(c,pe)
 result['association']={'child':65536,'root_section':65538,'archive_exact':True}
 for name,invalid in {'bad_guid':mut(target,12,0),'bad_version':mut(target,4,3,'H'),
   'wrong_machine':mut(target,6,0x14c,'H'),'metadata':mut(target,40,1),
   'impossible_count':mut(target,44,0x7fffffff),'bad_sym_count':mut(target,52,0xffffffff),
   'bad_sym_pointer':mut(target,48,55),'truncated':target[:-1],
   'bigobj_reloc_aux_row':mut(target,rel+4,ns-6),
   'bigobj_reloc_oob':mut(target,rel+4,ns),
   'invalid_negative_section':mut(target,so+(ns-1)*20+12,0xfffffffd),
   'out_of_range_section':mut(target,so+(ns-1)*20+12,n+1),
   'bad_high_aux_index':mut(target,aux[n]+16,2,'H'),
   'bad_aux_padding':mut(target,aux[n]+18,1,'H'),
   'bad_associative_parent':mut(assoc,aux[65536]+16,2,'H'),
   'bad_associative_cycle':mut(assoc,aux[65538]+14,5,'B')}.items():
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
   tool(exe,frame(ac,invalid),1)
  tool('cao-coff-multi-link',frame(ac,ar(invalid)),1)
  result['negative'].append(name)
 if not native:
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
   tool(exe,packet,1,{'CAO_PE_ALLOC_FAIL_EXACT':str(131072*120)})
  result['negative'].append('section_span_allocation_failure')
 # Native declared-object workspace and caolib explicit fixed CMX1.
 code,cs=app();xs=[code,target];packet=frame(*xs);c,pe=build(packet)
 req=b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+packet
 lock=tool('cao-coff-lock-author',req);locked=tool('cao-coff-build-stdlib',lock);execute(locked,88)
 aa=d/'abi';aa.write_bytes(abi);of=d/'packet';of.write_bytes(packet)
 reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True);(pkg/'objects').mkdir()
 lic=(repo/'LICENSE').read_bytes();(pkg/'LICENSE').write_bytes(lic);(pkg/'fragments/main.cao').write_bytes(src)
 base=f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(src)}\n'
 records=''
 for i,b in enumerate(xs):
  name=f'part{i}';(pkg/'objects'/(name+'.obj')).write_bytes(b);records+=f'file\tobject\t{name}\t{sha(b)}\n'
 (pkg/'cao.package').write_text(base+records,newline='\n')
 (reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n',newline='\n')
 ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
 dep=d/'dep';lk=d/'lock';xx=d/'managed.exe';managed=dist/'cao-workspace-build.exe'
 run(managed,'--fresh-managed',reg,ws,aa,dep,lk,xx);assert lk.read_bytes()==lock and xx.read_bytes()==locked;execute(xx.read_bytes(),88)
 for mode in ('reviewed-managed','replay'):
  out=d/(mode+'.exe');run(managed,'--'+mode,*((reg,ws,aa,dep,lk,out) if mode=='reviewed-managed' else (lk,out)))
  assert out.read_bytes()==locked;execute(out.read_bytes(),88)
 (pkg/'cao.package').write_text(base,newline='\n')
 caolib=repo/('win64/caolib.exe' if native else 'linux-x64/caolib');cd=d/'caolib.dep'
 r=sp.run([caolib,'deps-lock',reg,ws,cd],env=env,capture_output=True,timeout=180);assert r.returncode==0,r.stderr
 for mode in ('author','locked'):
  out=d/('caolib-'+mode+'.exe');args=(aa,of) if mode=='author' else (lk,)
  r=sp.run([caolib,'deps-exe',reg,ws,cd,sdk,out,'--win64-'+mode,*args,*([] if native else ['--runner',runner[0]])],env=env,capture_output=True,timeout=180)
  assert r.returncode==0,(mode,r.stderr);assert out.read_bytes()==locked;execute(out.read_bytes(),88)
 result['managed']={'sections':n,'objects':len(xs),'lock_bytes':len(lock),'image_bytes':len(locked),'exact_author_review_replay_caolib':True,'exit':88}
 tool('cao-coff-build-stdlib',mut(lock,len(lock)-9,lock[-9]^1,'B'),1);result['negative'].append('lock_tamper')
result['prior_checked']=a.prior is not None
a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
