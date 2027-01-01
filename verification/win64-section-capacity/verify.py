#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Many independent ordinary LLVM COFF sections; exact byte and execution oracle."""
import argparse,hashlib,json,os,struct,subprocess as sp,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];here=repo/'verification/fixtures/win64-coff-provider';fixtures=Path(__file__).parent/'objects'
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
def app(double=False,rw=False):
 code=bytearray(bytes.fromhex('4883ec38e800000000'));rels=[(5,1,4)]
 rows=[(b'cao_pfn',0,1,0x20),(b'a_tail',0,0,0x20)]
 if double:
  code+=bytes.fromhex('89442420e80000000003442420');rels.append((14,2,4));rows.append((b'b_tail',0,0,0x20))
 if rw:
  code+=b'\x03\x05'+bytes(4);rels.append((len(code)-4,len(rows),4));rows.append((b'rw_tail',0,0,0))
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

 for n in (15,16,17,1025,4097,32767):
  target=(fixtures/f'sections-{n}.obj').read_bytes()
  assert u16(target,2)==n
  ac,cs=app(rw=True);packet=frame(ac,target)
  c,pe=build(packet);execute(pe,49)
  assert c[:4]==b'CWP2'
  rx,dl,mem=struct.unpack_from('<3I',c,8)
  assert dl==4 and mem==4 and c[24+rx:]==struct.pack('<I',7)
  # All filler sections sort ahead of the live tail (not input order).
  # Actual app occupies cs bytes, followed by n-5 distinct four-byte tags then mov eax,42;ret.
  assert c[24+cs:24+rx]==b''.join(struct.pack('<I',i) for i in range(1,n-4))+bytes.fromhex('b82a000000c3')
  if a.prior and n<=17:
   valid=n<=16
   assert run(a.prior/'cao-coff-multi-link.exe',data=packet,want=0 if valid else 1)==(c if valid else b'')
   if valid:assert run(a.prior/'cao-coff-build.exe',data=packet)==pe
  result['cases'].append({'sections':n,'object_bytes':len(target),'symbol_rows':u32(target,12),'PE_bytes':len(pe),'exit':49,'sha256':sha(pe)})
 # Reverse physical raw spans but keep each section contribution unchanged.
 target=(fixtures/'sections-4097.obj').read_bytes()
 ac,cs=app(rw=True);packet=frame(ac,target);c,pe=build(packet)
 b=bytearray(target);pointers=[u32(b,20+40*i+20) for i in range(3,4097-2)]
 for i,r in enumerate(reversed(pointers),3):
  struct.pack_into('<I',b,20+40*i+20,r);b[r:r+4]=target[pointers[i-3]:pointers[i-3]+4]
 assert build(frame(ac,bytes(b)))==(c,pe)
 result['reversed_raw_spans_exact']=True
 h=20+40*(4097-1);so=u32(target,8);ns=u32(target,12)
 for name,b in {'raw_overlap':mut(target,h+20,pointers[-1]),
                'bad_section_count':mut(target,2,32768,'H'),
                'negative_section_index':mut(target,so+(ns-1)*18+12,0xfffd,'H'),
                'truncated':target[:-1],'appended':target+b'x'}.items():
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):tool(exe,frame(ac,b),1)
  result['negative'].append(name)
 # Turn LLVM's existing section auxiliary records into a long ordinary
 # associative chain, with a high-numbered non-associative root.
 n=u16(target,2);b=bytearray(target);aux={}
 i=0
 while i<ns:
  row=so+18*i;count=b[row+17];section=u16(b,row+12)
  if count and b[row+16]==3:aux[section]=row+18
  i+=count+1
 assert len(aux)==n
 for section in range(4,n):
  header=20+40*(section-1)
  struct.pack_into('<I',b,header+36,u32(b,header+36)|0x1000)
  arow=aux[section]
  b[arow+14]=2 if section==n-1 else 5
  struct.pack_into('<H',b,arow+12,section if section==n-1 else section+1)
 assoc=bytes(b);assert build(frame(ac,assoc))==(c,pe)
 # Both archive preflight scratch reuse and ownership transfer to link cohort.
 def ar(*members):
  out=bytearray(b'!<arch>\n')
  for i,m in enumerate(members):
   head=(f'm{i}.obj/'.ljust(16)+'0'.ljust(12)+'0'.ljust(6)+'0'.ljust(6)+'644'.ljust(8)+str(len(m)).ljust(10)+'`\n').encode()
   assert len(head)==60;out.extend(head+m+(b'\n' if len(m)&1 else b''))
  return bytes(out)
 assert build(frame(ac,ar(assoc)))==(c,pe)
 result['association']={'chain':n-5,'root_section':n-1,'archive_exact':True}
 for name,bad in {'high_parent_cycle':mut(assoc,aux[n-2]+12,n-3,'H'),
                  'high_parent_out_of_range':mut(assoc,aux[n-2]+12,n+1,'H'),
                  'missing_high_root':mut(assoc,aux[n-1]+14,5,'B'),
                  'duplicate_section_aux':mut(target[:so+ns*18]+target[aux[n]-18:aux[n]+18]+target[so+ns*18:],12,ns+2),
                  'empty_section_pointer_interior':mut(target,20+20,pointers[0]+1),
                  'bad_high_aux_length':mut(target,aux[n]+0,999)}.items():
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):tool(exe,frame(ac,bad),1)
  result['negative'].append(name)
 if not native:
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
   tool(exe,packet,1,{'CAO_PE_ALLOC_FAIL_EXACT':str(8192*168)})
  result['negative'].append('section_span_allocation_failure')
 # Native declared-object workspace and caolib explicit fixed CMX1.
 code,cs=app(rw=True);xs=[code,target];packet=frame(*xs);c,pe=build(packet)
 req=b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+packet
 lock=tool('cao-coff-lock-author',req);locked=tool('cao-coff-build-stdlib',lock);execute(locked,49)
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
 run(managed,'--fresh-managed',reg,ws,aa,dep,lk,xx);assert lk.read_bytes()==lock and xx.read_bytes()==locked;execute(xx.read_bytes(),49)
 for mode in ('reviewed-managed','replay'):
  out=d/(mode+'.exe');run(managed,'--'+mode,*((reg,ws,aa,dep,lk,out) if mode=='reviewed-managed' else (lk,out)))
  assert out.read_bytes()==locked;execute(out.read_bytes(),49)
 (pkg/'cao.package').write_text(base,newline='\n')
 caolib=repo/('win64/caolib.exe' if native else 'linux-x64/caolib');cd=d/'caolib.dep'
 r=sp.run([caolib,'deps-lock',reg,ws,cd],env=env,capture_output=True,timeout=180);assert r.returncode==0,r.stderr
 for mode in ('author','locked'):
  out=d/('caolib-'+mode+'.exe');args=(aa,of) if mode=='author' else (lk,)
  r=sp.run([caolib,'deps-exe',reg,ws,cd,sdk,out,'--win64-'+mode,*args,*([] if native else ['--runner',runner[0]])],env=env,capture_output=True,timeout=180)
  assert r.returncode==0,(mode,r.stderr);assert out.read_bytes()==locked;execute(out.read_bytes(),49)
 result['managed']={'sections':4097,'objects':len(xs),'lock_bytes':len(lock),'image_bytes':len(locked),'exact_author_review_replay_caolib':True,'exit':49}
 tool('cao-coff-build-stdlib',mut(lock,len(lock)-9,lock[-9]^1,'B'),1);result['negative'].append('lock_tamper')
result['prior_checked']=a.prior is not None
a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
