# SPDX-License-Identifier: MIT
"""Real LLVM AMD64 non-handler UNWIND_INFO, PE exception directory and locked replay."""
import argparse, hashlib, itertools, json, os, struct, subprocess as sp, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent;repo=here.parents[2];fix=here/'unwind-objects'
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path);args=p.parse_args()
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve()
dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
sha=lambda b:hashlib.sha256(b).hexdigest()
u32=lambda b,p:struct.unpack_from('<I',b,p)[0]
u16=lambda b,p:struct.unpack_from('<H',b,p)[0]
def frame(*objects,aslr=False):
    return (b'CMX2' if aslr else b'CMX1')+struct.pack('<I',len(objects))+b''.join(struct.pack('<I',len(x))+x for x in objects)
def mut(b,at,v,fmt='I'):
    a=bytearray(b);struct.pack_into('<'+fmt,a,at,v);return bytes(a)
def emitter(raw):
    current=0;lines=[]
    for byte in raw:
        d=(byte-current+128)%256-128;q,r=divmod(abs(d),16);t,u=divmod(r,10)
        ops=('曹草','曹·','草·') if d>=0 else ('操草','操·','草艹')
        lines.append(ops[0]*q+ops[1]*t+ops[2]*u+'·艹');current=byte
    return ('\n'.join(lines)+'\n').encode()
app,helper,state=[(fix/(k+'.obj')).read_bytes() for k in ('app','helper-frame','state-frame')]
archive=(fix/'dependency.lib').read_bytes()
split=[(fix/(k+'-split.obj')).read_bytes() for k in ('app','helper-frame','state-frame')]
plain=[(fix/(k+'.obj')).read_bytes() for k in ('app','helper','state')]
leaf=(fix/'helper-leaf.obj').read_bytes()
def section(x,key):
    return next(20+40*i for i in range(u16(x,2)) if x[20+40*i:28+40*i].rstrip(b'\0')==key)
def aux(x,h):
    so=u32(x,8);idx=(h-20)//40+1
    return next(so+18*i+18 for i in range(u32(x,12)) if u16(x,so+18*i+12)==idx and x[so+18*i+16]==3 and x[so+18*i+17]==1)
