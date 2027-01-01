#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent multi-object DIR64 count, page encoding and real ABI oracle."""
import argparse,hashlib,json,os,struct,subprocess as sp,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];here=repo/'verification/fixtures/win64-coff-provider'
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path,required=True);p.add_argument('--prior',type=Path);a=p.parse_args()
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve();dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
 for k in ('SystemRoot','WINDIR','TEMP','TMP'):
  if k in os.environ:env[k]=os.environ[k]
up=lambda n,a:(n+a-1)&-a
u32=lambda b,o:struct.unpack_from('<I',b,o)[0]
u64=lambda b,o:struct.unpack_from('<Q',b,o)[0]
sha=lambda b:hashlib.sha256(b).hexdigest()
def mut(b,o,v,f='I'):
 b=bytearray(b);struct.pack_into('<'+f,b,o,v);return bytes(b)
def obj(kind,data,align,rows,rels=()):
 assert len(rels)<=65535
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
 flags={b'.text':0x60000020,b'.rdata':0x40000040,b'.data':0xc0000040,b'.bss':0xc0000080}[kind]
 return struct.pack('<HHIIIHH',0x8664,1,0,off+len(rel),len(rows),0,0)+struct.pack('<8sIIIIIIHHI',kind,0,0,size,raw,off if rel else 0,0,len(rels),0,flags|(align<<20))+data+rel+symbols+st
def frame(*xs):return b'CMX2'+struct.pack('<I',len(xs))+b''.join(struct.pack('<I',len(x))+x for x in xs)
def imp():
 b=b'abs\0msvcrt.dll\0';return struct.pack('<HHHHIIHH',0,0xffff,0,0x8664,0,len(b),0,4)+b
def fixture(n,stride,combined=False,bss=0):
 # RW contribution comes before RX in input. Actual image claims must be sorted.
 nr=min(n-2,65535);nw=n-nr;assert 1<=nr<=65535 and 1<=nw<=65535
 if stride==8:assert n>=3
 def pointers(k,kind,name,last):
  raw=bytearray((k-1)*stride+8)
  if last:struct.pack_into('<Q',raw,(k-1)*stride,4)
  return obj(kind,raw,4,[(name,(k-1)*stride if last else 0,1,0),(b'values',0,0,0)],
             [(i*stride,1,1) for i in range(k)])
 ro=pointers(nr,b'.rdata',b'firstptr',False);rw=pointers(nw,b'.data',b'lastptr',True)
 code=bytearray(bytes.fromhex('4883ec28488b05000000008b08488b0500000000030889c8'))
 rel=[(7,1,4),(16,2,4)]
 rows=[(b'cao_pfn',0,1,0x20),(b'firstptr',0,0,0),(b'lastptr',0,0,0)]
 if combined:
  code+=b'\xe8'+bytes(4);rel.append((len(code)-4,3,4));rows.append((b'abs',0,0,0x20))
 code+=bytes.fromhex('4883c428c3')
 app=obj(b'.text',code,1,rows,rel);values=obj(b'.rdata',struct.pack('<II',19,23),3,[(b'values',0,1,0)])
 xs=[rw,app,ro,values]
 if combined:xs.append(imp())
 if bss:xs.append(obj(b'.bss',bss,4,[(b'virtual',0,1,0)]))
 return xs,len(code),nr,nw
def claims(c,code,nr,nw,stride,combined):
 rx,dl,mem,words=struct.unpack_from('<IIII',c,8);off=24+rx+dl
 if combined:
  n,i=struct.unpack_from('<II',c,off);assert i==1 and words==2+n+16;at=off+8
 else:n=words;at=off
 assert n==nr+nw and len(c)==off+4*words
 ro=up(code,8);rw=0x2000+up(rx+128,4096);target=0x2080+up(ro+(nr-1)*stride+8,4)
 expected=[0x2080+ro+i*stride for i in range(nr)]+[rw+i*stride for i in range(nw)]
 actual=list(struct.unpack_from('<'+'I'*n,c,at));assert actual==expected
 for i,v in enumerate(actual):
  v_off=24+v-0x2080 if v<rw else 24+rx+v-rw
  assert u64(c,v_off)==0x400000+target+(4 if i==n-1 else 0)
 return actual,rw,at
