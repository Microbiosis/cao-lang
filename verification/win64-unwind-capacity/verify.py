#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Large genuine LLVM COFF CWP6 procedures; independent RVA and byte oracle."""
import argparse,hashlib,json,os,struct,subprocess as sp,tempfile
from pathlib import Path
repo=Path(__file__).resolve().parents[2];here=repo/'verification/fixtures/win64-coff-provider';fixtures=Path(__file__).parent/'objects'
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path,required=True);p.add_argument('--prior',type=Path);a=p.parse_args()
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve();dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
 for k in ('SystemRoot','WINDIR','TEMP','TMP'):
  if k in os.environ:env[k]=os.environ[k]
up=lambda n,a:(n+a-1)&-a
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
def rw_obj(n):
 b=bytes([0x5a])*(n-4)+struct.pack('<I',7)
 return obj(b'.data',b,1,[(b'rw_tail',n-4,1,0)]),b
def sec(b,name):
 h=next(20+40*i for i in range(u16(b,2)) if b[20+40*i:28+40*i].rstrip(b'\0')==name)
 return {'h':h,'len':u32(b,h+16),'raw':u32(b,h+20),'rel':u32(b,h+24),'nrel':u16(b,h+32),'flags':u32(b,h+36)}
def raw(b,s):return b[s['raw']:s['raw']+s['len']]
def oracle(c,app_size,providers,rwdata):
 assert c[:4]==b'CWP6'
 rx,dl,mem,count=struct.unpack_from('<4I',c,8);tail=24+rx+dl
 code,xs,xn,ps=struct.unpack_from('<4I',c,tail)
 assert count==4 and len(c)==tail+16 and dl==len(rwdata)
 assert c[24+rx:24+rx+dl]==rwdata
 off=app_size;tx=[]
 for b in providers:
  t=sec(b,b'.text');off=up(off,4);tx.append(off);assert c[24+off:24+off+t['len']]==raw(b,t);off+=t['len']
 assert code==off;off=up(off,4);assert xs==off
 expected=[];xx=bytearray()
 for b,to in zip(providers,tx):
  x,pd=sec(b,b'.xdata'),sec(b,b'.pdata');assert pd['nrel']==pd['len']//4
  r=raw(b,x);xx+=r;nx=len(r);assert nx%8==0
  for i in range(0,pd['len'],12):
   begin,end,unw=struct.unpack_from('<III',b,pd['raw']+i)
   assert 0<=begin<end<=sec(b,b'.text')['len'] and unw<nx and unw%8==0
   expected.append((0x2080+to+begin,0x2080+to+end,0x2080+off+unw))
  off+=nx
 assert off==ps==xs+xn and c[24+xs:24+ps]==xx and rx-ps==12*len(expected)
 expected.sort();rows=b''.join(struct.pack('<III',*v) for v in expected)
 assert rows==c[24+ps:24+rx]
 return expected,rows,rx,dl,mem,ps,xs,xn
def check_pe(pe,c,o,rwdata):
 expected,rows,rx,dl,mem,ps,xs,xn=o
 n=u16(pe,0x86);ss=[struct.unpack_from('<8sIIIIIIHHI',pe,0x188+40*i) for i in range(n)]
 pd=ss[-1];assert pd[0]==b'.pdata\0\0' and pd[8]==0 and pd[-1]==0x40000040
 rw=0x2000+up(rx+128,4096);pdva=rw+up(mem,4096);cr=up(ps+128,512);dr=up(dl,512);pr=up(len(rows),512)
 assert pd[1:5]==(len(rows),pdva,pr,0x800+cr+dr)
 assert (u32(pe,0x120),u32(pe,0x124),u32(pe,0xd0))==(pdva,len(rows),pdva+up(len(rows),4096))
 assert pe[0x880:0x880+ps]==c[24:24+ps] and pe[0x880+ps:0x800+cr]==bytes(cr-ps-128)
 assert pe[0x800+cr:0x800+cr+dl]==rwdata
 if mem:assert ss[-2][1:5]==(mem,rw,dr,0x800+cr if dl else 0)
 assert pe[0x800+cr+dl:pd[4]]==bytes(dr-dl)
 assert pe[pd[4]:pd[4]+len(rows)]==rows and pe[pd[4]+len(rows):]==bytes(pr-len(rows))
 assert len(pe)==0x800+cr+dr+pr
 return pdva
