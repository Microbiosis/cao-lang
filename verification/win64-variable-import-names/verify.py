#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Variable CWP9/CWPA import records, exact independent raw and PE oracles."""
import argparse,os,struct,subprocess as sp,tempfile,json,hashlib
from pathlib import Path
from name_fixtures import root,make,generate,frame,archive,imp,real,genuine,cmx,nm,dll,names,real_long,obj
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path,required=True);p.add_argument('--prior',type=Path);args=p.parse_args()
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',root));dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
else:env['CAO_PE_TEST_SYNTHETIC_IMPORTS']='1'
u32=lambda b,p:struct.unpack_from('<I',b,p)[0]
u64=lambda b,p:struct.unpack_from('<Q',b,p)[0]
sha=lambda b:hashlib.sha256(b).hexdigest()
def mut(b,p,v,fmt='I'):
    b=bytearray(b);struct.pack_into('<'+fmt,b,p,v);return bytes(b)
def carrier_records(c):
    rx,dl,mem,count=struct.unpack_from('<4I',c,8);off=24+rx+dl
    assert len(c)==off+4*count
    both=c[:4]==b'CWPA'
    if both:ns,n=struct.unpack_from('<II',c,off);off+=8+4*ns
    else:n=u32(c,off);off+=4
    rec=[];loc=[]
    for j in range(n):
        loc.append(off)
        a,b,o=struct.unpack_from('<III',c,off);raw=12+a+b;end=off+((raw+3)&~3)
        assert end<=len(c) and c[off+raw:end]==bytes(end-off-raw)
        rec.append((o if o else c[off+12:off+12+a],c[off+12+a:off+12+a+b]));off=end
    assert off==len(c)
    return rec,loc
def pe_check(pe,expected,both):
    n=len(expected)
    secs=[]
    for i in range(pe[0x86]):
        name,vs,va,raw,off,*_=struct.unpack_from('<8s8I',pe,0x188+40*i)
        secs.append((name.rstrip(b'\0'),vs,va,raw,off))
    assert secs[0][0]==b'.idata' and secs[0][2]==0x1000
    assert secs[1][0]==b'.text' and secs[1][2]==u32(pe,0xa8)==u32(pe,0xac)
    assert secs[1][2]==0x1000+(secs[0][1]+4095)//4096*4096
    assert secs[0][4]==0x400 and secs[1][4]==0x400+secs[0][3]
    assert len(pe)==max(off+raw for _,_,_,raw,off in secs)
    def at(r):
        for _,vs,va,raw,off in secs:
            if va<=r<va+min(vs,raw):return off+r-va
        raise AssertionError(hex(r))
    def z(r):return pe[at(r):].split(b'\0',1)[0]
    directory,size,ia,isz=[u32(pe,p) for p in (0x110,0x114,0x168,0x16c)]
    assert ia==0x1080 and isz==160+16*n and size==20*(3+n) and directory==0x11c0+32*n
    iltbase=0x1120+16*n+160
    for i,(name,dllname) in enumerate(expected):
        ilt,stamp,chain,dr,slot=struct.unpack_from('<5I',pe,at(directory+40+20*i))
        assert (ilt,stamp,chain,slot)==(iltbase+16*i,0,0,0x1120+16*i)
        val=u64(pe,at(slot));assert val==u64(pe,at(ilt)) and u64(pe,at(slot+8))==u64(pe,at(ilt+8))==0
        assert z(dr)==dllname
        if isinstance(name,int):assert val==0x8000000000000000|name
        else:assert z(val+2)==name
    assert pe[at(directory+40+20*n):at(directory+40+20*n)+20]==bytes(20)
    if both:assert secs[-1][0]==b'.reloc' and u32(pe,0x130)==secs[-1][2]
    return {'idata_bytes':secs[0][1],'text_rva':secs[1][2],'image_bytes':u32(pe,0xd0)}
