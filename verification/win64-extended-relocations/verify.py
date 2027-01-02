#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Ordinary AMD64 COFF overflow tables, direct/CMX2 and native build routes."""
import argparse,hashlib,json,os,struct,subprocess as sp,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent;repo=here.parents[1]
fixtures=repo/'verification/fixtures/win64-coff-provider'
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path,required=True);p.add_argument('--prior',type=Path);p.add_argument('--llvm',type=Path);a=p.parse_args()
assert __debug__
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve()
dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
 for k in ('SystemRoot','WINDIR','TEMP','TMP'):
  if k in os.environ:env[k]=os.environ[k]
sha=lambda b:hashlib.sha256(b).hexdigest()
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
src=(fixtures/'stdlib-small.cao').read_bytes()
def u32(b,o):return struct.unpack_from('<I',b,o)[0]
def u16(b,o):return struct.unpack_from('<H',b,o)[0]
def row(name,val,sec,typ=0,cls=2,aux=0):
 return struct.pack('<8sIhHBB',name,val,sec,typ,cls,aux)
def build(sections,rows,force_ordinary=False):
 base=20+40*len(sections);raw=bytearray();rel=bytearray();headers=[]
 pos=base+sum(len(s[1]) for s in sections)
 for name,data,rels,flags in sections:
  n=len(rels);overflow=n>=65535 and not force_ordinary
  rec=(struct.pack('<IIH',n+1,0,0) if overflow else b'')+b''.join(struct.pack('<IIH',*r) for r in rels)
  headers.append(struct.pack('<8sIIIIIIHHI',name,0,0,len(data),base+len(raw),pos+len(rel) if n else 0,0,min(n,65535),0,flags|(0x01000000 if overflow else 0)))
  raw+=data;rel+=rec
 return struct.pack('<HHIIIHH',0x8664,len(sections),0,pos+len(rel),len(rows),0,0)+b''.join(headers)+raw+rel+b''.join(rows)+b'\x05\0\0\0\0'
def meta(name,sec,size,count):
 return [row(name,0,sec,cls=3,aux=1),struct.pack('<IHHIhB3x',size,min(count,65535),0,0,sec,0)]
def raw_fixture(n,ordinary=False):
 code=bytes.fromhex('8d0411')+bytes.fromhex('448b0500000000')*n+bytes.fromhex('4401c0c3')
 rels=[(6+7*i,1,4) for i in range(n)]
 obj=build([(b'.text',code,rels,0x60100020),(b'.rdata',struct.pack('<I',13),[],0x40100040)],
     [row(b'cao_pfn',0,1,32),row(b'constant',0,2,cls=3),*meta(b'.text',1,len(code),n)],ordinary)
 expect=bytearray(code)
 for off,_,_ in rels:struct.pack_into('<i',expect,off,len(code)-off-4)
 expect+=struct.pack('<I',13)
 return obj,b'CWP1'+struct.pack('<II',0,len(expect))+expect
def raw_rw_fixture(n):
 code=bytes.fromhex('8d0411488d0d000000004863118b4c110401c8c3')
 data=struct.pack('<I',13)+bytes(4*n)
 return build([(b'.text',code,[(6,1,4)],0x60100020),(b'.data',data,[(4+4*i,2,4) for i in range(n)],0xc0300040)],
       [row(b'cao_pfn',0,1,32),row(b'last',4*n,2,cls=3),row(b'constant',0,2,cls=3),*meta(b'.data',2,len(data),n)])
def frame(*objs,aslr=False):
 return (b'CMX2' if aslr else b'CMX1')+struct.pack('<I',len(objs))+b''.join(struct.pack('<I',len(x))+x for x in objs)
def archive(*members):
 b=bytearray(b'!<arch>\n')
 for i,obj in enumerate(members):
  b+=f'm{i:05d}.obj/'.encode().ljust(16)+b'0'.ljust(12)+b'0'.ljust(6)+b'0'.ljust(6)+b'100644'.ljust(8)+str(len(obj)).encode().ljust(10)+b'`\n'+obj
  if len(obj)%2:b+=b'\n'
 return bytes(b)
