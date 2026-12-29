#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Real >1 MiB CMX1 packets through direct, locked, managed and caolib paths."""
import argparse,hashlib,json,os,struct,subprocess as sp,tempfile
from pathlib import Path
from linalg_coff import obj,frame
here=Path(__file__).resolve().parent;repo=here.parents[2]
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path,required=True);p.add_argument('--prior',type=Path,help='optional exact prior release native tool directory');a=p.parse_args()
assert __debug__
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve();dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
 for k in ('SystemRoot','WINDIR','TEMP','TMP'):
  if k in os.environ:env[k]=os.environ[k]
sha=lambda b:hashlib.sha256(b).hexdigest()
# Independent exact COFF symbols and instructions, no SDK-produced fixture.
app=obj(b'.text',bytes.fromhex('4883ec28e8000000004883c428c3'),[(b'cao_pfn',0,1,0x20),(b'combine_arguments',0,0,0x20)],[(5,1,4)])
helper=obj(b'.text',bytes.fromhex('8d0411030500000000c3'),[(b'combine_arguments',0,1,0x20),(b'external_constant',0,0,0)],[(5,1,4)])
constant=lambda v:obj(b'.rdata',struct.pack('<I',v),[(b'external_constant',0,1,0)])
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
src=(here/'stdlib-small.cao').read_bytes().replace(b'\r\n',b'\n')
def padded(raw,n):
 assert n>=len(raw);b=bytearray(raw);offset=struct.unpack_from('<I',b,8)[0];gap=n-len(b);struct.pack_into('<I',b,8,offset+gap)
 return bytes(b[:offset])+bytes(gap)+bytes(b[offset:])
def archive(*members):
 out=bytearray(b'!<arch>\n')
 for i,data in enumerate(members):
  name=(f'm{i:05d}.obj/').encode()
  hdr=name.ljust(16)+b'0'.ljust(12)+b'0'.ljust(6)+b'0'.ljust(6)+b'100644'.ljust(8)+str(len(data)).encode().ljust(10)+b'`\n'
  assert len(hdr)==60;out+=hdr;out+=data
  if len(data)&1:out+=b'\n'
 return bytes(out)
def emitter(raw):
 # Exact existing seven-token byte emitter, generated in bounded batches.
 def step(a,b):
  delta=(b-a+128)%256-128;q,r=divmod(abs(delta),16);t,u=divmod(r,10)
  ops=('曹草','曹·','草·') if delta>=0 else ('操草','操·','草艹')
  return (ops[0]*q+ops[1]*t+ops[2]*u+'·艹\n').encode()
 out=bytearray();prev=0;cache={}
 for b in raw:
  k=(prev,b)
  if k not in cache:cache[k]=step(prev,b)
  out+=cache[k];prev=b
 return bytes(out)
