#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual wide fixed CWP1 image, without changing wire format or ABI."""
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
def raw(tx,ro=0):
 # The first instruction jumps across the entire large executable
 # section and the far-end helper reads the last four bytes, not padding.
 tail=tx-(12 if ro else 16)
 text=bytearray(b'\xe9'+bytes(4)+b'\x90'*(tail-5)+b'\xb8\x03\0\0\0\x03\x05\0\0\0\0\xc3')
 if not ro:text+=struct.pack('<I',39)
 data=bytes([0xa5])*(ro-4)+struct.pack('<I',39) if ro else b''
 assert len(text)==tx and len(data)==ro
 start=100 if ro else 60;rel=start+tx+ro;sym=rel+20
 sec=lambda name,n,ptr,r,nrel,ch:struct.pack('<8sIIIIIIHHI',name,0,0,n,ptr,r,0,nrel,0,ch)
 row=lambda name,val,idx,typ,cls:struct.pack('<8sIhHBB',name,val,idx,typ,cls,0)
 obj=struct.pack('<HHIIIHH',0x8664,2 if ro else 1,0,sym,3,0,0)+sec(b'.text',tx,start,rel,2,0x60500020)
 if ro:obj+=sec(b'.rdata',ro,start+tx,0,0,0x40700040)
 obj+=text+data+struct.pack('<IIHIIH',1,1,4,tail+7,2,4)
 obj+=row(b'cao_pfn',0,1,0x20,2)+row(b'far_func',tail,1,0x20,3)+row(b'far_data',ro-4 if ro else tx-4,2 if ro else 1,0,3)+struct.pack('<I',4)
 target=up(tx,64)+ro-4 if ro else tx-4
 struct.pack_into('<i',text,1,tail-5);struct.pack_into('<i',text,tail+7,target-tail-11)
 if ro:text+=bytes(up(tx,64)-tx)+data
 return obj,b'CWP1'+struct.pack('<II',0,len(text))+text,tail,target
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
 def execute(pe):
  x=d/'run.exe';x.write_bytes(pe);assert run(x,want=42,extra={'CAO_PE_ENFORCE_SECTIONS':'1'})==b''
 def check_pe(pe,carrier):
  rx=len(carrier)-12;vs=u32(pe,0x1b8);rawlen=u32(pe,0x1c0)
  assert vs==rx+128 and rawlen==up(vs,512)
  assert u32(pe,0xd0)==0x2000+up(vs,4096)
  assert u32(pe,0x9c)==rawlen and len(pe)==0x600+rawlen
  assert pe[0x680:0x680+rx]==carrier[12:]
  assert pe[0x680+rx:]==bytes(rawlen-vs)
 for tx,ro in ((65534,4),(65535,4),(32,65534),(32,65535),(1048516,0),(1048517,0),(1048564,0),(1048565,0),(2097153,0),(2097153,1048577)):
  obj,carrier,tail,target=raw(tx,ro)
  assert tool('cao-coff-provider',obj)==carrier
  pe=tool('cao-coff-pe-link',carrier);assert pe==tool('cao-coff-build',obj);check_pe(pe,carrier);execute(pe)
  if a.prior:
   old=a.prior.resolve()
   valid=(tx<=65534 and ro<=65534) if ro else tx<=1048516
   assert run(old/'cao-coff-provider.exe',data=obj,want=0 if valid else 1)==(carrier if valid else b'')
   staged=len(carrier)<=1048576
   assert run(old/'cao-coff-pe-link.exe',data=carrier,want=0 if staged else 1)==(pe if staged else b'')
  result['cases'].append({'text':tx,'rdata':ro,'object_bytes':len(obj),'carrier_bytes':len(carrier),'pe_bytes':len(pe),'far_jump_offset':tail,'far_data_offset':target,'size_of_image':u32(pe,0xd0),'exit':42,'sha256':sha(pe)})
 obj,carrier,tail,target=raw(2097153,1048577)
 req=b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+obj
 lock=tool('cao-coff-lock-author',req);assert lock.endswith(obj)
 locked=tool('cao-coff-build-stdlib',lock);check_pe(locked,carrier);execute(locked)
 f=d/'app.cao';f.write_bytes(src);aa=d/'abi';aa.write_bytes(abi);oo=d/'obj';oo.write_bytes(obj)
 filebuild=dist/'cao-coff-workspace.exe';managed=dist/'cao-workspace-build.exe'
 lk=d/'file.lock';x=d/'file.exe';run(filebuild,'--fresh',f,aa,oo,lk,x);assert lk.read_bytes()==lock and x.read_bytes()==locked;execute(x.read_bytes())
 for mode in ('reviewed','replay'):
  out=d/(mode+'.exe');run(filebuild,'--'+mode,*((f,aa,oo,lk,out) if mode=='reviewed' else (lk,out)));assert out.read_bytes()==locked;execute(out.read_bytes())
 reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True);lic=(repo/'LICENSE').read_bytes()
 (pkg/'LICENSE').write_bytes(lic);(pkg/'fragments/main.cao').write_bytes(src)
 (pkg/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(src)}\n',newline='\n')
 (reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n',newline='\n')
 ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
 dep=d/'dep';ml=d/'managed.lock';mx=d/'managed.exe'
 run(managed,'--fresh',reg,ws,aa,oo,dep,ml,mx);assert ml.read_bytes()==lock and mx.read_bytes()==locked;execute(mx.read_bytes())
 for mode in ('reviewed','replay'):
  out=d/('managed-'+mode+'.exe');run(managed,'--'+mode,*((reg,ws,aa,oo,dep,ml,out) if mode=='reviewed' else (ml,out)));assert out.read_bytes()==locked;execute(out.read_bytes())
 caolib=repo/('win64/caolib.exe' if native else 'linux-x64/caolib')
 for mode in ('author','locked'):
  out=d/('caolib-'+mode+'.exe');args=(aa,oo) if mode=='author' else (ml,)
  r=sp.run([caolib,'deps-exe',reg,ws,dep,sdk,out,'--win64-'+mode,*args,*([] if native else ['--runner',runner[0]])],env=env,capture_output=True,timeout=180)
  assert r.returncode==0,(mode,r.stderr);assert out.read_bytes()==locked;execute(out.read_bytes())
 result['locked']={'lock_bytes':len(lock),'object_bytes':len(obj),'image_bytes':len(locked),'sha256':sha(locked),'exit':42,'file_managed_author_locked_replay_exact':True}
 rel=u32(obj,44);sym=u32(obj,8)
 for name,broken in {'object_truncated':obj[:-1],'object_appended':obj+b'X','section_size_wrap':mut(obj,36,0xffffffff),'ro_size_wrap':mut(obj,76,0xffffffff),'bad_signed_addend':mut(obj,100+tail+7,0x80000000),'bad_far_symbol':mut(obj,sym+18+8,0xffffffff),'bad_relocation_end':mut(obj,rel+10,0xffffffff),'bad_ro_offset':mut(obj,80,0xffffffff)}.items():
  for exe in ('cao-coff-provider','cao-coff-build'):tool(exe,broken,1)
  result['negative'].append(name)
 for name,broken in {'carrier_truncated':carrier[:-1],'carrier_appended':carrier+b'X','carrier_size_wrap':mut(carrier,8,0xffffffff),'carrier_size_zero':mut(carrier,8,0),'carrier_entry_end':mut(carrier,4,len(carrier)-12),'carrier_bad_magic':b'CWP0'+carrier[4:]}.items():
  tool('cao-coff-pe-link',broken,1);result['negative'].append(name)
 tool('cao-coff-build-stdlib',mut(lock,len(lock)-9,lock[-9]^1,'B'),1);result['negative'].append('locked_tamper')
 if not native:
  for exe,b in (('cao-coff-provider',obj),('cao-coff-pe-link',carrier),('cao-coff-build',obj)):
   tool(exe,b,1,{'CAO_PE_ALLOC_FAIL_ABOVE':'2097152'})
  result['negative'].append('allocation_failure')
 assert mx.read_bytes()==locked
result['previous_release_boundary_checked']=a.prior is not None
a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
