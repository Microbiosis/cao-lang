#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exact selected-name/ordinal indices preserve wire order and archive demand."""
import argparse, hashlib, json, os, random, struct, subprocess as sp, sys, tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'verification/win64-import-capacity'))
from fixtures import generate,frame,archive,packet,real_packet,real,imp
p=argparse.ArgumentParser();p.add_argument('--receipt',required=True,type=Path);p.add_argument('--prior',type=Path);args=p.parse_args()
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',root));dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
else:env['CAO_PE_TEST_SYNTHETIC_IMPORTS']='1'
sha=lambda b:hashlib.sha256(b).hexdigest()
u32=lambda b,off:struct.unpack_from('<I',b,off)[0]
def mutate(b,off,v,fmt='H'):
    b=bytearray(b);struct.pack_into('<'+fmt,b,off,v);return bytes(b)
def cmx(*xs,both=True):return (b'CMX2' if both else b'CMX1')+frame(*xs)[4:]
def named(n):return [(f'probe_{i:05}'.encode(),b'cao-test.dll',0) for i in range(n)]
result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'prior_checked':bool(args.prior),'cases':[],'negative':[]}
with tempfile.TemporaryDirectory() as td:
    d=Path(td);runner=[]
    if not native:
        h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',root/'verification/fixtures/win64-coff-provider/pe-abi-harness.c','-o',h],check=True);runner=[h]
    def run(exe,pkt=b'',want=0,extra=None,argv=()):
        with tempfile.TemporaryFile() as f:
            f.write(pkt);f.seek(0)
            r=sp.run([*runner,exe,*argv],stdin=f,env={**env,**(extra or {})},capture_output=True,timeout=240)
        assert r.returncode==want,(str(exe),r.returncode,r.stderr[:300],want)
        if want==1:assert not r.stdout
        return r.stdout
    def tool(name,pkt,want=0,extra=None):return run(dist/(name+'.exe'),pkt,want,extra)
    def exe(pe,both):
        e=d/'app.exe';e.write_bytes(pe)
        for base in (None,) if native else ('preferred','alternate') if both else ('preferred',):
            assert run(e,want=42,extra={'CAO_PE_TEST_BASE':base} if base else {})==b''
    def build(label,pkt,both,record=True,prior=True):
        carrier=tool('cao-coff-multi-link',pkt)
        assert carrier==tool('cao-coff-provider',pkt)
        pe=tool('cao-coff-pe-link',carrier)
        assert pe==tool('cao-coff-build',pkt)
        if args.prior and prior:
            assert carrier==run(args.prior/'cao-coff-multi-link.exe',pkt)
            assert pe==run(args.prior/'cao-coff-build.exe',pkt)
            assert pe==run(args.prior/'cao-coff-pe-link.exe',carrier)
        exe(pe,both)
        if record:
            result['cases'].append({'case':label,'packet_bytes':len(pkt),'carrier_bytes':len(carrier),'pe_bytes':len(pe),'sha256':sha(pe),'exit':42})
            print(label,len(pkt),len(carrier),len(pe),sha(pe),flush=True)
        return carrier,pe
    for both in (False,True):build('real-seven-'+str(both),real_packet(both),both)
    # Legacy compact named import layout still byte-identical.
    for n in (1,3,6):
        names=list(real[:n])
        if n==6:names[-1],names[-2]=names[-2],names[-1]
        m,h,i=generate(names,False,False);build('compact-'+str(n),cmx(m,h,*i,both=False),False)
    if native:
        args.receipt.write_text(json.dumps(result,indent=2)+'\n');raise SystemExit(0)
    for n in (7,257,4097,16385):
        m,h,i=generate(named(n),True,True,True)
        baseline=build('explicit-'+str(n),cmx(m,h,*i),True)
        if n<=16385:
            assert baseline==build('archive-'+str(n),cmx(m,h,archive(i)),True)
    # The sorted lookup index is not a sort of the emitted IAT. Preserve
    # selection order for reverse and shuffled input and member order.
    n=1025;m,h,i=generate(named(n),True,True,True)
    canonical=build('ordered-1025',cmx(m,h,*i),True)
    for name,order in [('reverse',list(reversed(i))),('shuffle',random.Random(8675309).sample(i,len(i)))]:
        direct=build(name+'-explicit',cmx(m,h,*order),True)
        assert direct==build(name+'-archive',cmx(m,h,archive(order)),True)
        assert direct!=canonical # equal cohort, different emitted slot order
        c=direct[0];off=24+u32(c,8)+u32(c,12);off+=8+4*u32(c,off)
        expected=[]
        for x in order:
            a,b=x[20:-1].split(b'\0');o=struct.unpack_from('<H',x,16)[0]
            expected.append((b'\xff'+struct.pack('<H',o)+bytes(29) if o else a.ljust(32,b'\0'))+b.lower().ljust(32,b'\0'))
        assert c[off:]==b''.join(expected)
    # Exact shared spelling, prefix/case differences, 31-byte names,
    # one named IAT call and a direct call to the very same selected name.
    names=[(b'probe_a',b'cao-test.dll',0),(b'probe_A',b'cao-test.dll',0),(b'probe_a0',b'cao-test.dll',0),
           (b'probe_a00',b'cao-test.dll',0),(b'probe_000',b'cao-test.dll',0),(b'probe_0000',b'cao-test.dll',0),
           (b'probe_'+b'z'*25,b'cao-test.dll',0),(b'probe_a',b'cao-test.dll',0)]
    m,h,i=generate(names,True,True);dual=build('exact-case-prefix-dual-spelling',cmx(m,h,*i[:-1]),True)
    assert dual==build('dual-archive',cmx(m,h,archive(i[:-1])),True)
    # Same ordinal in different normalized DLLs is not a duplicate.
    names=named(9);names[3]=(names[3][0],b'CAO-TEST2.DLL',0)
    m,h,i=generate(names,True,True,True)
    i[1]=mutate(i[1],16,65535);i[3]=mutate(i[3],16,65535)
    carr,pe=build('same-ordinal-distinct-DLLs',cmx(m,h,*i),True)
    assert (carr,pe)==build('same-ordinal-distinct-DLLs-archive',cmx(m,h,archive(i)),True)
    # Explicit pin wins by symbol/alias, even when the archive contains
    # multiple copies of it; unused duplicate candidates are inert. They
    # still must be structurally valid and demanded duplicate rows fail.
    m,h,i=generate(named(257),True,True,True)
    direct=build('pinned-baseline',cmx(m,h,*i),True)
    extra=imp(b'probe_unused',b'cao-test.dll')
    assert direct==build('explicit-pin-and-unused-duplicate',cmx(m,h,i[0],archive([i[0],i[0],extra,extra,*i[1:]])),True)
    for label,pkt in [
        ('duplicate-symbol-across-DLLs',cmx(m,h,*i,imp(b'probe_00000',b'cao-test2.dll'))),
        ('duplicate-ordinal-case-normalized',cmx(m,h,*i,imp(b'probe_alias',b'CAO-TEST.DLL',0,1001))),
        ('duplicate-demanded-archive',cmx(m,h,archive(i+[i[0]]))),
        ('duplicate-demanded-ordinal-archive',cmx(m,h,archive([*i[:3],mutate(i[3],16,1001),*i[4:]]))),
        ('malformed-unused-archive',cmx(m,h,archive(i+[mutate(extra,18,7)]))),
        ('missing-last',cmx(m,h,*i[:-1])),
    ]:
        for name in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):tool(name,pkt,1)
        result['negative'].append(label)
    # Independently validated CWP8 name/ordinal keys, even for nonadjacent
    # records and different DLL spelling. Record order remains untouched.
    c=bytearray(direct[0]);off=24+u32(c,8)+u32(c,12);off+=8+4*u32(c,off)
    a=bytearray(c);a[off+256*64:off+256*64+32]=a[off:off+32]
    a[off+256*64+32:off+257*64]=b'cao-test2.dll'.ljust(32,b'\0')
    tool('cao-coff-pe-link',a,1);result['negative'].append('writer-named-key-across-DLLs')
    a=bytearray(c);a[off+255*64:off+256*64]=a[off+64:off+128]
    tool('cao-coff-pe-link',a,1);result['negative'].append('writer-ordinal-DLL-key')
    # Probe genuinely new allocations, not an unrelated existing quota.
    key_bytes=(257+128)*16
    for name in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
        tool(name,cmx(m,h,*i),1,{'CAO_PE_ALLOC_FAIL_EXACT':str(key_bytes)})
        tool(name,cmx(m,h,archive(i)),1,{'CAO_PE_ALLOC_FAIL_EXACT':str(key_bytes)})
    tool('cao-coff-pe-link',direct[0],1,{'CAO_PE_ALLOC_FAIL_EXACT':str(257*16)})
    result['negative']+=['explicit-index-allocation','post-archive-index-allocation','writer-index-allocation']
    # Locked and native managed declared-archive path; compare actual
    # prior lock and PE, not just a symbol-index microbenchmark.
    xs=[m,h,archive(i)];pkt=cmx(*xs)
    source=(root/'verification/fixtures/win64-coff-provider/stdlib-small.cao').read_bytes()
    abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
    req=b'CWA1'+struct.pack('<II',len(source),len(abi))+source+abi+pkt
    lock=tool('cao-coff-lock-author',req);locked=tool('cao-coff-build-stdlib',lock);exe(locked,True)
    if args.prior:
        assert lock==run(args.prior/'cao-coff-lock-author.exe',req)
        assert locked==run(args.prior/'cao-coff-build-stdlib.exe',lock)
    aa=d/'abi';aa.write_bytes(abi);of=d/'packet';of.write_bytes(pkt)
    reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True);(pkg/'objects').mkdir()
    lic=(root/'LICENSE').read_bytes();(pkg/'LICENSE').write_bytes(lic);(pkg/'fragments/main.cao').write_bytes(source)
    base=f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(source)}\n'
    records=''
    for j,b in enumerate(xs):
        name=f'part{j}';(pkg/'objects'/(name+'.obj')).write_bytes(b);records+=f'file\tobject\t{name}\t{sha(b)}\n'
    (pkg/'cao.package').write_text(base+records,newline='\n')
    (reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n',newline='\n')
    ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nimage\taslr\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
    dep=d/'dep';lk=d/'lock';xx=d/'managed.exe';managed=dist/'cao-workspace-build.exe'
    run(managed,argv=('--fresh-managed',reg,ws,aa,dep,lk,xx))
    assert lk.read_bytes()==lock and xx.read_bytes()==locked;exe(xx.read_bytes(),True)
    for mode in ('reviewed-managed','replay'):
        out=d/(mode+'.exe');run(managed,argv=('--'+mode,*((reg,ws,aa,dep,lk,out) if mode=='reviewed-managed' else (lk,out))))
        assert out.read_bytes()==locked;exe(out.read_bytes(),True)
    (pkg/'cao.package').write_text(base,newline='\n');ws.write_text(ws.read_text().replace('image\taslr\n',''))
    caolib=root/'linux-x64/caolib';cd=d/'caolib.dep'
    r=sp.run([caolib,'deps-lock',reg,ws,cd],env=env,capture_output=True,timeout=180);assert r.returncode==0,r.stderr
    for mode in ('author','locked'):
        out=d/('caolib-'+mode+'.exe');params=(aa,of) if mode=='author' else (lk,)
        r=sp.run([caolib,'deps-exe',reg,ws,cd,sdk,out,'--win64-'+mode,*params,'--runner',runner[0]],env=env,capture_output=True,timeout=180)
        assert r.returncode==0,r.stderr;assert out.read_bytes()==locked;exe(locked,True)
    result['managed']={'selected':257,'lock_bytes':len(lock),'image_bytes':len(locked),'prior_exact':bool(args.prior),'fresh_review_replay_caolib_exact':True,'exit':42}
    print('managed',result['managed'],flush=True)
args.receipt.write_text(json.dumps(result,indent=2)+'\n')