def dir_fixture(n):
 # The provider reads the final relocated pointer from one actual data
 # section, then uses the pointed-to value; all sites must appear in DIR64.
 entry=build([(b'.text',bytes.fromhex('8d0411488b0d000000000301c3'),[(6,1,4)],0x60100020)],
             [row(b'cao_pfn',0,1,32),row(b'last',0,0)])
 data=build([(b'.data',bytes(8*n),[(8*i,1,1) for i in range(n)],0xc0400040)],
            [row(b'last',8*(n-1),1),row(b'constant',0,0),*meta(b'.data',1,8*n,n)])
 const=build([(b'.rdata',struct.pack('<I',13),[],0x40300040)],[row(b'constant',0,1)])
 return entry,data,const
def patch(b,off,fmt,val):
 q=bytearray(b);struct.pack_into('<'+fmt,q,off,val);return bytes(q)
def emitter(raw):
 # Same seven existing tokens; the old native emitter's literal bytes
 # are not copied as a new host tool. Independent exact encoding.
 out=bytearray();prev=0;cache={}
 for b in raw:
  k=(b-prev+128)%256-128
  if k not in cache:
   q,r=divmod(abs(k),16);t,u=divmod(r,10)
   o=('曹草','曹·','草·') if k>=0 else ('操草','操·','草艹')
   cache[k]=(o[0]*q+o[1]*t+o[2]*u+'·艹\n').encode()
  out+=cache[k];prev=b
 return bytes(out)