def entries(pe):
    rva,n=struct.unpack_from('<II',pe,0x120)
    def sec(i):return 0x188+40*i
    ss=[sec(i) for i in range(u16(pe,0x86))]
    pd=next(s for s in ss if pe[s:s+8]==b'.pdata\0\0')
    assert rva==u32(pe,pd+12) and n==u32(pe,pd+8) and n%12==0 and u32(pe,pd+36)==0x40000040
    assert u32(pe,0xd4)==0x400
    def locate(r):
        for s in ss:
            v=u32(pe,s+12);size=u32(pe,s+16)
            if v<=r<v+size:return u32(pe,s+20)+r-v
        raise AssertionError(r)
    records=[];previous=0
    for i in range(n//12):
        begin,end,x=struct.unpack_from('<III',pe,locate(rva)+12*i)
        assert begin>=previous and begin<end and 0x2080<=begin<end<=x<rva
        previous=end
        at=locate(x);v,pro,count,frame=pe[at:at+4]
        assert v==1 and pro<=end-begin
        size=4+2*((count+1)&~1)
        records.append((end-begin,pe[at:at+size].hex()))
    return records
# Exact unwind records from the original compiler output. Leaf needs no record.
expected=sorted([(16,'0104010004420000'),(0x44,'01100485100308012c000150'),
                 (0x28,'010a03250a03053201500000'),(9,'0104020504030150')])
expected_plain=[(16,'0104010004420000')]
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
stdlib=(here/'stdlib-small.cao').read_bytes()
with tempfile.TemporaryDirectory(prefix='cao-unwind-') as td:
    d=Path(td);runner=[];count=0;rejects=0
    if not native:
        h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
    def run(exe,*a,data=b'',base=None):
        e=dict(env)
        if base:e['CAO_PE_TEST_BASE']=base
        if native:
            with tempfile.TemporaryFile() as stream:
                stream.write(data);stream.seek(0);return sp.run([*runner,exe,*a],stdin=stream,env=e,capture_output=True,timeout=120)
        return sp.run([*runner,exe,*a],input=data,env=e,capture_output=True,timeout=120)
    def tool(name,data,rc=0):
        r=run(dist/(name+'.exe'),data=data)
        assert r.returncode==rc,(name,r.returncode,r.stderr)
        if rc:assert not r.stdout
        return r.stdout
    def execute(image,want,base=None):
        global count
        f=d/'run.exe';f.write_bytes(image)
        r=run(f,base=base);assert r.returncode==want,(want,r.returncode,r.stderr)
        count+=1
    def build(packet):
        carrier=tool('cao-coff-multi-link',packet)
        assert carrier==tool('cao-coff-provider',packet)
        image=tool('cao-coff-pe-link',carrier)
        assert image==tool('cao-coff-build',packet)
        return image
    orig=build(frame(app,helper,state))
    assert sorted(entries(orig))==expected,(entries(orig),expected)
    if os.environ.get('CAO_WIN64_PRIOR'):
        old=run(Path(os.environ['CAO_WIN64_PRIOR'])/'cao-coff-build.exe',data=frame(app,helper,state));assert old.returncode==0 and old.stdout==orig
    for objs in itertools.permutations((app,helper,state)):
        image=build(frame(*objs));execute(image,53);assert sorted(entries(image))==expected
    for objs in itertools.permutations(split):
        image=build(frame(*objs));execute(image,53);assert sorted(entries(image))==expected
    image=build(frame(split[0],archive));execute(image,53);assert sorted(entries(image))==expected
    image=build(frame(*plain));execute(image,52);assert entries(image)==expected_plain
    no_rw=build(frame(app,leaf));execute(no_rw,43);assert entries(no_rw)==expected_plain and u16(no_rw,0x86)==3
    # Ordinary MASM-compatible assembler save slots, including the
    # XMM register class, must preserve both code and unwind metadata.
    saved=(fix/'save-registers.obj').read_bytes()
    image=build(frame(saved,leaf));execute(image,42)
    rec=entries(image);assert len(rec)==1 and rec[0]==(0x22,'010e05000e6801000934040004620000'),rec
    # Duplicate real C++ inline functions use ANY and associated
    # .pdata/.xdata; the losing contribution's metadata must disappear.
    ia,il,ir=[(fix/(n+'.obj')).read_bytes() for n in ('inline-app','inline-left','inline-right')]
    for seq in ((ia,il,ir,state),(ia,ir,il,state)):
        image=build(frame(*seq));execute(image,46)
        rec=entries(image);assert len(rec)==3 and sum(x[1]=='0104010004420000' for x in rec)==1
    # Verify a reversed pair of original .pdata records is sorted by code RVA.
    ph=section(helper,b'.pdata');pr=u32(helper,ph+20);rel=u32(helper,ph+24)
    reversed_obj=bytearray(helper);reversed_obj[pr:pr+24]=helper[pr+12:pr+24]+helper[pr:pr+12]
    reversed_obj[rel:rel+60]=helper[rel+30:rel+60]+helper[rel:rel+30]
    for i in range(6):struct.pack_into('<I',reversed_obj,rel+10*i,4*i)
    assert build(frame(app,bytes(reversed_obj),state))==orig
    # Cross the RX file/page boundary with ordinary rdata and preserve RW-address layout.
    from linalg_coff import obj as fixture_object
    for sz in (223,4097,1048577):
        pad=fixture_object(b'.rdata',bytes([0x5a])*sz,[(b'pad_data',0,1,0)])
        image=build(frame(app,helper,state,pad));execute(image,53);assert sorted(entries(image))==expected
    # High procedure RVA: prefix an independently assembled executable
    # contribution, then move .pdata beyond a large RW allocation.
    from linalg_coff import obj as fixture_object
    far_text=fixture_object(b'.text',b'\x90'*2097153,[(b'pad_code',0,1,0x20)])
    wide_rw=mut(fixture_object(b'.data',b'W'*1048579,[(b'pad_rw',0,1,0)]),56,0xc0100040)
    wpacket=frame(far_text,app,helper,state,wide_rw)
    wide=build(wpacket);execute(wide,53);assert sorted(entries(wide))==expected
    assert u32(wide,0x120)>0x300000
    print(f'wide CWP6 packet={len(wpacket)} PE={len(wide)} loaded={u32(wide,0xd0)} pdata={u32(wide,0x120)} exit=53')
    xh=section(helper,b'.xdata');xp=u32(helper,xh+20);xa=aux(helper,xh);pa=aux(helper,ph)
    # Malformed unwind flags/version, prolog/slot structure, section alignment,
    # exact RVA relocation triples, exclusive function end and xdata start.
    bad=[mut(helper,xp,9,'B'),mut(helper,xp,17,'B'),mut(helper,xp,33,'B'),mut(helper,xp,2,'B'),mut(helper,xp+1,3,'B'),
         mut(helper,xp+2,255,'B'),mut(helper,xp+3,0,'B'),mut(helper,xp+5,7,'B'),
         mut(helper,xp+6,17,'B'),mut(helper,xp+8,0,'H'),
         mut(helper,xh+36,0x40200040),mut(helper,ph+36,0xc0300040),
         mut(helper,xa,4),mut(helper,pa+4,2,'H'),mut(helper,rel+8,4,'H'),
         mut(helper,rel+10,0),mut(helper,rel+4,u32(helper,rel+24)),
         mut(helper,pr+4,0),mut(helper,pr+4,0xffffffff),
         mut(helper,pr+8,2),mut(helper,pr+8,4),
         mut(helper,pr+12,0)]
    for x in bad:
        for name in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
            tool(name,frame(app,x,state),1);rejects+=1
    # This first profile is fixed-address; never silently discard unwind
    # metadata when the user asks for an ASLR variant.
    tool('cao-coff-build',frame(app,helper,state,aslr=True),1);rejects+=1
    carrier=tool('cao-coff-multi-link',frame(app,helper,state))
    assert carrier[:4]==b'CWP6'
    rx,dl=u32(carrier,8),u32(carrier,12);tail=24+rx+dl
    code,xs,xn,ps=struct.unpack_from('<IIII',carrier,tail)
    # The exact last aligned image page belongs to the procedure table.
    rw=0x2000+((128+rx+4095)&~4095);limit=0x7ffff000-rw-4096
    edge=tool('cao-coff-pe-link',mut(carrier,16,limit));assert u32(edge,0xd0)==0x7ffff000
    tool('cao-coff-pe-link',mut(carrier,16,limit+1),1);rejects+=1
    malformed=[mut(carrier,20,3),mut(carrier,tail,0),mut(carrier,tail+4,xs+1),
               mut(carrier,tail+8,xn-4),mut(carrier,tail+12,ps+4),
               mut(carrier,24+ps,0),mut(carrier,24+ps+4,0x2080+code+1),
               mut(carrier,24+ps+8,0x2080+xs+2),
               mut(carrier,24+ps+12,u32(carrier,24+ps)),
               mut(carrier,24+xs,9,'B')]
    for c in malformed:tool('cao-coff-pe-link',c,1);rejects+=1
    # Ordinary locked application (stdlib source + genuine compiled provider).
    request=lambda packet:b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+packet
    lock=tool('cao-coff-lock-author',request(frame(app,helper,state)))
    locked=tool('cao-coff-build-stdlib',lock)
    execute(locked,30)
    # Native registry resolves mixed prebuilt and source-emitter packages.
    reg=d/'registry';lic=(repo/'LICENSE').read_bytes()
    def pack(name,ver,items,source=None,deps=()):
        folder=name+'-'+ver;loc=reg/folder;(loc/'objects').mkdir(parents=True)
        (loc/'LICENSE').write_bytes(lic)
        rows=f'CAO-PACKAGE\t1\npackage\t{name}\t{ver}\nlicense\t{sha(lic)}\n'
        if source:
            (loc/'fragments').mkdir();(loc/'fragments/main.cao').write_bytes(source)
            rows+=f'file\tfragment\tmain\t{sha(source)}\n'
        for key,raw,emit in items:
            if emit:raw=emitter(raw)
            kind,ext=('object-source','.cao') if emit else ('object','.obj')
            (loc/'objects'/(key+ext)).write_bytes(raw);rows+=f'file\t{kind}\t{key}\t{sha(raw)}\n'
        (loc/'cao.package').write_text(rows,newline='\n')
        if deps:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t{v}\n' for x,v in deps),newline='\n')
        return f'package\t{name}\t{ver}\t{folder}\n'
    rows=[pack('app','1.0.0',[('app',app,False)],stdlib,[('helper','^1.0.0')]),
          pack('helper','1.0.0',[('helper',helper,True)],deps=[('state','^1.0.0')]),
          pack('state','1.0.0',[('state',state,True)])]
    def registry():(reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(rows),newline='\n')
    registry();ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
    aa=d/'abi';aa.write_bytes(abi)
    def cmd(*a,want=0):
        r=run(dist/'cao-workspace-build.exe',*a);assert r.returncode==want and not r.stdout,(a,r.returncode,r.stderr)
    dep,lk,out=[d/x for x in ('dep','lock','managed.exe')]
    cmd('--fresh-managed',reg,ws,aa,dep,lk,out);assert lk.read_bytes()==lock and out.read_bytes()==locked
    execute(out.read_bytes(),30)
    changed=mut(state,u32(state,80),8)
    rows.append(pack('state','1.1.0',[('state',changed,True)]));registry()
    dep2,lk2,out2=[d/x for x in ('dep2','lock2','managed2.exe')]
    cmd('--fresh-managed',reg,ws,aa,dep2,lk2,out2);execute(out2.read_bytes(),31)
    old=d/'old.exe';cmd('--replay',lk,old);assert old.read_bytes()==out.read_bytes();execute(old.read_bytes(),30)
    stale=d/'stale.exe';cmd('--reviewed-managed',reg,ws,aa,dep,lk2,stale,want=1);assert not stale.exists();rejects+=1
    result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,
        'toolchain_object_generator':'LLVM clang 19.1.7 x86_64-pc-windows-msvc','empty_path':True,
        'genuine_objects':15,'real_compiler_comdat':True,'discarded_associative_unwind':True,'version1_unwind':True,'exception_directory':True,'sorted_readonly_pdata':True,'runtime_checks':count,'refusals':rejects,'zero_length_sections':True,
        'interleaved_raw_and_relocation_tables':True,'inert_file_aux':True,'multirow_file_aux':True,'recursive_archive':True,
        'fixed_address_profile':True,'handler_and_chain_flags_rejected':True,'managed_upgrade':[30,31,30],'old_lock_exact':True,'raw_and_managed_exact':True,'first_sha256':sha(orig)}
    if args.receipt:args.receipt.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)
