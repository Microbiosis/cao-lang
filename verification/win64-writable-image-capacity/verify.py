#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual wide fixed CWP2 image, without changing wire format or ABI."""
import argparse,hashlib,json,os,struct,subprocess as sp,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];here=repo/'verification/fixtures/win64-coff-provider'
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path,required=True);p.add_argument('--prior',type=Path);a=p.parse_args()
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve();dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
 for k in ('SystemRoot','WINDIR','TEMP','TMP'):
  if k in os.environ:env[k]=os.environ[k]
sha=lambda b:hashlib.sha256(b).hexdigest()
u32=lambda b,o:struct.unpack_from('<I',b,o)[0]
def mut(b,o,v,f='I'):
 b=bytearray(b);struct.pack_into('<'+f,b,o,v);return bytes(b)
def up(n,a):return (n+a-1)&-a
def raw(tx,ro,dl,bs):
 assert dl or bs
 # Independent live instructions: far jump, far RO read, increment RW
 # data, verify BSS zero-fill, write BSS, and read its new value.
 parts=[(b'.text',tx,0x60500020)]
 if ro:parts.append((b'.rdata',ro,0x40700040))
 if dl:parts.append((b'.data',dl,0xc0500040))
 if bs:parts.append((b'.bss',bs,0xc0700080))
 names={n:i+1 for i,(n,_,__) in enumerate(parts)}
 rows=[(b'cao_pfn',0,1,0x20,2),(b'far_func',0,1,0x20,3)]
 for name,n,_ in parts[1:]:rows.append((b'v'+name[1:],n-4,names[name],0,3))
 ids={n:i for i,(n,_,__,___,____) in enumerate(rows)}
 body=bytearray(b'\xb8\x03\0\0\0');fix=[]
 def emit(op,name,typ=4,suffix=b''):
  fix.append((len(body)+len(op),ids[b'v'+name[1:]],typ))
  body.extend(op+bytes(4)+suffix)
 want=3
 if ro:emit(b'\x03\x05',b'.rdata');want+=5
 if dl:
  emit(b'\x83\x05',b'.data',5,b'\x01')
  emit(b'\x03\x05',b'.data');want+=8
 if bs:
  emit(b'\x83\x3d',b'.bss',5,b'\x00')
  branch=len(body);body.extend(b'\x75\x00')
  emit(b'\xc7\x05',b'.bss',8,struct.pack('<I',11))
  emit(b'\x03\x05',b'.bss');want+=11
 body+=b'\xc3'
 if bs:
  body[branch+1]=len(body)-branch-2
  body+=b'\xb8\x7f\0\0\0\xc3'
 tail=tx-len(body);assert tail>=5
 rows[1]=(b'far_func',tail,1,0x20,3)
 text=bytearray(b'\xe9'+bytes(4)+b'\x90'*(tail-5)+body)
 rel=[(1,1,4)]+[(tail+at,idx,typ) for at,idx,typ in fix]
 ro_data=bytes([0xa5])*(ro-4)+struct.pack('<I',5) if ro else b''
 rw_data=bytes([0x5a])*(dl-4)+struct.pack('<I',7) if dl else b''
 start=20+40*len(parts);rel_at=start+tx+ro+dl;sym=rel_at+10*len(rel)
 ns=len(parts);obj=struct.pack('<HHIIIHH',0x8664,ns,0,sym,len(rows),0,0)
 pos=start
 for name,n,ch in parts:
  ptr=0 if name==b'.bss' else pos
  obj+=struct.pack('<8sIIIIIIHHI',name,0,0,n,ptr,rel_at if name==b'.text' else 0,0,len(rel) if name==b'.text' else 0,0,ch)
  if ptr:pos+=n
 assert pos==rel_at
 obj+=text+ro_data+rw_data+b''.join(struct.pack('<IIH',*r) for r in rel)
 obj+=b''.join(struct.pack('<8sIhHBB',*r,0) for r in rows)+struct.pack('<I',4)
 rx=up(tx,64)+ro if ro else tx;rw=up(128+rx,4096)-128
 bss_at=up(dl,64) if bs else 0;mem=bss_at+bs if bs else dl
 offsets={b'.text':0,b'.rdata':up(tx,64),b'.data':rw,b'.bss':rw+bss_at}
 targets=[]
 for at,idx,typ in rel:
  name=parts[rows[idx][2]-1][0]
  dest=offsets[name]+rows[idx][1];struct.pack_into('<i',text,at,dest-at-typ);targets.append(dest)
 if ro:text+=bytes(up(tx,64)-tx)+ro_data
 carrier=b'CWP2'+struct.pack('<IIIII',0,rx,dl,mem,0)+text+rw_data
 return obj,carrier,tail,targets,want