receipt={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'cases':[],'negative':[],'prior_checked':bool(args.prior)}
with tempfile.TemporaryDirectory() as td:
    d=Path(td);runner=[]
    if not native:
        h=d/'runner';sp.run(['cc','-O2','-fPIE','-pie',root/'verification/fixtures/win64-coff-provider/pe-abi-harness.c','-o',h],check=True);runner=[h]
    def run(x,data=b'',want=0,extra=None,argv=()):
        with tempfile.TemporaryFile() as f:
            f.write(data);f.seek(0)
            r=sp.run([*runner,x,*argv],stdin=f,capture_output=True,env={**env,**(extra or {})},timeout=240)
        assert r.returncode==want,(str(x),r.returncode,r.stderr[:300],want)
        if want==1:assert not r.stdout
        return r.stdout
    def tool(x,data,want=0,extra=None):return run(dist/(x+'.exe'),data,want,extra)
    def exe(pe,both):
        f=d/'app.exe';f.write_bytes(pe)
        for base in (None,) if native else ('preferred','alternate') if both else ('preferred',):
            assert run(f,want=42,extra={'CAO_PE_TEST_BASE':base} if base else {})==b''
    def build(label,pkt,expected,both,variable=True,oldvalid=False):
        c=tool('cao-coff-multi-link',pkt)
        assert c==tool('cao-coff-provider',pkt);pe=tool('cao-coff-pe-link',c);assert pe==tool('cao-coff-build',pkt)
        if variable:
            assert c[:4]==(b'CWPA' if both else b'CWP9')
            actual,loc=carrier_records(c);assert actual==expected
        else:assert c[:4]==(b'CWP8' if both else b'CWP7')
        metrics=pe_check(pe,expected,both);exe(pe,both)
        if args.prior:
            if oldvalid:
                assert run(args.prior/'cao-coff-multi-link.exe',pkt)==c
                assert run(args.prior/'cao-coff-build.exe',pkt)==pe
            else:run(args.prior/'cao-coff-multi-link.exe',pkt,1)
        receipt['cases'].append({'case':label,'selected':len(expected),'packet_bytes':len(pkt),'carrier_bytes':len(c),'PE_bytes':len(pe),'sha256':sha(pe),**metrics,'exit':42})
        print(label,len(expected),len(pkt),len(pe),metrics,flush=True)
        return c,pe
    for both in (False,True):
        pkt,want=genuine(both);direct=build('real-export-32-'+str(both),pkt,want,both)
        rows=[(real_long,b'kernel32.dll',0),(b'GetCurrentThreadId',b'kernel32.dll',0)]
        m,h,_=generate(rows,both,False)
        lib=(Path(__file__).resolve().parent/'objects/kernel32-long.lib').read_bytes()
        assert direct==build('LLVM-dlltool-export-32-'+str(both),cmx(m,h,lib,both=both),want,both)
    if native:
        args.receipt.write_text(json.dumps(receipt,indent=2)+'\n');raise SystemExit(0)
    # Previous compact expanded profile for 31-byte symbols/DLLs, and
    # independent transitions across each 31/32 boundary.
    for s,dn in ((31,31),(32,31),(31,32),(32,32),(33,33),(1025,65),(65537,1025),(1048577,65)):
        n=7 if s<=33 else 2;m,h,i,expected=make(n,s,dn,True,True)
        wide=s>31 or dn>31
        build(f'length-{s}-{dn}',cmx(m,h,*i),expected,True,wide,not wide)
    m,h,i,want=make(2,65,65537,False)
    build('long-DLL-fixed',cmx(m,h,*i,both=False),want,False)
    # Actual 4097 selected imports and archive with variable records;
    # high direct thunk, high IAT and shifted data/ASLR claims.
    n=4097;m,h,i,want=make(n,65,32,True,True)
    direct=build('4097-explicit',cmx(m,h,*i),want,True)
    assert direct==build('4097-archive',cmx(m,h,archive(i)),want,True)
    # Both spellings of long alias, exact case and common prefix.
    rows=[(nm(129,b'A'),dll(65),0),(nm(129,b'a'),dll(65),0),(nm(129,b'AX'),dll(65),0),(nm(129,b'A'),dll(65),0)]
    m,h,i=generate(rows,True,True);want=[(x,y.lower()) for x,y,_ in rows[:-1]]
    pair=build('case-prefix-IAT-direct-alias',cmx(m,h,*i[:-1]),want,True)
    assert pair==build('long-alias-archive',cmx(m,h,archive(i[:-1])),want,True)
    # Long data import executes genuine IAT-based load/store. Direct
    # function thunks remain disallowed for IMPORT_DATA.
    for ordinal in (0,60000):
        name=nm(65,b'X',b'probe_data_');lib=nm(61,b'X',b'cao-test-data')+b'.dll'
        code=bytes.fromhex('488b0500000000c7002a0000008b00c3')
        m=obj([(b'.text',code,1,[(3,1,4)])],[(b'cao_pfn',0,1,0x20,2),(b'__imp_'+name,0,0,0,2)])
        h=obj([(b'.text',b'\xc3',1,[])],[(b'benign',0,1,0x20,2)])
        i=imp(name,lib,1 if ordinal else 5,ordinal)
        build('long-data-IAT-'+str(ordinal),cmx(m,h,i,both=False),[(ordinal or name,lib.lower())],False)
        bad=obj([(b'.text',bytes.fromhex('e900000000'),1,[(1,1,4)])],[(b'cao_pfn',0,1,0x20,2),(name,0,0,0x20,2)])
        for toolname in ('cao-coff-multi-link','cao-coff-build','cao-coff-provider'):tool(toolname,cmx(bad,h,i,both=False),1)
        receipt['negative'].append('direct-data-thunk-'+str(ordinal))
    # ADDR64 to actual synthesized long function thunk at a shifted
    # address, called via RW pointer after the DIR64 relocation.
    name=nm(65537);lib=dll(65).lower()
    code=bytes.fromhex('4883ec28ff15000000004883c428c3')
    m=obj([(b'.text',code,1,[(6,1,4)]),(b'.data',bytes(8),4,[(0,2,1)])],
          [(b'cao_pfn',0,1,0x20,2),(b'pointer',0,2,0,3),(name,0,0,0x20,2)])
    h=obj([(b'.text',b'\xc3',1,[])],[(b'benign',0,1,0x20,2)])
    build('long-import-thunk-DIR64',cmx(m,h,imp(name,lib)),[(name,lib)],True)
    # A long ordinal alias is not serialized when DLL names are short.
    rows=names(7,31,12);rows[1]=(nm(1025),rows[1][1],0)
    m,h,i=generate(rows,True,True,True);want=[(1000+j if j%2 else x,y) for j,(x,y,_) in enumerate(rows)]
    build('long-ordinal-alias-fixed-record',cmx(m,h,*i),want,True,False)
    # Same ordinal distinct long normalized DLLs, duplicate same DLL
    # case normalization and explicit archive pin semantics.
    rows=[(nm(65,b'A'),dll(65,b'A'),0),(nm(65,b'B'),dll(65,b'B'),0),(nm(65,b'C'),dll(65,b'C'),0),(nm(65,b'D'),dll(65,b'D'),0)]
    m,h,i=generate(rows,True,True,True);i[1]=mut(i[1],16,65535,'H');i[3]=mut(i[3],16,65535,'H')
    want=[(x if j%2==0 else 65535,y.lower()) for j,(x,y,_) in enumerate(rows)]
    pair=build('ordinal-different-long-DLLs',cmx(m,h,*i),want,True)
    assert pair==build('ordinal-archive-and-explicit-pin',cmx(m,h,i[0],archive([i[0],*i[1:]])),want,True)
    for label,pkt in [
        ('same-symbol-different-DLL',cmx(m,h,*i,imp(rows[0][0],dll(65,b'Z')))),
        ('same-ordinal-normalized-DLL',cmx(m,h,*i,imp(nm(65,b'Q'),rows[1][1].lower(),0,65535))),
        ('missing-selected',cmx(m,h,*i[:-1])),
        ('duplicate-archive-demand',cmx(m,h,archive(i+[i[0]]))),
        ('invalid-late-export-char',cmx(m,h,*i[:-1],imp(nm(65,b'-'),rows[-1][1]))),
        ('invalid-long-DLL-dot',cmx(m,h,*i[:-1],imp(rows[-1][0],dll(65,b'.')))),
    ]:
        for name in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):tool(name,pkt,1)
        receipt['negative'].append(label)
    c,pe=pair;actual,loc=carrier_records(c);tail=24+u32(c,8)+u32(c,12)
    duplicate_name=bytearray(c);duplicate_name[loc[2]+12:loc[2]+12+65]=duplicate_name[loc[0]+12:loc[0]+12+65]
    # Exact independent metadata length/ordinal/name/padding checks.
    for label,b in [
        ('truncate',c[:-1]),('trailing-byte',c+b'X'),
        ('count-overflow',mut(c,20,0xffffffff)),('incorrect-import-count',mut(c,tail+4,3)),('symbol-length-overrun',mut(c,loc[0],0xffffffff)),
        ('DLL-length-overrun',mut(c,loc[0]+4,0xffffffff)),('named-with-ordinal',mut(c,loc[0]+8,1)),
        ('ordinal-zero-without-name',mut(c,loc[1]+8,0)),('ordinal-overflow',mut(c,loc[1]+8,65536)),
        ('uppercase-DLL',mut(c,loc[0]+12+len(rows[0][0]),ord('C'),'B')),
        ('invalid-late-name',mut(c,loc[0]+12+len(rows[0][0])-1,ord('-'),'B')),
        ('nonzero-pad',mut(c,loc[1]+12+len(rows[1][1]),1,'B')),
        ('duplicate-ordinal-DLL',c[:loc[3]]+c[loc[1]:loc[2]]+c[loc[3]+(loc[2]-loc[1]):]),
        ('duplicate-name-distinct-DLL',duplicate_name),('old-profile-magic',b'CWP8'+c[4:]),
    ]:
        tool('cao-coff-pe-link',b,1);receipt['negative'].append(label)
    # Deny actual new allocations (48-byte Import, 24-byte ImportKey).
    m,h,i,want=make(257,65,65,True,True);pkt=cmx(m,h,*i);c=tool('cao-coff-multi-link',pkt)
    for name in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
        tool(name,pkt,1,{'CAO_PE_ALLOC_FAIL_EXACT':str((257+128)*24)})
    tool('cao-coff-pe-link',c,1,{'CAO_PE_ALLOC_FAIL_EXACT':str(257*24)})
    tool('cao-coff-pe-link',c,1,{'CAO_PE_ALLOC_FAIL_EXACT':str(257*32)})
    receipt['negative']+=['producer-index-allocation','writer-index-allocation','writer-validated-view-allocation']
    # Exact normalized DLL allocation and actual prefix scratch allocation
    # beyond the compact 38-byte stack fast path.
    m,h,i,_=make(2,65,65537,False)
    tool('cao-coff-multi-link',cmx(m,h,*i,both=False),1,{'CAO_PE_ALLOC_FAIL_EXACT':'65537'})
    m,h,i,_=make(2,65537,65)
    tool('cao-coff-multi-link',cmx(m,h,archive(i)),1,{'CAO_PE_ALLOC_FAIL_EXACT':'65543'})
    receipt['negative']+=['normalized-long-DLL-allocation','long-prefixed-archive-allocation']
    # Archive, native lock and managed entry, including reviewed/replay
    # and the public caolib path using variable records.
    m,h,i,want=make(7,1025,65,True,True);xs=[m,h,archive(i)];pkt=cmx(*xs)
    build('managed-variable-archive',pkt,want,True)
    src=(root/'verification/fixtures/win64-coff-provider/stdlib-small.cao').read_bytes()
    abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
    req=b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+pkt
    lock=tool('cao-coff-lock-author',req);locked=tool('cao-coff-build-stdlib',lock);exe(locked,True)
    aa=d/'abi';aa.write_bytes(abi);of=d/'packet';of.write_bytes(pkt)
    reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True);(pkg/'objects').mkdir()
    lic=(root/'LICENSE').read_bytes();(pkg/'LICENSE').write_bytes(lic);(pkg/'fragments/main.cao').write_bytes(src)
    base=f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(src)}\n'
    rows=''
    for j,b in enumerate(xs):
        name=f'part{j}';(pkg/'objects'/(name+'.obj')).write_bytes(b);rows+=f'file\tobject\t{name}\t{sha(b)}\n'
    (pkg/'cao.package').write_text(base+rows,newline='\n');(reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n',newline='\n')
    ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nimage\taslr\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
    dep=d/'dep';lk=d/'lock';out=d/'managed.exe';managed=dist/'cao-workspace-build.exe'
    run(managed,argv=('--fresh-managed',reg,ws,aa,dep,lk,out));assert lk.read_bytes()==lock and out.read_bytes()==locked;exe(locked,True)
    for mode in ('reviewed-managed','replay'):
        out=d/(mode+'.exe');run(managed,argv=('--'+mode,*((reg,ws,aa,dep,lk,out) if mode=='reviewed-managed' else (lk,out))))
        assert out.read_bytes()==locked;exe(locked,True)
    (pkg/'cao.package').write_text(base,newline='\n');ws.write_text(ws.read_text().replace('image\taslr\n',''))
    caolib=root/'linux-x64/caolib';cd=d/'caolib.dep'
    q=sp.run([caolib,'deps-lock',reg,ws,cd],env=env,capture_output=True,timeout=180);assert q.returncode==0,q.stderr
    for mode in ('author','locked'):
        out=d/('caolib-'+mode+'.exe');params=(aa,of) if mode=='author' else (lk,)
        q=sp.run([caolib,'deps-exe',reg,ws,cd,sdk,out,'--win64-'+mode,*params,'--runner',runner[0]],env=env,capture_output=True,timeout=180)
        assert q.returncode==0,q.stderr;assert out.read_bytes()==locked;exe(locked,True)
    receipt['managed']={'name_length':1025,'DLL_length':65,'archive_bytes':len(xs[2]),'lock_bytes':len(lock),'image_bytes':len(locked),'fresh_review_replay_caolib_exact':True,'exit':42}
    print('managed',receipt['managed'],flush=True)
args.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
