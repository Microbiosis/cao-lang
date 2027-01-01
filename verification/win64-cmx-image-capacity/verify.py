#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Wide fixed CMX1 images with independent COFF records and layout oracle."""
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
def obj(sections,rows):
    # sections: (name, data, align, [(site, symbol, type)])
    count=len(sections); off=20+40*count
    data=[]; reloc=[]; headers=[]; table=bytearray(4)
    for name,raw,align,rels in sections:
        base=name.split(b'$',1)[0]
        if base==b'.bss':
            assert isinstance(raw,int) and not rels
            size,rawptr=raw,0;raw=b''
        else:size,rawptr=len(raw),off
        flags={b'.text':0x60000020,b'.rdata':0x40000040,b'.data':0xc0000040,b'.bss':0xc0000080}[base]
        if len(name)>8:
            field=('/'+str(len(table))).encode();table+=name+b'\0'
        else:field=name
        data.append(raw);headers.append([field,0,0,size,rawptr,0,0,len(rels),0,flags|(align<<20)])
        off+=len(raw);reloc.append(b''.join(struct.pack('<IIH',*r) for r in rels))
    for h,r in zip(headers,reloc):
        h[5]=off if r else 0;off+=len(r)
    sym=[]
    for name,value,section,typ,cls in rows:
        if len(name)>8:
            field=struct.pack('<II',0,len(table));table+=name+b'\0'
        else:field=struct.pack('<8s',name)
        sym.append(field+struct.pack('<IhHBB',value,section,typ,cls,0))
    struct.pack_into('<I',table,0,len(table))
    return struct.pack('<HHIIIHH',0x8664,count,0,off,len(rows),0,0)+b''.join(struct.pack('<8sIIIIIIHHI',*h) for h in headers)+b''.join(data)+b''.join(reloc)+b''.join(sym)+table
def frame(*objects):
    return b'CMX1'+struct.pack('<I',len(objects))+b''.join(struct.pack('<I',len(x))+x for x in objects)
def archive(*members):
 out=bytearray(b'!<arch>\n')
 for i,data in enumerate(members):
  hdr=(f'm{i:05d}.obj/').encode().ljust(16)+b'0'.ljust(12)+b'0'.ljust(6)+b'0'.ljust(6)+b'100644'.ljust(8)+str(len(data)).encode().ljust(10)+b'`\n'
  assert len(hdr)==60;out+=hdr;out+=data
  if len(data)&1:out+=b'\n'
 return bytes(out)