with tempfile.TemporaryDirectory(prefix='cao-reloc-overflow-') as tmp:
 d=Path(tmp);runner=[]
 if not native:
  h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',fixtures/'pe-abi-harness.c','-o',h],check=True);runner=[h]
 def run(exe,*args,data=b'',want=0,win=True,e=None):
  r=sp.run([*(runner if win else []),exe,*args],input=data,capture_output=True,env=e or env,timeout=180)
  assert r.returncode==want,(exe,args,r.returncode,r.stderr[:500])
  if want==1:assert not r.stdout
  return r.stdout
 def tool(name,data):return run(dist/name,data=data)
 def execute(pe,want=55,aslr=False):
  path=d/'execution.exe';path.write_bytes(pe)
  for base in (['preferred','alternate'] if aslr and not native else [None]):
   run(path,want=want,e=env if base is None else {**env,'CAO_PE_TEST_BASE':base})
 def request(packet):return b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+packet
 rows=[];neg=0;old=a.prior
 spare=build([(b'.rdata',b'\x00',[],0x40100040)],[row(b'spare',0,1)])
 for n in (65534,65535,65536,65537):
  raw,carrier=raw_fixture(n);assert tool('cao-coff-provider.exe',raw)==carrier
  image=tool('cao-coff-build.exe',raw);assert image==tool('cao-coff-pe-link.exe',carrier);execute(image)
  cmx=frame(raw,spare);ci=tool('cao-coff-build.exe',cmx);assert tool('cao-coff-multi-link.exe',cmx)==tool('cao-coff-provider.exe',cmx);execute(ci)
  if old:
   if n<65535:assert run(old/'cao-coff-provider.exe',data=raw)==carrier
   else:run(old/'cao-coff-provider.exe',data=raw,want=1);run(old/'cao-coff-multi-link.exe',data=cmx,want=1)
  rows.append({'rel32_count':n,'raw_bytes':len(raw),'raw_sha256':sha(raw),'carrier_sha256':sha(carrier),'direct_sha256':sha(image),'cmx_sha256':sha(ci),'exit':55,'overflow_flag':bool(u32(raw,56)&0x01000000)})
 # Ordinary non-sentinel U16 maximum remains supported byte-for-byte.
 raw,carrier=raw_fixture(65535,True);assert tool('cao-coff-provider.exe',raw)==carrier;execute(tool('cao-coff-build.exe',raw))
 if old:assert run(old/'cao-coff-provider.exe',data=raw)==carrier
 raw,carrier=raw_fixture(65537);rel=u32(raw,44);sym=u32(raw,8)
 defects=[patch(raw,52,'H',65534),patch(raw,56,'I',u32(raw,56)&~0x01000000),
  patch(raw,rel,'I',65535),patch(raw,rel,'I',0xffffffff),patch(raw,rel,'I',65537),
  patch(raw,rel+4,'I',1),patch(raw,rel+8,'H',4),patch(raw,44,'I',sym-5),
  patch(raw,44,'I',u32(raw,40)),patch(raw,sym+3*18+4,'H',65534),
  patch(raw,rel+10*65537+4,'I',0xffffffff),patch(raw,rel+10*65537,'I',0),raw[:-1]]
 for broken in defects:
  for name,packet in [('cao-coff-provider.exe',broken),('cao-coff-build.exe',broken),('cao-coff-multi-link.exe',frame(broken,spare))]:
   run(dist/name,data=packet,want=1);neg+=1
 n=65537;rwobj=raw_rw_fixture(n);rwc=tool('cao-coff-provider.exe',rwobj)
 assert rwc[:4]==b'CWP2' and u32(rwc,12)==4*(n+1)
 # All data relocations must encode the exact negative delta back to
 # the constant; the final one is read by the actual code.
 rx=u32(rwc,8);assert u32(rwc,24+rx)==13
 assert list(struct.unpack_from('<'+'i'*n,rwc,28+rx))==[-8-4*i for i in range(n)]
 rwpe=tool('cao-coff-build.exe',rwobj);assert rwpe==tool('cao-coff-pe-link.exe',rwc);execute(rwpe)
 if old:run(old/'cao-coff-provider.exe',data=rwobj,want=1)
 entry,data,const=dir_fixture(n);packet=frame(entry,data,const,aslr=True)
 c=tool('cao-coff-multi-link.exe',packet);assert c[:4]==b'CWP3' and u32(c,20)==n
 pe=tool('cao-coff-build.exe',packet);assert pe==tool('cao-coff-pe-link.exe',c);execute(pe,aslr=True)
 rx,dl=struct.unpack_from('<II',c,8);rw=0x2000+((rx+128+4095)&~4095)
 sites=list(struct.unpack_from('<'+'I'*n,c,24+rx+dl));assert sites==[rw+8*i for i in range(n)]
 values=struct.unpack_from('<'+'Q'*n,c,24+rx);assert len(set(values))==1 and values[0]>=0x402080
 # Independently construct the complete base-relocation table, including
 # the final page pad, and compare all emitted bytes.
 oracle=bytearray()
 for at in range(0,n,512):
  page=sites[at]&~4095;items=[0xa000|(v&4095) for v in sites[at:at+512]]
  if len(items)%2:items.append(0)
  oracle+=struct.pack('<II',page,8+2*len(items))+struct.pack('<'+'H'*len(items),*items)
 sc=u16(pe,0x86);last=0x188+40*(sc-1);assert pe[last:last+8]==b'.reloc\0\0'
 pr=u32(pe,last+20);assert u32(pe,0x134)==len(oracle) and pe[pr:pr+len(oracle)]==oracle
 arc=frame(entry,archive(data,const),aslr=True);assert tool('cao-coff-multi-link.exe',arc)==c;execute(tool('cao-coff-build.exe',arc),aslr=True)
 if old:run(old/'cao-coff-multi-link.exe',data=packet,want=1)
 dr=u32(data,44)
 for bad in (patch(data,dr+4,'I',1),patch(data,dr+10*n+4,'I',0xffffffff),patch(data,dr+10*n,'I',0),patch(data,dr,'I',0xffffffff)):
  for pack in (frame(entry,bad,const,aslr=True),frame(entry,archive(bad,const),aslr=True)):
   run(dist/'cao-coff-multi-link.exe',data=pack,want=1);neg+=1
 # Exact public managed and caolib paths on raw extended object.
 source=d/'source.cao';source.write_bytes(src);aa=d/'abi';aa.write_bytes(abi);oo=d/'obj';oo.write_bytes(raw)
 lock=d/'lock';app=d/'app.exe';lockbytes=tool('cao-coff-lock-author.exe',request(raw));expected=tool('cao-coff-build-stdlib.exe',lockbytes)
 run(dist/'cao-coff-workspace.exe','--fresh',source,aa,oo,lock,app)
 assert lock.read_bytes()==lockbytes and app.read_bytes()==expected;execute(expected,32)
 reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True)
 lic=(repo/'LICENSE').read_bytes();(pkg/'LICENSE').write_bytes(lic);(pkg/'fragments/main.cao').write_bytes(src)
 (pkg/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(src)}\n')
 (reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n')
 ws=d/'ws';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n')
 dep=d/'deps';lk=d/'lock2';app2=d/'app2.exe'
 run(dist/'cao-workspace-build.exe','--fresh',reg,ws,aa,oo,dep,lk,app2)
 assert lk.read_bytes()==lockbytes and app2.read_bytes()==expected
 for mode,args in [('reviewed',(reg,ws,aa,oo,dep,lk)),('replay',(lk,))]:
  dest=d/(mode+'.exe');run(dist/'cao-workspace-build.exe','--'+mode,*args,dest);assert dest.read_bytes()==expected;execute(dest.read_bytes(),32)
 caolib=repo/('win64/caolib.exe' if native else 'linux-x64/caolib');extra=[] if native else ['--runner',runner[0]]
 dl=d/'caolib.dep';run(caolib,'deps-lock',reg,ws,dl,win=False)
 dst=d/'caolib.exe';run(caolib,'deps-exe',reg,ws,dl,sdk,dst,'--win64-author',aa,oo,*extra,win=False)
 assert dst.read_bytes()==expected;execute(dst.read_bytes(),32)
 # The new native rebuilder has to migrate from the previously shipped
 # small executable before it can build the now 64 KiB workspace tool.
 rebuild=dist/'cao-sdk-rebuild.exe';rebuild_src=repo/'source/runtime/win64-sdk-rebuild.cao'
 if old:
  migrated=d/'migrated.exe';run(old/'cao-sdk-rebuild.exe','--emit-native',rebuild_src,migrated);assert migrated.read_bytes()==rebuild.read_bytes()
  rebuild=migrated
 tool_src=repo/'source/runtime/win64-workspace-build.cao';wide=d/'wide.exe'
 run(rebuild,'--emit-native',tool_src,wide);assert wide.read_bytes()==(dist/'cao-workspace-build.exe').read_bytes()
 if old and len(wide.read_bytes())>65535:
  dest=d/'old-refused.exe';run(old/'cao-sdk-rebuild.exe','--emit-native',tool_src,dest,want=1);assert not dest.exists()
 # >2 MiB source, exact >64 KiB PE from valid workspace helper bytes.
 # Whitespace is explicitly legal between complete delta opcodes.
 wide_src=d/'large.cao';wide_src.write_bytes(tool_src.read_bytes()+b' '*(2*1024*1024+1))
 enlarged=d/'enlarged.exe';run(rebuild,'--emit-native',wide_src,enlarged);assert enlarged.read_bytes()==wide.read_bytes()
 broken=d/'broken.cao';broken.write_bytes(wide_src.read_bytes()+b'!');refused=d/'refused.exe'
 run(rebuild,'--emit-native',broken,refused,want=1);assert not refused.exists();neg+=1
 for mutated in (patch(wide.read_bytes(),0x9c,'I',0), patch(wide.read_bytes(),0x1b8,'I',1), wide.read_bytes()+bytes(512)):
  broken.write_bytes(emitter(mutated));run(rebuild,'--emit-native',broken,refused,want=1);assert not refused.exists();neg+=1
 if not native:
  run(rebuild,'--emit-native',wide_src,refused,want=1,e={**env,'CAO_PE_ALLOC_FAIL_ABOVE':str(32768)});assert not refused.exists();neg+=1
  # The exact allocation is governed by decoded PE bytes, not source size.
  # With a 4 KiB frame tail, the geometric output buffer can exceed 128 KiB
  # when a subsequent SDK helper grows past 64 KiB.
  max_allocation=max(65536,1<<(max(4096,wide.stat().st_size)-1).bit_length())+4096
  run(rebuild,'--emit-native',wide_src,refused,want=1,e={**env,'CAO_PE_ALLOC_FAIL_ABOVE':str(max_allocation-1)});assert not refused.exists();neg+=1
  limited=d/'limited.exe';run(rebuild,'--emit-native',wide_src,limited,e={**env,'CAO_PE_ALLOC_FAIL_ABOVE':str(max_allocation)});assert limited.read_bytes()==wide.read_bytes()
 # Independently synthesize a valid >1 MiB native PE whose entry jumps
 # to an actual far instruction. Native emitter must decode a substantive
 # >2 MiB source, then execute the produced image, not just count bytes.
 far=1048576;tx=bytearray(b'\x90'*(far+17));tx[0]=0xe9;struct.pack_into('<i',tx,1,far-5)
 tx[far:far+17]=bytes.fromhex('4883ec28b92a000000ff1425a8104000cc')
 rawlen=(len(tx)+511)&~511;header=bytearray(wide.read_bytes()[:0x600])
 for off,val in [(0x9c,rawlen),(0xd0,(0x2000+len(tx)+4095)&~4095),(0x1b8,len(tx)),(0x1c0,rawlen)]:struct.pack_into('<I',header,off,val)
 large=bytes(header)+tx+bytes(rawlen-len(tx));large_src=d/'large-real.cao';large_src.write_bytes(emitter(large))
 assert large_src.stat().st_size>2*1024*1024 and len(large)>1048576
 large_pe=d/'large-real.exe';run(rebuild,'--emit-native',large_src,large_pe);assert large_pe.read_bytes()==large;run(large_pe,want=42)
 for split in range(1,6):
  original=rebuild_src.read_bytes();first=original.index('草艹'.encode()) if '草艹'.encode() in original else 0
  # Insert leading whitespace so the first six-byte token straddles the initial 64 KiB read.
  prefix=65536-first-split
  crossing=d/'crossing.cao';crossing.write_bytes(b' '*prefix+original)
  product=d/f'crossing-{split}.exe';run(rebuild,'--emit-native',crossing,product);assert product.read_bytes()==(dist/'cao-sdk-rebuild.exe').read_bytes()
 occupied=d/'occupied.exe';occupied.write_bytes(b'preserve');run(rebuild,'--emit-native',tool_src,occupied,want=1);assert occupied.read_bytes()==b'preserve';neg+=1
 genuine=[];genuine_dir64=None;genuine_unwind=None
 if a.llvm:
  for count in (65534,65535,65536,65537):
   path=d/'llvm.s';path.write_text(f'.text\n.globl cao_pfn\n.def cao_pfn; .scl 2; .type 32; .endef\ncao_pfn:\n leal (%rcx,%rdx),%eax\n.rept {count}\n movl constant(%rip),%r8d\n.endr\n addl %r8d,%eax\n retq\n.section .rdata,"dr"\nconstant:\n .long 13\n')
   obj=d/'llvm.obj';sp.run([a.llvm,'-triple=x86_64-pc-windows-msvc','-filetype=obj',path,'-o',obj],check=True)
   b=obj.read_bytes();off=u32(b,44);flag=u32(b,56)
   assert bool(flag&0x01000000)==(count>=65535)
   if count>=65535:assert struct.unpack_from('<IIH',b,off)==(count+1,0,0)
   image=tool('cao-coff-build.exe',frame(b,spare));execute(image)
   genuine.append({'actual_llvm_rel32':count,'bytes':len(b),'sha256':sha(b),'flag':hex(flag),'header_count':u16(b,52),'first_record':list(struct.unpack_from('<IIH',b,off)),'exit':55})
  # Genuine .data single-section ADDR64 overflow and original entry.
  path=d/'llvm-data.s';path.write_text('.data\n.globl last\n.p2align 3\n.rept 65536\n.quad constant\n.endr\nlast:\n.quad constant\n')
  obj=d/'llvm-data.obj';sp.run([a.llvm,'-triple=x86_64-pc-windows-msvc','-filetype=obj',path,'-o',obj],check=True)
  b=obj.read_bytes();dh=next(20+40*i for i in range(u16(b,2)) if b[20+40*i:28+40*i].rstrip(b'\0')==b'.data')
  assert u32(b,dh+36)&0x01000000 and struct.unpack_from('<IIH',b,u32(b,dh+24))==(65538,0,0)
  image=tool('cao-coff-build.exe',frame(entry,b,const,aslr=True));execute(image,aslr=True)
  genuine_dir64={'actual_llvm_addr64':65537,'bytes':len(b),'sha256':sha(b),'PE_bytes':len(image),'exit':55,'alternate':not native}
  # Extended .pdata is supported under the existing version-1 unwind
  # profile. This executes the final function, not an OS exception.
  obj=d/'llvm-unwind.obj'
  sp.run([os.sys.executable,repo/'verification/win64-unwind-capacity/generate-llvm.py',a.llvm,obj,'21846','tail','42'],check=True)
  b=obj.read_bytes();ph=next(20+40*i for i in range(u16(b,2)) if b[20+40*i:28+40*i].rstrip(b'\0')==b'.pdata')
  assert u32(b,ph+36)&0x01000000 and struct.unpack_from('<IIH',b,u32(b,ph+24))==(65539,0,0)
  call=build([(b'.text',bytes.fromhex('4883ec28e8000000004883c428c3'),[(5,1,4)],0x60100020)],[row(b'cao_pfn',0,1,32),row(b'tail',0,0,32)])
  image=tool('cao-coff-build.exe',frame(call,b));execute(image,42);assert u32(image,0x124)==21846*12
  genuine_unwind={'procedure_rows':21846,'actual_pdata_relocations':65538,'object_bytes':len(b),'object_sha256':sha(b),'PE_bytes':len(image),'pdata_bytes':u32(image,0x124),'exit':42}
 result={'schema' :'cao-win64-extended-relocations-v1','native_windows_os_acceptance':native,'empty_path':True,'raw_rel32_boundaries':rows,'ordinary_max_valid':True,'raw_writable_extended_count':n,'raw_writable_object_bytes':len(rwobj),'raw_writable_exit':55,'exact_dir64_directory_bytes':len(oracle),'single_section_dir64_count':n,'dir64_object_bytes':len(data),'dir64_image_bytes':len(pe),'dir64_image_sha256':sha(pe),'aslr_alternate_base':not native,'native_locked_managed_caolib':True,'locked_bytes':len(lockbytes),'locked_app_sha256':sha(expected),'rebuilder_image_bytes':wide.stat().st_size,'rebuilder_source_bytes':wide_src.stat().st_size,'large_executed_PE_bytes':len(large),'large_nonpadding_source_bytes':large_src.stat().st_size,'token_splits':5,'previous_seed_transition':bool(old),'refusals':neg,'genuine_llvm':genuine,'genuine_dir64':genuine_dir64,'genuine_unwind':genuine_unwind}
 a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