def decode(pe,expected):
 secs=[struct.unpack_from('<8sIIIIIIHHI',pe,0x188+40*i) for i in range(struct.unpack_from('<H',pe,0x86)[0])]
 sec=secs[-1];assert sec[0]==b'.reloc\0\0'
 rl=u32(pe,0x134);assert (u32(pe,0x130),rl)==(sec[2],sec[1])
 assert sec[3]==up(rl,512) and len(pe)==sec[4]+sec[3]
 data=pe[sec[4]:sec[4]+rl];assert pe[sec[4]+rl:]==bytes(sec[3]-rl)
 # Independently derive the precise byte oracle, including per-page padding.
 oracle=bytearray();start=0;pages=0
 while start<len(expected):
  page=expected[start]&~4095;end=start+1
  while end<len(expected) and expected[end]&~4095==page:end+=1
  items=[0xa000|(v&4095) for v in expected[start:end]]
  if len(items)%2:items.append(0)
  oracle+=struct.pack('<II',page,8+2*len(items))+struct.pack('<'+'H'*len(items),*items)
  start=end;pages+=1
 assert data==oracle and u32(pe,0xd0)==sec[2]+up(rl,4096)
 return rl,pages
src=(here/'stdlib-small.cao').read_bytes();abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'cases':[],'negative':[]}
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
 def execute(pe,want=42):
  x=d/'program.exe';x.write_bytes(pe)
  for base in (None,) if native else ('preferred','alternate'):
   assert run(x,want=want,extra={'CAO_PE_ENFORCE_SECTIONS':'1',**({'CAO_PE_TEST_BASE':base} if base else {})})==b''
 for n,stride,combined in ((255,8,False),(256,8,False),(257,8,False),(1025,4096,False),(65537,8,False),(4097,4096,False),(1025,4096,True),(65537,8,True),(131070,8,True)):
  xs,code,nr,nw=fixture(n,stride,combined);packet=frame(*xs)
  c,pe=build(packet);assert c[:4]==(b'CWP5' if combined else b'CWP3')
  sites,rw,at=claims(c,code,nr,nw,stride,combined);rl,pages=decode(pe,sites);execute(pe)
  if a.prior and n<=257 and not combined:
   valid=n<=256
   assert run(a.prior/'cao-coff-multi-link.exe',data=packet,want=0 if valid else 1)==(c if valid else b'')
   if valid:assert run(a.prior/'cao-coff-build.exe',data=packet)==pe
  result['cases'].append({'sites':n,'per_section':[nr,nw],'stride':stride,'combined':combined,'packet_bytes':len(packet),'carrier_bytes':len(c),'pe_bytes':len(pe),'size_of_image':u32(pe,0xd0),'pages':pages,'directory_bytes':rl,'exit':42,'sha256':sha(pe),'writer_reallocated':len(pe)-0x880>len(c)-24+4096})
 # Multi-page directory must constrain the signed image boundary, not merely one page.
 xs,code,nr,nw=fixture(1025,4096,False);packet=frame(*xs);c,pe=build(packet)
 sites,rw,at=claims(c,code,nr,nw,4096,False);rl,pages=decode(pe,sites)
 limit=0x7ffff000-rw-up(rl,4096);dl=u32(c,12)
 padded=mut(c,16,limit);edge=tool('cao-coff-pe-link',padded);assert u32(edge,0xd0)==0x7ffff000
 tool('cao-coff-pe-link',mut(c,16,limit+1),1)
 # Independently try producer at exactly the same virtual extent; no BSS bytes are emitted.
 for delta in (0,1):
  xx,_,_,_=fixture(1025,4096,False,limit-up(dl,8)+delta)
  if not delta:
   bc,bp=build(frame(*xx));assert u32(bp,0xd0)==0x7ffff000 and bc==padded
  else:
   for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):tool(exe,frame(*xx),1)
 result['signed_boundary']={'reloc_bytes':rl,'pages_reserved':up(rl,4096)//4096,'size_of_image':0x7ffff000,'one_byte_over_refused':True,'layout_only':True}
 # A mutated carrier cannot introduce overlapping, duplicate, unsorted or invalid sites.
 for name,b in {'duplicate':mut(c,at+4,sites[0]),'overlap':mut(c,at+4,sites[0]+4),
                'unsorted':mut(c,at+4,sites[0]-8),'outside':mut(c,at,0x1000),
                'bad_target':mut(c,24+sites[0]-0x2080,0,'Q'),
                'truncated':c[:-1],'appended':c+b'x','count_overflow':mut(c,20,0xffffffff)}.items():
  tool('cao-coff-pe-link',b,1);result['negative'].append(name)
 if not native:
  # Exact count-vector and expanded-output allocation failures are clean refusals.
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
   tool(exe,packet,1,{'CAO_PE_ALLOC_FAIL_EXACT':str(4*1025)})
  for exe,b in (('cao-coff-pe-link',c),('cao-coff-build',packet)):
   tool(exe,b,1,{'CAO_PE_ALLOC_FAIL_EXACT':str(len(pe)-0x880)})
  result['negative']+=['site_vector_allocation','expanded_output_allocation']
 # Wide combined carrier and actual native manifest-selected objects.
 xs,code,nr,nw=fixture(1025,4096,True);packet=frame(*xs);c,pe=build(packet)
 off=24+u32(c,8)+u32(c,12)
 for name,b in {'combined_count_wrap':mut(c,off,0xffffffff),'combined_import_count':mut(c,off+4,7),'combined_word_count':mut(c,20,0xffffffff)}.items():
  tool('cao-coff-pe-link',b,1);result['negative'].append(name)
 req=b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+packet
 lock=tool('cao-coff-lock-author',req);locked=tool('cao-coff-build-stdlib',lock);execute(locked)
 aa=d/'abi';aa.write_bytes(abi);of=d/'packet';of.write_bytes(packet)
 reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True);(pkg/'objects').mkdir()
 lic=(repo/'LICENSE').read_bytes();(pkg/'LICENSE').write_bytes(lic);(pkg/'fragments/main.cao').write_bytes(src)
 base=f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(src)}\n'
 records=''
 for i,b in enumerate(xs):
  key=f'part{i}';(pkg/'objects'/(key+'.obj')).write_bytes(b);records+=f'file\tobject\t{key}\t{sha(b)}\n'
 (pkg/'cao.package').write_text(base+records,newline='\n')
 (reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n',newline='\n')
 ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nimage\taslr\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
 dep=d/'dep';lk=d/'lock';xx=d/'managed.exe';managed=dist/'cao-workspace-build.exe'
 run(managed,'--fresh-managed',reg,ws,aa,dep,lk,xx);assert lk.read_bytes()==lock and xx.read_bytes()==locked;execute(xx.read_bytes())
 for mode in ('reviewed-managed','replay'):
  out=d/(mode+'.exe');run(managed,'--'+mode,*((reg,ws,aa,dep,lk,out) if mode=='reviewed-managed' else (lk,out)))
  assert out.read_bytes()==locked;execute(out.read_bytes())
 # Zig's explicit CMX2 input path uses an ordinary workspace and independently signed source lock.
 (pkg/'cao.package').write_text(base,newline='\n');ws.write_text(ws.read_text().replace('image\taslr\n',''),newline='\n')
 caolib=repo/('win64/caolib.exe' if native else 'linux-x64/caolib');cd=d/'caolib.dep'
 r=sp.run([caolib,'deps-lock',reg,ws,cd],env=env,capture_output=True,timeout=180);assert r.returncode==0,r.stderr
 for mode in ('author','locked'):
  out=d/('caolib-'+mode+'.exe');args=(aa,of) if mode=='author' else (lk,)
  r=sp.run([caolib,'deps-exe',reg,ws,cd,sdk,out,'--win64-'+mode,*args,*([] if native else ['--runner',runner[0]])],env=env,capture_output=True,timeout=180)
  assert r.returncode==0,(mode,r.stderr);assert out.read_bytes()==locked;execute(out.read_bytes())
 result['managed']={'sites':1025,'objects':len(xs),'lock_bytes':len(lock),'image_bytes':len(locked),'exact_author_review_replay_caolib':True,'exit':42}
 tool('cao-coff-build-stdlib',mut(lock,len(lock)-9,lock[-9]^1,'B'),1);result['negative'].append('lock_tamper')
result['prior_checked']=a.prior is not None
a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
