#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Raw and CMX real relocations, long name exactness, archive and lock tests."""
import argparse,hashlib,json,os,struct,subprocess as sp,tempfile
from pathlib import Path
from name_fixtures import root,raw,grouped,nm,app,ret,comdat,recursive,many,frame,archive,imp,obj,u32
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path,required=True);p.add_argument('--prior',type=Path);a=p.parse_args()
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',root));dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
sha=lambda b:hashlib.sha256(b).hexdigest()
def mut(b,p,v,f='I'):
    b=bytearray(b);struct.pack_into('<'+f,b,p,v);return bytes(b)
result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'cases':[],'negative':[],'prior_checked':bool(a.prior)}
with tempfile.TemporaryDirectory() as td:
    d=Path(td);runner=[]
    if not native:
        h=d/'h';sp.run(['cc','-O2','-fPIE','-pie',root/'verification/fixtures/win64-coff-provider/pe-abi-harness.c','-o',h],check=True);runner=[h]
    def run(x,data=b'',want=0,extra=None,argv=()):
        with tempfile.TemporaryFile() as f:
            f.write(data);f.seek(0)
            r=sp.run([*runner,x,*argv],stdin=f,capture_output=True,env={**env,**(extra or {})},timeout=240)
        assert r.returncode==want,(str(x),r.returncode,r.stderr[:200],want)
        if want==1:assert not r.stdout
        return r.stdout
    def tool(x,data,want=0,extra=None):return run(dist/(x+'.exe'),data,want,extra)
    def exe(pe,want=42):
        f=d/'app.exe';f.write_bytes(pe);assert run(f,want=want)==b''
    def build(label,pkt,n,expected=None,rawpath=False,prior=True):
        c=tool('cao-coff-provider',pkt)
        if not rawpath:assert c==tool('cao-coff-multi-link',pkt)
        pe=tool('cao-coff-pe-link',c);assert pe==tool('cao-coff-build',pkt)
        exe(pe)
        if expected is not None:
            hdr=24 if c[:4]==b'CWP2' else 12
            assert c[hdr:hdr+u32(c,8)]==expected
        if a.prior and prior:
            if n<=63:
                assert c==run(a.prior/'cao-coff-provider.exe',pkt)
                assert pe==run(a.prior/'cao-coff-build.exe',pkt)
            else:run(a.prior/'cao-coff-provider.exe',pkt,1)
        result['cases'].append({'case':label,'name_length':n,'input_bytes':len(pkt),'carrier_bytes':len(c),'image_bytes':len(pe),'sha256':sha(pe),'exit':42})
        print(label,n,len(pkt),len(pe),flush=True)
        return c,pe
    for n in (9,31,32,63,64,65,1025,65537,1048577):
        for rw in (False,True):
            c,pe=build('raw-RW' if rw else 'raw-RX',raw(n,rw),n,rawpath=True)
            assert c[:4]==(b'CWP2' if rw else b'CWP1')
    for n in (9,63,64,65,1025,65537,1048577):
        e,h,code=grouped(n);pkt=frame(e,h);expected=bytearray(code+bytes.fromhex('b813000000c3b817000000c3'))
        struct.pack_into('<i',expected,5,len(code)-9);struct.pack_into('<i',expected,14,len(code)+6-18)
        c,pe=build('CMX-grouped',pkt,n,bytes(expected))
        assert (c,pe)==build('CMX-archive-grouped',frame(e,archive([h])),n,bytes(expected))
    # Genuine LLVM MC emits string-table offsets and section auxiliary
    # rows; reproduce the same lexical order without re-encoding input.
    ff=Path(__file__).resolve().parent/'objects'
    la,lp=(ff/'app.obj').read_bytes(),(ff/'provider.obj').read_bytes()
    llvm=build('LLVM-MC-actual-4097',frame(la,lp),4097)
    assert llvm==build('LLVM-MC-actual-archive-4097',frame(la,archive([lp])),4097)
    assert llvm[0].endswith(bytes.fromhex('b813000000c3b817000000c3'))
    # Recursive archive extraction, both row and section snapshot lifetime.
    e,w,h=recursive(65537)
    pair=build('recursive-explicit',frame(e,w,h),65537)
    assert pair==build('recursive-reverse-archive',frame(e,archive([h,w])),65537)
    # Same long COMDAT key and long section name coalesce, distinct tails
    # of names remain distinct. EXACT_MATCH compares relocation targets.
    key=nm(1025,b'K');section=nm(1025,b'C',b'.text$')
    e,_=app(key);c1=comdat(key,section)
    one=build('COMDAT-exact-single',frame(e,c1),1025)
    assert one==build('COMDAT-exact-duplicate',frame(e,c1,c1),1025)
    target_a,target_b=nm(1025,b'A'),nm(1025,b'B')
    jmp=comdat(key,section,target=target_a)
    build('COMDAT-exact-relocated-key',frame(e,jmp,jmp,ret(target_a,42)),1025)
    # Import length still fixed; ordinary long symbols sharing its prefix
    # must not accidentally be interpreted as a short-import index entry.
    longimp=nm(1025,b'X',b'__imp_abs')
    e,_=app(longimp)
    build('ordinary-name-import-prefix',frame(e,ret(longimp,42)),1025)
    # Many valid long local names, index reuse and no per-name-copy arena.
    for width in (63,65,257):
        build('CMX-many-locals',frame(many(4097,width),ret(b'benign',0)),width)
    # Malformed long names: exact duplicate, offset into string, invalid late
    # character, undefined suffix, long section aux mismatches and COMDAT.
    r=raw(1025);so=u32(r,8);nr=u32(r,12);st=so+18*nr;first=u32(r,so+18+4);second=u32(r,so+36+4)
    badraw={'interior-name':mut(r,so+18+4,first+1),'offset-beyond':mut(r,so+18+4,0xffffffff),
            'duplicate-long-symbol':mut(r,so+36+4,first),'late-invalid-character':mut(r,st+first+1024,ord('-'),'B'),
            'unterminated-table':r[:-1]+b'X'}
    for label,b in badraw.items():
        for name in ('cao-coff-provider','cao-coff-build'):tool(name,b,1)
        result['negative'].append(label)
    e,h,_=grouped(1025);so=u32(h,8);nr=u32(h,12);st=so+nr*18
    firstsec=int(h[20:28].rstrip(b'\0')[1:]);lastsec=int(h[60:68].rstrip(b'\0')[1:])
    # Valid pointers to section text differing only after a long shared prefix.
    aux1=u32(h,so+2*18+4);aux2=u32(h,so+4*18+4)
    invalid_section=mut(h,st+lastsec+1024,ord('-'),'B')
    bad={
        'section-offset-interior':h[:20]+('/'+str(firstsec+1)).encode().ljust(8,b'\0')+h[28:],
        'section-late-invalid':invalid_section,
        'section-aux-mismatch':mut(h,so+2*18+4,aux2),
        'long-symbol-missing-distinct-tail':frame(e,ret(nm(1025,b'A'),19),ret(nm(1025,b'C'),23)),
        'long-symbol-duplicate-external':frame(app(target_a)[0],ret(target_a,42),ret(target_a,42)),
        'comdat-section-different-tail':frame(app(key)[0],c1,comdat(key,nm(1025,b'D',b'.text$'))),
        'comdat-target-different-tail':frame(app(key)[0],jmp,comdat(key,section,target=target_b),ret(target_a,42),ret(target_b,42)),
        'long-import-prefix-unresolved':frame(app(longimp)[0],ret(b'benign',0),imp(b'abs',b'msvcrt.dll')),
        'unused-malformed-archive':frame(e,archive([h,invalid_section])),
    }
    for label,b in bad.items():
        pkt=b if b.startswith(b'CMX') else frame(e,b)
        for name in ('cao-coff-provider','cao-coff-multi-link','cao-coff-build'):tool(name,pkt,1)
        result['negative'].append(label)
    # Allocation failure at the exact dynamically allocated symbol/index size.
    if not native:
        pkt=frame(many(4097,257),ret(b'benign',0))
        for name in ('cao-coff-provider','cao-coff-multi-link','cao-coff-build'):
            tool(name,pkt,1,{'CAO_PE_ALLOC_FAIL_EXACT':str(8192*60)})
        result['negative'].append('actual-slice-symbol-array-allocation')
    # Real native declared-object/locked/reviewed+caolib path with long
    # cross-object names and section auxiliary rows inside ar.
    x,y,_=grouped(1025);xs=[x,archive([y])];pkt=frame(*xs)
    src=(root/'verification/fixtures/win64-coff-provider/stdlib-small.cao').read_bytes()
    abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
    req=b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+pkt
    lock=tool('cao-coff-lock-author',req);locked=tool('cao-coff-build-stdlib',lock);exe(locked)
    aa=d/'abi';aa.write_bytes(abi);of=d/'packet';of.write_bytes(pkt)
    reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True);(pkg/'objects').mkdir()
    lic=(root/'LICENSE').read_bytes();(pkg/'LICENSE').write_bytes(lic);(pkg/'fragments/main.cao').write_bytes(src)
    base=f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(src)}\n'
    records=''
    for j,b in enumerate(xs):
        name=f'part{j}';(pkg/'objects'/(name+'.obj')).write_bytes(b);records+=f'file\tobject\t{name}\t{sha(b)}\n'
    (pkg/'cao.package').write_text(base+records,newline='\n');(reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n',newline='\n')
    ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
    dep=d/'dep';lk=d/'lock';out=d/'managed.exe';managed=dist/'cao-workspace-build.exe'
    run(managed,argv=('--fresh-managed',reg,ws,aa,dep,lk,out));assert lk.read_bytes()==lock and out.read_bytes()==locked;exe(locked)
    for mode in ('reviewed-managed','replay'):
        out=d/(mode+'.exe');run(managed,argv=('--'+mode,*((reg,ws,aa,dep,lk,out) if mode=='reviewed-managed' else (lk,out))))
        assert out.read_bytes()==locked;exe(locked)
    (pkg/'cao.package').write_text(base,newline='\n')
    caolib=root/('win64/caolib.exe' if native else 'linux-x64/caolib');cd=d/'caolib.dep'
    q=sp.run([caolib,'deps-lock',reg,ws,cd],env=env,capture_output=True,timeout=180);assert q.returncode==0,q.stderr
    for mode in ('author','locked'):
        out=d/('caolib-'+mode+'.exe');params=(aa,of) if mode=='author' else (lk,)
        q=sp.run([caolib,'deps-exe',reg,ws,cd,sdk,out,'--win64-'+mode,*params,*([] if native else ['--runner',runner[0]])],env=env,capture_output=True,timeout=180)
        assert q.returncode==0,q.stderr;assert out.read_bytes()==locked;exe(locked)
    result['managed']={'name_length':1025,'archive_bytes':len(xs[1]),'lock_bytes':len(lock),'image_bytes':len(locked),'fresh_review_replay_caolib_exact':True,'exit':42}
    print('managed',result['managed'],flush=True)
a.receipt.write_text(json.dumps(result,indent=2)+'\n')