src=(here/'stdlib-small.cao').read_bytes()
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
result={'native_windows_os_acceptance':native,'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','cases':[],'negative':[]}
with tempfile.TemporaryDirectory() as td:
 d=Path(td);runner=[]
 if not native:
  h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
 def run(exe,*args,data=b'',want=0,extra=None):
  with tempfile.TemporaryFile() as file:
   file.write(data);file.seek(0)
   r=sp.run([*runner,exe,*args],stdin=file,capture_output=True,env={**env,**(extra or {})},timeout=180)
  assert r.returncode==want,(exe,args,r.returncode,r.stderr[:300])
  if want==1:assert not r.stdout
  return r.stdout
 def tool(name,data,want=0,extra=None):return run(dist/(name+'.exe'),data=data,want=want,extra=extra)
 def execute(pe,want):
  x=d/'run.exe';x.write_bytes(pe);assert run(x,want=want,extra={'CAO_PE_ENFORCE_SECTIONS':'1'})==b''
 def check_pe(pe,carrier):
  rx,dl,mem=struct.unpack_from('<III',carrier,8);vs=u32(pe,0x1b8);rawlen=u32(pe,0x1c0)
  assert vs==rx+128 and rawlen==up(vs,512)
  rw=0x2000+up(vs,4096);dr=up(dl,512)
  assert u32(pe,0xd0)==rw+up(mem,4096) and u32(pe,0x9c)==rawlen and len(pe)==0x600+rawlen+dr
  assert u32(pe,0xa0)==0x400+dr and u32(pe,0xa4)==mem-dl
  assert pe[0x680:0x680+rx]==carrier[24:24+rx]
  assert pe[0x680+rx:0x600+rawlen]==bytes(rawlen-vs)
  assert pe[0x600+rawlen:0x600+rawlen+dl]==carrier[24+rx:]
  assert pe[0x600+rawlen+dl:]==bytes(dr-dl)
  assert pe[0x1d8:0x1e0].rstrip(b'\0')==(b'.data' if dl else b'.bss')
  assert struct.unpack_from('<IIII',pe,0x1e0)==(mem,rw,dr,0x600+rawlen if dl else 0)
  assert u32(pe,0x1fc)==(0xc0000040 if dl else 0xc0000080)
 for tx,ro,dl,bs in ((65534,0,4,0),(65535,0,4,0),(64,65534,4,0),(64,65535,4,0),(64,0,65534,0),(64,0,65535,0),(64,0,0,65534),(64,0,0,65535),(128,0,0,16777219),(2097153,1048577,1048579,16777219)):
  obj,carrier,tail,targets,want=raw(tx,ro,dl,bs)
  assert tool('cao-coff-provider',obj)==carrier
  pe=tool('cao-coff-pe-link',carrier);assert pe==tool('cao-coff-build',obj);check_pe(pe,carrier);execute(pe,want)
  if a.prior:
   old=a.prior.resolve();valid=max(tx,ro,dl,bs)<=65534
   assert run(old/'cao-coff-provider.exe',data=obj,want=0 if valid else 1)==(carrier if valid else b'')
   rx,dl,mem=struct.unpack_from('<III',carrier,8);staged=rx<=131132 and dl<=65534 and mem<=131132
   assert run(old/'cao-coff-pe-link.exe',data=carrier,want=0 if staged else 1)==(pe if staged else b'')
  result['cases'].append({'text':tx,'rdata':ro,'data':dl,'bss':bs,'object_bytes':len(obj),'carrier_bytes':len(carrier),'pe_bytes':len(pe),'far_jump_offset':tail,'relocation_targets':targets,'size_of_image':u32(pe,0xd0),'exit':want,'sha256':sha(pe)})
 # Exact signed RVA boundary using BSS only, which consumes no file
 # bytes; check the emitted header without mapping a 2 GiB process.
 # rx=128 -> RW RVA 0x3000, largest aligned end below signed 2 GiB
 # is 0x7ffff000; one byte more requires another 4096-byte page.
 for size in (0x7fffc000,0x7fffc001):
  b,c,_,_,_=raw(128,0,0,size)
  if size==0x7fffc000:
   assert tool('cao-coff-provider',b)==c
   pe=tool('cao-coff-pe-link',c);assert pe==tool('cao-coff-build',b)
   check_pe(pe,c);assert u32(pe,0xd0)==0x7ffff000
   result['signed_image_boundary']={'bss_bytes':size,'file_bytes':len(pe),'size_of_image':u32(pe,0xd0),'executed':False,'one_byte_over_refused':True}
  else:
   for exe,inp in (('cao-coff-provider',b),('cao-coff-build',b),('cao-coff-pe-link',c)):tool(exe,inp,1)
 obj,carrier,tail,targets,want=raw(2097153,1048577,1048579,16777219)
 req=b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+obj
 lock=tool('cao-coff-lock-author',req);assert lock.endswith(obj)
 locked=tool('cao-coff-build-stdlib',lock);check_pe(locked,carrier);execute(locked,want)
 f=d/'app.cao';f.write_bytes(src);aa=d/'abi';aa.write_bytes(abi);oo=d/'obj';oo.write_bytes(obj)
 filebuild=dist/'cao-coff-workspace.exe';managed=dist/'cao-workspace-build.exe'
 lk=d/'file.lock';x=d/'file.exe';run(filebuild,'--fresh',f,aa,oo,lk,x);assert lk.read_bytes()==lock and x.read_bytes()==locked;execute(x.read_bytes(),want)
 for mode in ('reviewed','replay'):
  out=d/(mode+'.exe');run(filebuild,'--'+mode,*((f,aa,oo,lk,out) if mode=='reviewed' else (lk,out)));assert out.read_bytes()==locked;execute(out.read_bytes(),want)
 reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True);lic=(repo/'LICENSE').read_bytes()
 (pkg/'LICENSE').write_bytes(lic);(pkg/'fragments/main.cao').write_bytes(src)
 (pkg/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(src)}\n',newline='\n')
 (reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n',newline='\n')
 ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
 dep=d/'dep';ml=d/'managed.lock';mx=d/'managed.exe'
 run(managed,'--fresh',reg,ws,aa,oo,dep,ml,mx);assert ml.read_bytes()==lock and mx.read_bytes()==locked;execute(mx.read_bytes(),want)
 for mode in ('reviewed','replay'):
  out=d/('managed-'+mode+'.exe');run(managed,'--'+mode,*((reg,ws,aa,oo,dep,ml,out) if mode=='reviewed' else (ml,out)));assert out.read_bytes()==locked;execute(out.read_bytes(),want)
 caolib=repo/('win64/caolib.exe' if native else 'linux-x64/caolib')
 for mode in ('author','locked'):
  out=d/('caolib-'+mode+'.exe');args=(aa,oo) if mode=='author' else (ml,)
  r=sp.run([caolib,'deps-exe',reg,ws,dep,sdk,out,'--win64-'+mode,*args,*([] if native else ['--runner',runner[0]])],env=env,capture_output=True,timeout=180)
  assert r.returncode==0,(mode,r.stderr);assert out.read_bytes()==locked;execute(out.read_bytes(),want)
 result['locked']={'lock_bytes':len(lock),'object_bytes':len(obj),'image_bytes':len(locked),'sha256':sha(locked),'exit':want,'file_managed_author_locked_replay_exact':True}
 rel=u32(obj,44);sym=u32(obj,8)
 for name,broken in {'object_truncated':obj[:-1],'object_appended':obj+b'X','section_size_wrap':mut(obj,36,0xffffffff),'ro_size_wrap':mut(obj,76,0xffffffff),'data_size_wrap':mut(obj,116,0xffffffff),'BSS_size_wrap':mut(obj,156,0xffffffff),'BSS_signed_image_overflow':mut(obj,156,0x7fffffff),'bad_signed_addend':mut(obj,180+1,0x80000000),'bad_far_symbol':mut(obj,sym+18+8,0xffffffff),'bad_relocation_end':mut(obj,rel+10,0xffffffff),'bad_ro_offset':mut(obj,80,0xffffffff)}.items():
  for exe in ('cao-coff-provider','cao-coff-build'):tool(exe,broken,1)
  result['negative'].append(name)
 for name,broken in {'carrier_truncated':carrier[:-1],'carrier_appended':carrier+b'X','carrier_rx_wrap':mut(carrier,8,0xffffffff),'carrier_rx_zero':mut(carrier,8,0),'carrier_entry_end':mut(carrier,4,u32(carrier,8)),'carrier_bad_magic':b'CWP0'+carrier[4:],'carrier_dl_wrap':mut(carrier,12,0xffffffff),'carrier_mem_less_than_dl':mut(carrier,16,0),'carrier_mem_wrap':mut(carrier,16,0xffffffff),'carrier_signed_image_overflow':mut(carrier,16,0x7fffffff),'carrier_nonzero_tail_count':mut(carrier,20,1)+bytes(4)}.items():
  tool('cao-coff-pe-link',broken,1);result['negative'].append(name)
 tool('cao-coff-build-stdlib',mut(lock,len(lock)-9,lock[-9]^1,'B'),1);result['negative'].append('locked_tamper')
 if not native:
  for exe,b in (('cao-coff-provider',obj),('cao-coff-pe-link',carrier),('cao-coff-build',obj)):
   tool(exe,b,1,{'CAO_PE_ALLOC_FAIL_ABOVE':'2097152'})
  result['negative'].append('allocation_failure')
 assert mx.read_bytes()==locked
result['previous_release_boundary_checked']=a.prior is not None
a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