def raw(tx,ro,dl,bs):
 # All live relocations cross object boundaries. The RO base symbol
 # intentionally requires a large in-section addend; the RW/BSS symbols
 # live at their distant tails. Entry and far code are separate objects.
 start=obj([(b'.text',b'\xe9'+bytes(4),1,[(1,1,4)])],
           [(b'cao_pfn',0,1,0x20,2),(b'far_func',0,0,0x20,2)])
 rows=[(b'far_func',0,1,0x20,2)]
 body=bytearray(b'\xb8\x03\0\0\0');fix=[];parts=[]
 def emit(op,name,typ=4,suffix=b'',add=0):
  idx=next(i for i,r in enumerate(rows) if r[0]==name)
  fix.append((len(body)+len(op),idx,typ))
  body.extend(op+struct.pack('<i',add)+suffix)
 want=3
 if ro:
  rows.append((b'ro_value',0,0,0,2));emit(b'\x03\x05',b'ro_value',add=ro-4);want+=5
  parts.append((b'.rdata',bytes([0xa5])*(ro-4)+struct.pack('<I',5),7,b'ro_value',0))
 if dl:
  rows.append((b'rw_value',0,0,0,2));emit(b'\x83\x05',b'rw_value',5,b'\x01');emit(b'\x03\x05',b'rw_value');want+=8
  parts.append((b'.data',bytes([0x5a])*(dl-4)+struct.pack('<I',7),5,b'rw_value',dl-4))
 if bs:
  rows.append((b'bs_value',0,0,0,2));emit(b'\x83\x3d',b'bs_value',5,b'\x00')
  branch=len(body);body.extend(b'\x75\x00')
  emit(b'\xc7\x05',b'bs_value',8,struct.pack('<I',11))
  emit(b'\x03\x05',b'bs_value');want+=11
  parts.append((b'.bss',bs,7,b'bs_value',bs-4))
 body+=b'\xc3'
 if bs:
  body[branch+1]=len(body)-branch-2;body+=b'\xb8\x7f\0\0\0\xc3'
 tail=tx-len(body);assert tail>=5
 far=bytes([0x90])*(tail-5)+body
 # jump to last instructions in far object, using an external symbol
 # at the tail. Relocations are relative to this object's own bytes.
 rows[0]=(b'far_func',tail-5,1,0x20,2)
 rel=[(tail-5+at,idx,typ) for at,idx,typ in fix]
 objects=[start,obj([(b'.text',far,1,rel)],rows)]
 for n,data,align,name,value in parts:
  objects.append(obj([(n,data,align,[])],[(name,value,1,0,2)]))
 packet=frame(*objects)
 rx=up(tx,64)+ro if ro else tx;rw=up(128+rx,4096)-128
 bs_at=up(dl,64) if bs else 0;mem=bs_at+bs if bs else dl
 targets={b'ro_value':up(tx,64)+ro-4,b'rw_value':rw+dl-4,b'bs_value':rw+bs_at+bs-4}
 text=bytearray(b'\xe9'+struct.pack('<i',tail-5)+far)
 offsets=[]
 for at,idx,typ in rel:
  at+=5;dest=targets[rows[idx][0]];struct.pack_into('<i',text,at,dest-at-typ);offsets.append(dest)
 if ro:text+=bytes(up(tx,64)-tx)+parts[0][1]
 if dl:rw_data=next(p[1] for p in parts if p[0]==b'.data')
 else:rw_data=b''
 carrier=(b'CWP2'+struct.pack('<IIIII',0,rx,dl,mem,0) if dl or bs else b'CWP1'+struct.pack('<II',0,rx))+text+rw_data
 return packet,carrier,tail,offsets,want,objects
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
  hdr=24 if carrier[:4]==b'CWP2' else 12;rx=u32(carrier,8)
  dl,mem=struct.unpack_from('<II',carrier,12) if hdr==24 else (0,0)
  vs=rx+128;cr=up(vs,512);rw=0x2000+up(vs,4096);dr=up(dl,512)
  assert u32(pe,0x1b8)==vs and u32(pe,0x1c0)==cr and u32(pe,0xd0)==rw+up(mem,4096)
  assert len(pe)==0x600+cr+dr and pe[0x680:0x680+rx]==carrier[hdr:hdr+rx]
  assert pe[0x680+rx:0x600+cr]==bytes(cr-vs)
  assert pe[0x600+cr:0x600+cr+dl]==carrier[hdr+rx:]
  assert pe[0x600+cr+dl:]==bytes(dr-dl)
  if mem:assert struct.unpack_from('<IIII',pe,0x1e0)==(mem,rw,dr,0x600+cr if dl else 0)
 def build(packet,c):
  assert tool('cao-coff-multi-link',packet)==tool('cao-coff-provider',packet)==c
  pe=tool('cao-coff-pe-link',c);assert tool('cao-coff-build',packet)==pe;check_pe(pe,c);return pe
 for tx,ro,dl,bs in ((128,16,0,0),(65535,0,0,0),(65536,0,0,0),(65537,0,0,0),(64,65534,0,0),(64,65535,0,0),(64,0,65534,0),(64,0,65535,0),(64,0,0,65534),(64,0,0,65535),(128,0,0,16777219),(2097153,1048577,0,0),(2097153,1048577,1048579,16777219)):
  packet,c,tail,targets,want,objects=raw(tx,ro,dl,bs);pe=build(packet,c);execute(pe,want)
  if a.prior:
   valid=max(tx-5,ro,dl,bs)<=65534 and up(tx,64)+ro+up(dl,64 if bs else 1)+bs<=65536 if ro else max(tx-5,dl,bs)<=65534 and tx+up(dl,64 if bs else 1)+bs<=65536
   assert run(a.prior/'cao-coff-multi-link.exe',data=packet,want=0 if valid else 1)==(c if valid else b'')
  result['cases'].append({'text':tx,'rdata':ro,'data':dl,'bss':bs,'packet_bytes':len(packet),'objects':len(objects),'carrier_bytes':len(c),'pe_bytes':len(pe),'far_jump_offset':tail,'relocation_targets':targets,'size_of_image':u32(pe,0xd0),'exit':want,'sha256':sha(pe)})
 for size in (0x7fffc000,0x7fffc001):
  b,c,_,_,_,_=raw(128,0,0,size)
  if size==0x7fffc000:
   pe=build(b,c);assert u32(pe,0xd0)==0x7ffff000
   result['signed_image_boundary']={'bss_bytes':size,'file_bytes':len(pe),'size_of_image':u32(pe,0xd0),'executed':False,'one_byte_over_refused':True}
  else:
   for exe,inp in (('cao-coff-multi-link',b),('cao-coff-provider',b),('cao-coff-build',b),('cao-coff-pe-link',c)):tool(exe,inp,1)
 packet,carrier,tail,targets,want,objects=raw(2097153,1048577,1048579,16777219)
 arc=frame(objects[0],archive(*objects[1:]))
 actual=build(arc,carrier);execute(actual,want)
 assert actual==build(packet,carrier)
 result['selected_archive']={'packet_bytes':len(arc),'selected_members':len(objects)-1,'pe_bytes':len(actual),'exit':want,'exact_explicit_image':True}
 req=b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+packet
 lock=tool('cao-coff-lock-author',req);assert lock.endswith(packet)
 locked=tool('cao-coff-build-stdlib',lock);check_pe(locked,carrier);execute(locked,want)
 f=d/'app.cao';f.write_bytes(src);aa=d/'abi';aa.write_bytes(abi);oo=d/'obj';oo.write_bytes(packet)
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
 result['locked']={'lock_bytes':len(lock),'object_bytes':len(packet),'image_bytes':len(locked),'sha256':sha(locked),'exit':want,'file_managed_author_locked_replay_exact':True}

 # Separate manifest object records (not an externally packaged CMX).
 pk=reg/'app';(pk/'objects').mkdir()
 manifest=(pk/'cao.package').read_text()
 for i,raw_obj in enumerate(objects):
  key=f'member{i:02d}';(pk/'objects'/(key+'.obj')).write_bytes(raw_obj)
  manifest+=f'file\tobject\t{key}\t{sha(raw_obj)}\n'
 (pk/'cao.package').write_text(manifest,newline='\n')
 dd=d/'actual.dep';ll=d/'actual.lock';xx=d/'actual.exe'
 run(managed,'--fresh-managed',reg,ws,aa,dd,ll,xx)
 assert ll.read_bytes()==lock and xx.read_bytes()==locked;execute(xx.read_bytes(),want)
 for mode in ('reviewed-managed','replay'):
  out=d/('actual-'+mode+'.exe');run(managed,'--'+mode,*((reg,ws,aa,dd,ll,out) if mode=='reviewed-managed' else (ll,out)));assert out.read_bytes()==locked;execute(out.read_bytes(),want)
 result['locked']['manifest_declared_objects']=len(objects)
 # Invalid real spans and extreme signed arithmetic.
 def bad_member(idx,offset,value):
  q=list(objects);q[idx]=mut(q[idx],offset,value);return frame(*q)
 far=objects[1];rel=u32(far,44);sym=u32(far,8)
 for name,broken in {'packet_truncated':packet[:-1],'packet_appended':packet+b'X','packet_count_wrap':mut(packet,4,0xffffffff),'record_length_wrap':mut(packet,8,0xffffffff),'code_extent_wrap':bad_member(1,36,0xffffffff),'ro_extent_wrap':bad_member(2,36,0xffffffff),'rw_extent_wrap':bad_member(3,36,0xffffffff),'bss_extent_wrap':bad_member(4,36,0xffffffff),'signed_virtual_overflow':bad_member(4,36,0x7fffffff),'bad_relocation_end':bad_member(1,rel,0xffffffff),'bad_far_symbol':bad_member(1,sym+8,0xffffffff),'bad_ro_addend':bad_member(1,60+u32(far,rel),0x80000000)}.items():
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):tool(exe,broken,1)
  result['negative'].append(name)
 # A real valid CMX2 with DIR64, and the same graph with a large unrelated
 # selected RO contribution: CWP3 uses the same dynamic layout.
 ptr=obj([(b'.rdata',bytes(8),4,[(0,1,1)])],[(b'ptr',0,1,0,2),(b'far_func',0,0,0x20,2)])
 small,_,_,_,_,ss=raw(128,16,0,0);large,_,_,_,_,ls=raw(128,1048577,0,0)
 feature=lambda xs:b'CMX2'+frame(*xs,ptr)[4:]
 sc=tool('cao-coff-multi-link',feature(ss));assert sc[:4]==b'CWP3'
 feature_prior=Path(os.environ['CAO_WIN64_PRIOR']) if os.environ.get('CAO_WIN64_PRIOR') else a.prior
 if feature_prior:
  assert run(feature_prior/'cao-coff-multi-link.exe',data=feature(ss))==sc
  assert run(feature_prior/'cao-coff-build.exe',data=feature(ss))==tool('cao-coff-build',feature(ss))
  run(feature_prior/'cao-coff-multi-link.exe',data=feature(ls),want=1)
 wide=feature(ls);c=tool('cao-coff-multi-link',wide);assert c[:4]==b'CWP3' and c==tool('cao-coff-provider',wide)
 pe=tool('cao-coff-pe-link',c);assert pe==tool('cao-coff-build',wide);execute(pe,8)
 result['wide_aslr']={'packet_bytes':len(wide),'pe_bytes':len(pe),'image_bytes':u32(pe,0xd0),'exit':8}
 # Same BSS boundary as ordinary, minus the independently emitted relocation page.
 for size in (0x7fffb000,0x7fffb001):
  _,_,_,_,_,oset=raw(128,0,0,size);b=feature(oset)
  if size==0x7fffb000:
   c=tool('cao-coff-multi-link',b);pe=tool('cao-coff-pe-link',c);assert u32(pe,0xd0)==0x7ffff000 and pe==tool('cao-coff-build',b)
   bad=mut(c,16,u32(c,16)+1);tool('cao-coff-pe-link',bad,1)
  else:
   for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):tool(exe,b,1)
 result['negative'].append('ASLR_extra_page_signed_overflow')
 # Worst-case relocation-page packing: 256 individual page blocks of
 # twelve bytes each, plus RX and RW padding, must fit explicit tail room.
 def site_packet(n):
  p=obj([(b'.rdata',bytes(4096*(n-1)+8),4,[(4096*i,1,1) for i in range(n)])],
       [(b'page_ptr',0,1,0,2),(b'far_func',0,0,0x20,2)])
  _,_,_,_,_,oset=raw(129,0,513,0)
  return b'CMX2'+frame(*oset,p)[4:]
 b=site_packet(256);c=tool('cao-coff-multi-link',b);pe=tool('cao-coff-pe-link',c)
 assert pe==tool('cao-coff-build',b) and c==tool('cao-coff-provider',b)
 assert u32(c,20)==256 and u32(pe,0x134)==3072
 relsec=0x188+40*3;assert pe[relsec:relsec+8]==b'.reloc\0\0'
 rr=u32(pe,relsec+20);sites=struct.unpack_from('<256I',c,len(c)-1024)
 for i,site in enumerate(sites):
  pg,sz,entry,pad=struct.unpack_from('<IIHH',pe,rr+12*i)
  assert sz==12 and pg+(entry&4095)==site and entry>>12==10 and pad==0
 execute(pe,11)
 result['worst_case_relocation_tail']={'sites':256,'page_blocks':256,'relocation_bytes':3072,'pe_bytes':len(pe),'exit':11}
 b=site_packet(257);c=tool('cao-coff-multi-link',b);pe=tool('cao-coff-pe-link',c)
 assert u32(c,20)==257 and u32(pe,0x134)==3084 and pe==tool('cao-coff-build',b);execute(pe,11)
 result['beyond_old_site_limit']={'sites':257,'exit':11}

 tool('cao-coff-build-stdlib',mut(lock,len(lock)-9,lock[-9]^1,'B'),1)
 result['negative'].append('locked_tamper')
 if not native:
  for exe,b in (('cao-coff-multi-link',packet),('cao-coff-provider',packet),('cao-coff-pe-link',carrier),('cao-coff-build',packet)):
   tool(exe,b,1,{'CAO_PE_ALLOC_FAIL_ABOVE':'2097152'})
  result['negative'].append('allocation_failure')
  for exe in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
   tool(exe,packet,1,{'CAO_PE_ALLOC_FAIL_EXACT':str(len(carrier)+4096)})
  result['negative'].append('exact_image_allocation_failure')
result['previous_release_boundary_checked']=a.prior is not None
result['previous_feature_release_checked']=feature_prior is not None
a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