def reverse_rows(obj):
 p=sec(obj,b'.pdata');b=bytearray(obj);n=p['len']//12
 for i in range(n):
  j=n-1-i;b[p['raw']+12*i:p['raw']+12*(i+1)]=obj[p['raw']+12*j:p['raw']+12*(j+1)]
  b[p['rel']+30*i:p['rel']+30*(i+1)]=obj[p['rel']+30*j:p['rel']+30*(j+1)]
  for k in range(3):struct.pack_into('<I',b,p['rel']+30*i+10*k,12*i+4*k)
 return bytes(b)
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
 for n in (255,256,257,4097):
  target=(fixtures/f'rows-{n}.obj').read_bytes()
  code,code_size=app();packet=frame(code,target);c,pe=build(packet)
  o=oracle(c,code_size,[target],b'');pa=check_pe(pe,c,o,b'');execute(pe,42);assert len(o[0])==n
  if a.prior and n<=257:
   valid=n<=256
   assert run(a.prior/'cao-coff-multi-link.exe',data=packet,want=0 if valid else 1)==(c if valid else b'')
   if valid:assert run(a.prior/'cao-coff-build.exe',data=packet)==pe
  result['cases'].append({'rows':n,'packet_bytes':len(packet),'carrier_bytes':len(c),'PE_bytes':len(pe),'pdata_rva':pa,'pdata_bytes':n*12,'image_bytes':u32(pe,0xd0),'rw':0,'exit':42,'sha256':sha(pe)})
 target=(fixtures/'rows-4097.obj').read_bytes()
 # Exercise both possible overlapping in-place permutations, with live RW tail reads.
 for sz in (513,1048579):
  code,code_size=app(rw=True);data,rawd=rw_obj(sz);packet=frame(code,target,data)
  c,pe=build(packet);o=oracle(c,code_size,[target],rawd);pa=check_pe(pe,c,o,rawd);execute(pe,49)
  result['cases'].append({'rows':len(o[0]),'packet_bytes':len(packet),'PE_bytes':len(pe),'pdata_rva':pa,'pdata_bytes':len(o[1]),'image_bytes':u32(pe,0xd0),'rw':sz,'exit':49,'sha256':sha(pe)})
 # Two unmodified LLVM objects, each just below the ordinary U16 COFF
 # relocation limit. The real entry calls both last functions.
 aa0=(fixtures/'large-a.obj').read_bytes();bb=(fixtures/'large-b.obj').read_bytes()
 assert sec(aa0,b'.pdata')['nrel']==sec(bb,b'.pdata')['nrel']==65532
 code,code_size=app(double=True,rw=True);data,rawd=rw_obj(1048579)
 packet=frame(code,bb,aa0,data);c,pe=build(packet);o=oracle(c,code_size,[bb,aa0],rawd);pa=check_pe(pe,c,o,rawd);execute(pe,49)
 assert len(o[0])==43688
 # Same input code and metadata, reverse both .pdata tables so a quadratic
 # insertion sort would be pathological; output must be byte-identical.
 reversed_packet=frame(code,reverse_rows(bb),reverse_rows(aa0),data)
 assert build(reversed_packet)==(c,pe);execute(pe,49)
 result['large']={'rows':43688,'rows_per_object':[21844,21844],'relocs_per_pdata':[65532,65532],
  'packet_bytes':len(packet),'carrier_bytes':len(c),'PE_bytes':len(pe),'pdata_rva':pa,'pdata_bytes':len(o[1]),
  'xdata_bytes':o[7],'image_bytes':u32(pe,0xd0),'rw':len(rawd),'reverse_exact':True,'exit':49,'sha256':sha(pe)}
 # Exact multiple-page exception table boundary; no near-2-GiB execution.
 code,code_size=app();packet=frame(code,target);c,pe=build(packet);o=oracle(c,code_size,[target],b'')
 rx,dl,mem,ps,xs,xn=o[2:];rw=0x2000+up(rx+128,4096);limit=0x7ffff000-rw-up(rx-ps,4096)
 edge=tool('cao-coff-pe-link',mut(c,16,limit));assert u32(edge,0xd0)==0x7ffff000
 tool('cao-coff-pe-link',mut(c,16,limit+1),1)
 for delta in (0,1):
  bss=obj(b'.bss',limit+delta,4,[(b'virtual',0,1,0)])
  pkt=frame(code,target,bss)
  if not delta:
   bc,bp=build(pkt);assert bc==mut(c,16,limit) and bp==edge
  else:
   for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):tool(exe,pkt,1)
 result['signed_boundary']={'pdata_bytes':rx-ps,'pdata_pages':up(rx-ps,4096)//4096,'image_bytes':0x7ffff000,'one_byte_over_refused':True,'layout_only':True}
 tail=24+rx+dl;last=24+rx-12
 for name,b in {'overlap':mut(c,last,u32(c,last-8)-1),'duplicate_start':mut(c,last,u32(c,last-12)),
                'late_xdata_interior':mut(c,last+8,u32(c,last+8)+4),'late_xdata_outside':mut(c,last+8,0x2080+ps),
                'late_prolog_invalid':mut(c,24+xs+xn-7,255,'B'),'bad_pdata_start':mut(c,tail+12,ps+4),
                'truncated':c[:-1],'appended':c+b'x','count_overflow':mut(c,20,0xffffffff)}.items():
  tool('cao-coff-pe-link',b,1);result['negative'].append(name)
 pd=sec(target,b'.pdata');xx=sec(target,b'.xdata')
 for name,b in {'late_raw_xdata_interior':mut(target,pd['raw']+pd['len']-4,xx['len']-4),
                'late_raw_bad_prolog':mut(target,xx['raw']+xx['len']-7,255,'B'),
                'late_raw_reloc_type':mut(target,pd['rel']+pd['nrel']*10-2,4,'H')}.items():
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):tool(exe,frame(code,b),1)
  result['negative'].append(name)
 tool('cao-coff-build',b'CMX2'+packet[4:],1);result['negative'].append('unwind_aslr_incompatible')
 if not native:
  fault=str((xn-1)//32+1)
  for exe,b in (('cao-coff-multi-link',packet),('cao-coff-build',packet),('cao-coff-pe-link',c)):
   tool(exe,b,1,{'CAO_PE_ALLOC_FAIL_EXACT':fault})
  result['negative'].append('record_index_allocation')
  for sz in (513,1048579):
   ac,cs=app(rw=True);data,rawd=rw_obj(sz);pkt=frame(ac,target,data);cc,pp=build(pkt);pn=4097*12
   for exe,b in (('cao-coff-pe-link',cc),('cao-coff-build',pkt)):
    tool(exe,b,1,{'CAO_PE_ALLOC_FAIL_EXACT':str(min(sz,pn))})
  result['negative'].append('permutation_scratch_allocation')
 # Native declared-object workspace and caolib explicit fixed CMX1.
 code,cs=app(rw=True);data,rawd=rw_obj(513);xs=[code,target,data];packet=frame(*xs);c,pe=build(packet)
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
 result['managed']={'rows':4097,'objects':len(xs),'lock_bytes':len(lock),'image_bytes':len(locked),'exact_author_review_replay_caolib':True,'exit':49}
 tool('cao-coff-build-stdlib',mut(lock,len(lock)-9,lock[-9]^1,'B'),1);result['negative'].append('lock_tamper')
result['prior_checked']=a.prior is not None
a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