def request(packet):return b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+packet
with tempfile.TemporaryDirectory(prefix='wide-cmx-') as t:
 d=Path(t);runner=[]
 if not native:
  harness=d/'runner';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',harness],check=True);runner=[harness]
 def invoke(exe,*args,data=b'',want=0,win=True,extra_env=None):
  cmd=[*(runner if win else []),exe,*args]
  q=sp.run(cmd,input=data,capture_output=True,env=extra_env or env,timeout=180)
  assert q.returncode==want if want is not None else q.returncode!=0,(exe,args,q.returncode,q.stderr[:500])
  return q.stdout
 link=dist/'cao-coff-multi-link.exe';provider=dist/'cao-coff-provider.exe';pe=dist/'cao-coff-pe-link.exe'
 direct=dist/'cao-coff-build.exe';author=dist/'cao-coff-lock-author.exe';locked=dist/'cao-coff-build-stdlib.exe'
 filebuild=dist/'cao-coff-workspace.exe';managed=dist/'cao-workspace-build.exe'
 caolib=repo/('win64/caolib.exe' if native else 'linux-x64/caolib');extra=[] if native else ['--runner',runner[0]]
 orig=frame(app,helper,constant(13));carrier=invoke(link,data=orig);exe=invoke(pe,data=carrier)
 short_frame=invoke(author,data=request(orig));standard=invoke(locked,data=short_frame)
 d.joinpath('ordinary.exe').write_bytes(exe);invoke(d/'ordinary.exe',want=55)
 d.joinpath('standard.exe').write_bytes(standard);invoke(d/'standard.exe',want=32)
 # Construct exact 1 MiB minus/at/plus and 2 MiB inputs with valid zero
 # padding before symbol table, not trailing bytes or larger loaded image.
 rows=[];old=a.prior.resolve() if a.prior else None
 for n in (1048575,1048576,1048577,2097153):
  packet=frame(app,padded(helper,len(helper)+n-len(orig)),constant(13));assert len(packet)==n
  assert invoke(link,data=packet)==invoke(provider,data=packet)==carrier
  assert invoke(direct,data=packet)==exe
  lock=invoke(author,data=request(packet));assert lock.endswith(packet) and invoke(locked,data=lock)==standard
  if old and n==1048576:assert invoke(old/'cao-coff-multi-link.exe',data=packet)==carrier
  if old and n==1048577:assert not invoke(old/'cao-coff-multi-link.exe',data=packet,want=1)
  rows.append({'packet_bytes':n,'packet_sha256':sha(packet),'carrier_bytes':len(carrier),'carrier_sha256':sha(carrier),'locked_frame_bytes':len(lock),'locked_sha256':sha(lock),'direct_output_sha256':sha(exe),'locked_app_sha256':sha(standard)})
 # Large actual archive; a >1 MiB selected member exercises the decimal
 # member-length parser, alongside independent unused valid contributions.
 spare=[obj(b'.rdata',bytes([i])*65534,[(f'spare{i:03d}'.encode(),0,1,0)]) for i in range(64)]
 giant=archive(padded(helper,1100000),*spare,constant(13));packet=frame(app,giant);assert len(packet)>5*1024*1024
 assert invoke(link,data=packet)==invoke(provider,data=packet)==carrier and invoke(direct,data=packet)==exe
 lock=invoke(author,data=request(packet));assert invoke(locked,data=lock)==standard
 source=d/'main.cao';source.write_bytes(src);aa=d/'abi';aa.write_bytes(abi);oo=d/'cohort.cmx';oo.write_bytes(packet)
 lk=d/'cohort.lock';out=d/'app.exe';invoke(filebuild,'--fresh',source,aa,oo,lk,out)
 assert lk.read_bytes()==lock and out.read_bytes()==standard;invoke(out,want=32)
 for mode in ('reviewed','replay'):
  o=d/(mode+'.exe');invoke(filebuild,'--'+mode,*((source,aa,oo,lk,o) if mode=='reviewed' else (lk,o)));assert o.read_bytes()==standard;invoke(o,want=32)
 # Explicit manager raw and locked paths, same exact packet.
 reg=d/'registry';reg.mkdir();lic=(repo/'LICENSE').read_bytes()
 def package(folder,name,version,objects=(),deps=(),main=None):
  pk=reg/folder;pk.mkdir();(pk/'LICENSE').write_bytes(lic)
  m=f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{sha(lic)}\n'
  if main is not None:
   (pk/'fragments').mkdir();(pk/'fragments/main.cao').write_bytes(main);m+=f'file\tfragment\tmain\t{sha(main)}\n'
  if objects:
   (pk/'objects').mkdir()
   for key,raw,as_source in objects:
    if as_source:raw=emitter(raw)
    (pk/'objects'/(key+('.cao' if as_source else '.obj'))).write_bytes(raw)
    m+=f'file\t{"object-source" if as_source else "object"}\t{key}\t{sha(raw)}\n'
  (pk/'cao.package').write_bytes(m.encode())
  if deps:(pk/'cao.deps').write_bytes(('CAO-DEPS\t1\n'+''.join(f'require\t{n}\t{v}\n' for n,v in deps)).encode())
  return f'package\t{name}\t{version}\t{folder}\n'
 rows_reg=package('plain','plain','1.0.0',main=src)
 db=reg/'cao.registry';db.write_text('CAO-REGISTRY\t1\n'+rows_reg)
 ws=d/'ws';ws.write_bytes(b'CAO-WORKSPACE\t1\nrequire\tplain\t1.0.0\nuse\tplain\tfragment\tmain\n')
 dep=d/'plain.dep';invoke(caolib,'deps-lock',reg,ws,dep,win=False)
 for mode in ('author','locked'):
  x=d/f'caolib-{mode}.exe';invoke(caolib,'deps-exe',reg,ws,dep,sdk,x,'--win64-'+mode,*((aa,oo) if mode=='author' else (lk,)),*extra,win=False)
  assert x.read_bytes()==standard;invoke(x,want=32)
 bundle=d/'bundle';invoke(caolib,'deps-exe',reg,ws,dep,sdk,bundle,'--win64-bundle',aa,oo,*extra,win=False)
 assert (bundle/'provider.cwb3').read_bytes()==lock and (bundle/'app.exe').read_bytes()==standard
 # Same large archive via opt-in CMX2 with a real DIR64 relocation.
 aslr_app=obj(b'.text',bytes.fromhex('48b800000000000000004883ec28ffd04883c428c3'),[(b'cao_pfn',0,1,0x20),(b'combine_arguments',0,0,0x20)],[(2,1,1)])
 cmx2=lambda *xs:b'CMX2'+frame(*xs)[4:]
 short2=cmx2(aslr_app,helper,constant(13));big2=cmx2(aslr_app,giant)
 carrier2=invoke(link,data=short2);assert carrier2[:4]==b'CWP3'
 assert invoke(link,data=big2)==invoke(provider,data=big2)==carrier2
 pe2=invoke(pe,data=carrier2);assert invoke(direct,data=big2)==pe2
 exe2=d/'aslr.exe';exe2.write_bytes(pe2)
 l2=invoke(author,data=request(big2));locked2=invoke(locked,data=l2);lexe2=d/'locked-aslr.exe';lexe2.write_bytes(locked2)
 for base in ([None] if native else ['preferred','alternate']):
  e=env if base is None else {**env,'CAO_PE_TEST_BASE':base}
  invoke(exe2,want=55,extra_env=e);invoke(lexe2,want=32,extra_env=e)
 # Native managed objects: old raw archive >5 MiB, new source archive
 # generates >1 MiB actual object, independent selected member changes result.
 rows_reg+=package('application','application','1.0.0',deps=[('provider','^1.0.0')],main=src)
 rows_reg+=package('provider-old','provider','1.0.0',objects=[('entry',app,False),('graph',giant,False)])
 db.write_text('CAO-REGISTRY\t1\n'+rows_reg);ws.write_bytes(b'CAO-WORKSPACE\t1\nrequire\tapplication\t1.0.0\nuse\tapplication\tfragment\tmain\n')
 md=d/'first.dep';ml=d/'first.lock';mx=d/'first.exe'
 invoke(managed,'--fresh-managed',reg,ws,aa,md,ml,mx);assert ml.read_bytes()==lock and mx.read_bytes()==standard;invoke(mx,want=32)
 review=d/'review.exe';invoke(managed,'--reviewed-managed',reg,ws,aa,md,ml,review);assert review.read_bytes()==standard
 newarc=archive(padded(helper,1100000),constant(14));newpacket=frame(app,newarc);assert len(newpacket)>1048576
 rows_reg+=package('provider-new','provider','1.1.0',objects=[('entry',app,False),('graph',newarc,True)])
 db.write_text('CAO-REGISTRY\t1\n'+rows_reg)
 nd=d/'second.dep';nl=d/'second.lock';nx=d/'second.exe';invoke(managed,'--fresh-managed',reg,ws,aa,nd,nl,nx)
 expected_lock=invoke(author,data=request(newpacket));assert nl.read_bytes()==expected_lock and nx.read_bytes()==invoke(locked,data=expected_lock);invoke(nx,want=33)
 again=d/'again.exe';invoke(managed,'--replay',ml,again);assert again.read_bytes()==standard;invoke(again,want=32)
 frozen=d/'frozen.exe';invoke(managed,'--reviewed-managed',reg,ws,aa,md,ml,frozen);assert frozen.read_bytes()==standard;invoke(frozen,want=32)
 # Reject truncation, wrong member length, changed unused member and stale locked bytes.
 bad=bytearray(packet);struct.pack_into('<I',bad,12+len(app),0xffffffff)
 badarc=bytearray(giant);badarc[8+48:8+58]=b'4294967296'
 corrupt=bytearray(giant);corrupt[8+60]=0 # invalid selected member COFF magic
 failures=0
 for broken in (packet[:-1],packet+b'X',bytes(bad),frame(app,bytes(badarc)),frame(app,bytes(corrupt))):
  for tool in (link,provider,direct):
   assert not invoke(tool,data=broken,want=1);failures+=1
 tampered=bytearray(lock);tampered[-9]^=1;assert not invoke(locked,data=tampered,want=1);failures+=1
 badout=d/'bad.exe';invoke(managed,'--reviewed-managed',reg,ws,aa,nd,ml,badout,want=1);assert not badout.exists();failures+=1
 bpath=reg/'provider-new/objects/graph.cao';bpath.write_bytes(bpath.read_bytes()+b' ')
 invoke(managed,'--reviewed-managed',reg,ws,aa,nd,nl,badout,want=1);assert not badout.exists();failures+=1
 if not native:
  limited={**env,'CAO_PE_ALLOC_FAIL_ABOVE':str(2*1024*1024)}
  for tool,data in ((link,packet),(direct,packet),(author,request(packet)),(locked,lock)):
   assert not invoke(tool,data=data,want=1,extra_env=limited);failures+=1
  invoke(filebuild,'--fresh',source,aa,oo,d/'bad.lock',badout,want=1,extra_env=limited);assert not badout.exists() and not (d/'bad.lock').exists();failures+=1
 assert mx.read_bytes()==standard
 result={'schema':'cao-win64-wide-cmx-v1','runtime':'native Windows AMD64' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'packet_boundaries':rows,'large_cohort':{'archive_bytes':len(giant),'packet_bytes':len(packet),'selected_objects':3,'unused_archive_members':64,'frame_bytes':len(lock),'loaded_carrier_bytes':len(carrier),'direct_exit':55,'locked_exit':32,'direct_file_review_replay_caolib_author_locked_bundle':True},'large_cmx2':{'packet_bytes':len(big2),'carrier_sha256':sha(carrier2),'direct_sha256':sha(pe2),'locked_sha256':sha(locked2),'alternate_base_tested':not native},'managed':{'old_packet_bytes':len(packet),'new_emitted_packet_bytes':len(newpacket),'emitter_source_bytes':bpath.stat().st_size-1,'old_exit':32,'new_exit':33,'old_lock_replay_exact':True,'reviewed_old_version_exact':True},'explicit_refusals':failures,'independent_exact_sha':True,'previous_release_boundary_checked':old is not None,'path_empty':True}
 a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
