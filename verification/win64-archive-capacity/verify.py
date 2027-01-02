#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Dynamic CMX archive candidates: independent ar/COFF generator and exact execution oracle."""
import argparse,hashlib,json,os,struct,subprocess as sp,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];here=repo/'verification/fixtures/win64-coff-provider'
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
from fixtures import frame, obj, ret, call, imp, ar, ar_member, ordinary, imports, app, head, tail, import_tail, live_import
src=(here/'stdlib-small.cao').read_bytes();abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'fixture':'independent ordinary AMD64 COFF and ar records','cases':[],'negative':[]}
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


 direct=build(frame(app,head,tail));execute(direct[1],42)
 idir=build(frame(app,head,import_tail,live_import));execute(idir[1],42)
 for n in (4095,4096,4097,16385):
  oa=ar(ordinary(n));pkt=frame(app,oa);got=build(pkt)
  assert got==direct;execute(got[1],42)
  if a.prior and n<=4097:
   valid=n<=4096
   assert run(a.prior/'cao-coff-multi-link.exe',data=pkt,want=0 if valid else 1)==(got[0] if valid else b'')
   if valid:assert run(a.prior/'cao-coff-build.exe',data=pkt)==got[1]
  result['cases'].append({'kind':'ordinary','members':n,'archive_bytes':len(oa),'packet_bytes':len(pkt),'selected_members':2,'exit':42,'sha256':sha(got[1])})
 for n in (4095,4096,4097,16385):
  ia=ar(imports(n));pkt=frame(app,head,import_tail,ia);got=build(pkt)
  assert got==idir;execute(got[1],42)
  if a.prior and n<=4097:
   valid=n<=4096
   assert run(a.prior/'cao-coff-multi-link.exe',data=pkt,want=0 if valid else 1)==(got[0] if valid else b'')
   if valid:assert run(a.prior/'cao-coff-build.exe',data=pkt)==got[1]
  result['cases'].append({'kind':'short-import','members':n,'archive_bytes':len(ia),'packet_bytes':len(pkt),'selected_members':1,'exit':42,'sha256':sha(got[1])})
 # Two live ordinary and one live import: reverse chain, high positions,
 # metadata, one archive vs cross-archive cumulative record count.
 stat=ordinary(4097);stat[0]=import_tail;imps=imports(4097)
 mixed=ar(stat+imps,meta=True);packet=frame(app,mixed)
 assert build(packet)==idir;execute(idir[1],42)
 assert build(frame(app,ar(stat,meta=True),ar(imps,meta=True)))==idir
 result['mixed']={'ordinary':4097,'short_imports':4097,'metadata':2,'archive_bytes':len(mixed),'packet_bytes':len(packet),'one_or_two_archives_exact':True,'exit':42,'sha256':sha(idir[1])}
 # 129 mutually live members following 4,096 unused candidates.
 # Forward chain selects every high-position member in one archive pass.
 chain=[call(f'c{i:07d}'.encode(),f'c{i+1:07d}'.encode()) for i in range(128)]
 chain+=[ret(b'c0000128')]
 entry=call(b'cao_pfn',b'c0000000')
 many=ar([ret(f'u{i:07d}'.encode(),i) for i in range(4096)]+chain)
 explicit=build(frame(entry,*chain));assert build(frame(entry,many))==explicit;execute(explicit[1],42)
 result['live_cohort']={'candidate_members':4225,'selected_members':129,'archive_bytes':len(many),'exit':42,'explicit_exact':True}
 # Metadata also counted against old cap: 4094 live/unused COFF + two
 # metadata passes prior; another candidate is accepted only by new.
 for total in (4096,4097):
  p=frame(app,ar(ordinary(total-2),meta=True));assert build(p)==direct
  if a.prior:
   assert run(a.prior/'cao-coff-multi-link.exe',data=p,want=0 if total==4096 else 1)==(direct[0] if total==4096 else b'')
 # Late malformed candidates must fail even if earlier candidates satisfy.
 missing=ret(b'no_head');badobj=mut(ret(b'unused'),0,0,'H')
 badimp=imp(b'unused',flags=0xffff)
 odd=ar_member(b'odd.obj/',ret(b'odd'));assert len(ret(b'odd'))%2 and odd[-1:]==b'\n'
 bad_long=ar(stat,meta=True)+ar_member(b'/1',ret(b'odd'))
 for label,p in {
  'truncated_final_record':frame(app,mixed[:-1]),
  'trailing_garbage':frame(app,mixed+b'X'),
  'unused_late_coff':frame(app,ar(stat+[badobj]+imps)),
  'unused_late_import':frame(app,ar(stat+imps+[badimp])),
  'unresolved_tail':frame(app,ar([missing]+stat[1:])),
  'duplicate_demanded_import':frame(app,ar(stat+imps+[live_import])),
  'bad_member_pad':frame(app,ar(stat)+odd[:-1]+b'X'),
  'long_name_interior':frame(app,bad_long,ar(imps)),
  'metadata_only':frame(app,b'!<arch>\n'+ar_member(b'/',bytes(4))),
  'invalid_member_size':frame(app,mut(mixed,8+48,0xff,'B')),
 }.items():
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):tool(exe,p,1)
  result['negative'].append(label)
 if not native:
  # Exact vector growth failure at 8192 candidates. Snapshot and
  # selected objects remain within independent allocation limits.
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
   tool(exe,frame(app,ar(ordinary(4097))),1,{'CAO_PE_ALLOC_FAIL_EXACT':str(8192*16)})
   tool(exe,frame(app,head,import_tail,ar(imports(4097))),1,{'CAO_PE_ALLOC_FAIL_EXACT':str(8192*48)})
  result['negative']+=['static_vector_allocation','import_vector_allocation']
 # Native declared-object workspace and caolib explicit fixed CMX1.
 xs=[app,mixed];packet=frame(*xs);c,pe=build(packet)
 req=b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+packet
 lock=tool('cao-coff-lock-author',req);locked=tool('cao-coff-build-stdlib',lock);execute(locked,42)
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
 run(managed,'--fresh-managed',reg,ws,aa,dep,lk,xx);assert lk.read_bytes()==lock and xx.read_bytes()==locked;execute(xx.read_bytes(),42)
 for mode in ('reviewed-managed','replay'):
  out=d/(mode+'.exe');run(managed,'--'+mode,*((reg,ws,aa,dep,lk,out) if mode=='reviewed-managed' else (lk,out)))
  assert out.read_bytes()==locked;execute(out.read_bytes(),42)
 (pkg/'cao.package').write_text(base,newline='\n')
 caolib=repo/('win64/caolib.exe' if native else 'linux-x64/caolib');cd=d/'caolib.dep'
 r=sp.run([caolib,'deps-lock',reg,ws,cd],env=env,capture_output=True,timeout=180);assert r.returncode==0,r.stderr
 for mode in ('author','locked'):
  out=d/('caolib-'+mode+'.exe');args=(aa,of) if mode=='author' else (lk,)
  r=sp.run([caolib,'deps-exe',reg,ws,cd,sdk,out,'--win64-'+mode,*args,*([] if native else ['--runner',runner[0]])],env=env,capture_output=True,timeout=180)
  assert r.returncode==0,(mode,r.stderr);assert out.read_bytes()==locked;execute(out.read_bytes(),42)
 result['managed']={'archive_members':8194,'objects':len(xs),'lock_bytes':len(lock),'image_bytes':len(locked),'exact_author_review_replay_caolib':True,'exit':42}
 tool('cao-coff-build-stdlib',mut(lock,len(lock)-9,lock[-9]^1,'B'),1);result['negative'].append('lock_tamper')
result['prior_checked']=a.prior is not None
a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
