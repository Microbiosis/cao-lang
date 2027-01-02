# SPDX-License-Identifier: MIT
"""Test the public staged and direct native executable with independent PE oracle."""
import os,sys,tempfile,subprocess as sp,struct,json,hashlib,argparse
from pathlib import Path
from fixtures import packet,real_packet,real,generate,frame,archive
root=Path(__file__).resolve().parents[2]
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',root))
dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt'
env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
else:env['CAO_PE_TEST_SYNTHETIC_IMPORTS']='1'
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path);p.add_argument('--prior',type=Path);args=p.parse_args()
receipt={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'cases':[],'negatives':[]}
sha=lambda b:hashlib.sha256(b).hexdigest()
u32=lambda b,p:struct.unpack_from('<I',b,p)[0]
u64=lambda b,p:struct.unpack_from('<Q',b,p)[0]
def check(pe,n,expected,aslr):
    secs=[]
    for i in range(pe[0x86]):
        name,vs,va,raw,off,*_=struct.unpack_from('<8s8I',pe,0x188+40*i)
        secs.append((name.rstrip(b'\0'),vs,va,raw,off))
    assert secs[0][0]==b'.idata' and secs[0][2]==0x1000
    assert secs[1][0]==b'.text' and secs[1][2]==u32(pe,0xa8)==u32(pe,0xac)
    assert secs[1][2]==0x1000+(secs[0][1]+4095)//4096*4096
    assert secs[1][4]==0x400+secs[0][3] and secs[0][4]==0x400
    assert len(pe)==max(off+raw for _,_,_,raw,off in secs)
    def at(r):
        for _,vs,va,raw,off in secs:
            if va<=r<va+min(vs,raw):return off+r-va
        raise AssertionError(hex(r))
    def z(r):return pe[at(r):].split(b'\0',1)[0]
    dir,size,ia,isz=[u32(pe,p) for p in (0x110,0x114,0x168,0x16c)]
    assert ia==0x1080 and isz==160+16*n and size==20*(3+n)
    assert dir==0x11c0+32*n
    iltbase=0x1120+16*n
    for i in range(2):
        ilt,stamp,chain,dll,slot=struct.unpack_from('<5I',pe,at(dir+20*i))
        assert not stamp and not chain and slot==(0x1080 if i==0 else 0x1110)
        assert ilt==iltbase+slot-0x1080 and z(dll)==(b'KERNEL32.dll' if i==0 else b'SHELL32.dll')
        for k in range(10 if i==0 else 1):
            v=u64(pe,at(slot+8*k));assert v==u64(pe,at(ilt+8*k)) and z(v+2)
    for i in range(n):
        ilt,stamp,chain,dll,slot=struct.unpack_from('<5I',pe,at(dir+40+20*i))
        assert (ilt,stamp,chain,slot)==(iltbase+160+16*i,0,0,0x1120+16*i)
        val=u64(pe,at(slot))
        assert val==u64(pe,at(ilt)) and not u64(pe,at(slot+8)) and not u64(pe,at(ilt+8))
        assert z(dll)==expected[i][1]
        if isinstance(expected[i][0],int):assert val==0x8000000000000000|expected[i][0]
        else:assert z(val+2)==expected[i][0]
    assert pe[at(dir+40+20*n):at(dir+40+20*n)+20]==bytes(20)
    if aslr:assert secs[-1][0]==b'.reloc' and u32(pe,0x130)==secs[-1][2] and u32(pe,0x134)==12
    return {'pe':len(pe),'idata':secs[0][1],'text_rva':secs[1][2],'image':u32(pe,0xd0)}
with tempfile.TemporaryDirectory() as td:
    d=Path(td);h=d/'h'
    runner=[]
    if not native:
        sp.run(['cc','-O2','-fPIE','-pie',root/'verification/fixtures/win64-coff-provider/pe-abi-harness.c','-o',h],check=True);runner=[h]
    def run(x,data=b'',e=env):
        with tempfile.TemporaryFile() as f:
            f.write(data);f.seek(0)
            return sp.run([*runner,x],stdin=f,capture_output=True,env=e,timeout=180)
    def ok(tool,data):
        r=run(dist/tool,data);assert r.returncode==0,(tool,r.returncode,r.stderr);return r.stdout
    def build(pkt,aslr,n,want):
        c=ok('cao-coff-multi-link.exe',pkt);assert c[:4]==(b'CWP8' if aslr else b'CWP7'),c[:4]
        assert c==ok('cao-coff-provider.exe',pkt)
        pe=ok('cao-coff-pe-link.exe',c);assert pe==ok('cao-coff-build.exe',pkt)
        r=check(pe,n,want,aslr);receipt['cases'].append({'count':n,'aslr':aslr,'packet_bytes':len(pkt),'carrier_bytes':len(c),'image_sha256':sha(pe),**r})
        f=d/'app.exe';f.write_bytes(pe)
        for base in (None,) if native else ('preferred','alternate') if aslr else ('preferred',):
            rr=run(f,e={**env,**({'CAO_PE_TEST_BASE':base} if base else {})});assert rr.returncode==42,(n,aslr,base,rr.returncode)
        return c,pe,r
    for n in (1,3,6):
        names=(real[:5]+[real[5]])[:n];names=list(names)
        if n==6:names[-1],names[-2]=names[-2],names[-1]
        m,hh,ii=generate(names,False,False);p0=frame(m,hh,*ii)
        c=ok('cao-coff-multi-link.exe',p0);assert c[:4]==b'CWP4'
        pe=ok('cao-coff-build.exe',p0)
        if args.prior:
            assert run(args.prior/'cao-coff-multi-link.exe',p0).stdout==c
            assert run(args.prior/'cao-coff-build.exe',p0).stdout==pe
    receipt['legacy_1_3_6_exact']=bool(args.prior)
    for aslr in (False,True):
        c,pe,r=build(real_packet(aslr),aslr,7,[(x,y) for x,y,_ in real])
        print('real named mixed code/data direct:',aslr,r,flush=True)
    if native:
        if args.receipt:args.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
        raise SystemExit(0)
    for n in (7,46,47,48,63,64,65,257,1025,4097):
        want=[(1000+i if i%2 else f'probe_{i:05}'.encode(),b'cao-test.dll') for i in range(n)]
        c,pe,r=build(packet(n,True,True),True,n,want)
        print('synthetic test DLL named/ordinal ASLR:',n,r,flush=True)
    # Six long names exceeding the prior 128-byte name pool now use the
    # expanded profile even though the number of imports did not grow.
    names=[(f'probe_{i:025}'.encode(),b'cao-test.dll',0) for i in range(6)]
    m,hh,ii=generate(names,False);longp=frame(m,hh,*ii)
    c,pe,r=build(longp,False,6,[(x,y) for x,y,_ in names])
    if args.prior:
        assert run(args.prior/'cao-coff-multi-link.exe',longp).returncode==1
        assert run(args.prior/'cao-coff-multi-link.exe',real_packet()).returncode==1
    print('long name pool:',r,flush=True)
    # Legal >6 fixed-address and high IAT slot.
    n=257
    c,pe,r=build(packet(n,False),False,n,[(f'probe_{i:05}'.encode(),b'cao-test.dll') for i in range(n)])
    print('synthetic test DLL fixed:',n,r,flush=True)
    # Independent writer rejects incomplete records, invalid count/magic,
    # malformed named/ordinal records, duplicate and bad DIR64 claims.
    c=bytearray(c);rx,dl=u32(c,8),u32(c,12);off=24+rx+dl
    bad=[bytes(c[:-1]),bytes(c)+b'\0']
    for p,v in ((20,u32(c,20)-1),(20,16),(off,0),(off+32,ord('/'))):
        a=bytearray(c);struct.pack_into('<I' if p==20 else '<B',a,p,v);bad.append(a)
    a=bytearray(c);a[off+64:off+128]=a[off:off+64];bad.append(a)
    a=bytearray(c);a[:4]=b'CWP4';bad.append(a)
    for b in bad:
        q=run(dist/'cao-coff-pe-link.exe',bytes(b));assert q.returncode==1 and not q.stdout,(q.returncode,len(q.stdout))
    receipt['negatives']+=['truncated','trailing bytes','non-record count','incorrect count','empty name','invalid DLL','duplicate record','wrong legacy magic']
    print('independent writer rejects',len(bad),flush=True)
    # Check failure at actual geometric selected vector allocation and
    # at exact newly sized PE payload allocation.
    for name in ('cao-coff-multi-link.exe','cao-coff-provider.exe','cao-coff-build.exe'):
        q=run(dist/name,real_packet(),{**env,'CAO_PE_ALLOC_FAIL_EXACT':str(8*48)})
        assert q.returncode==1 and not q.stdout,(name,q.returncode)
    q=run(dist/'cao-coff-pe-link.exe',bytes(c),{**env,'CAO_PE_ALLOC_FAIL_EXACT':str(len(pe)-1024)})
    assert q.returncode==1 and not q.stdout
    receipt['negatives']+=['selected import vector allocation','exact PE output allocation']
    # Combined CWP8 independent metadata rejects mismatched site/import
    # counts, invalid relocation addresses and malformed ordinal rows.
    c8=bytearray(ok('cao-coff-multi-link.exe',packet(47,True,True)))
    tail=24+u32(c8,8)+u32(c8,12);ns=u32(c8,tail)
    assert ns==1
    rbase=tail+8+4*ns
    for label,at,val,fmt in (
      ('zero DIR64 count',tail,0,'I'),('incorrect import count',tail+4,46,'I'),
      ('DIR64 into IAT',tail+8,0x1120,'I'),('ordinal zero',rbase+64+1,0,'H'),
      ('nonzero ordinal padding',rbase+64+3,1,'B')):
        b=bytearray(c8);struct.pack_into('<'+fmt,b,at,val)
        q=run(dist/'cao-coff-pe-link.exe',b);assert q.returncode==1 and not q.stdout,label
        receipt['negatives'].append(label)
    # Producer rejects duplicate selected symbols/ordinals and unused or
    # unresolved imports, including archive-selected inputs.
    names7=[(f'probe_{i:05}'.encode(),b'cao-test.dll',0) for i in range(7)]
    m7,h7,i7=generate(names7,False,True,True)
    dupord=bytearray(i7[3]);struct.pack_into('<H',dupord,16,1001)
    for label,pkt in (
      ('missing selected import',frame(m7,h7,*i7[:-1])),
      ('duplicate selected symbol',frame(m7,h7,*i7,i7[0])),
      ('duplicate ordinal',frame(m7,h7,*i7[:3],bytes(dupord),*i7[4:])),
      ('unused selected import',frame(m7,h7,*i7,generate(names7+[(b'probe_unused',b'cao-test.dll',0)],False)[2][-1]))):
        for name in ('cao-coff-multi-link.exe','cao-coff-provider.exe','cao-coff-build.exe'):
            q=run(dist/name,pkt);assert q.returncode==1 and not q.stdout,(label,name)
        receipt['negatives'].append(label)
    # Archive-driven selection and locked native/managed/caolib entry
    # for 257 live selected imports at real high, shifted RVAs.
    n=257;names=[(f'probe_{i:05}'.encode(),b'cao-test.dll',0) for i in range(n)]
    m,hh,ii=generate(names,True,True,True)
    explicit=b'CMX2'+frame(m,hh,*ii)[4:]
    xs=[m,hh,archive(ii)];pkt=b'CMX2'+frame(*xs)[4:]
    c,pe,r=build(pkt,True,n,[(1000+i if i%2 else x,y) for i,(x,y,_) in enumerate(names)])
    assert c==ok('cao-coff-multi-link.exe',explicit)
    assert pe==ok('cao-coff-build.exe',explicit)
    source=(root/'verification/fixtures/win64-coff-provider/stdlib-small.cao').read_bytes()
    abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
    req=b'CWA1'+struct.pack('<II',len(source),len(abi))+source+abi+pkt
    lock=ok('cao-coff-lock-author.exe',req);locked=ok('cao-coff-build-stdlib.exe',lock)
    # For native workspace lock author the argument stub differs from standalone.
    def execpe(image):
        f=d/'locked.exe';f.write_bytes(image);assert run(f,e={**env,'CAO_PE_TEST_BASE':'alternate'}).returncode==42
    execpe(locked)
    aa=d/'abi';aa.write_bytes(abi);of=d/'packet';of.write_bytes(pkt)
    reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True);(pkg/'objects').mkdir()
    lic=(root/'LICENSE').read_bytes();(pkg/'LICENSE').write_bytes(lic);(pkg/'fragments/main.cao').write_bytes(source)
    base=f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(source)}\n'
    records=''
    for i,b in enumerate(xs):
        name=f'part{i}';(pkg/'objects'/(name+'.obj')).write_bytes(b);records+=f'file\tobject\t{name}\t{sha(b)}\n'
    (pkg/'cao.package').write_text(base+records,newline='\n')
    (reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n',newline='\n')
    ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nimage\taslr\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
    dep=d/'dep';lk=d/'lock';xx=d/'managed.exe';managed=dist/'cao-workspace-build.exe'
    def cmd(*args):
        q=sp.run([h,managed,*args],env=env,capture_output=True,timeout=180);assert q.returncode==0,(args,q.stderr,q.returncode)
    cmd('--fresh-managed',reg,ws,aa,dep,lk,xx)
    assert lk.read_bytes()==lock and xx.read_bytes()==locked;execpe(xx.read_bytes())
    for mode in ('reviewed-managed','replay'):
        out=d/(mode+'.exe');cmd('--'+mode,*((reg,ws,aa,dep,lk,out) if mode=='reviewed-managed' else (lk,out)))
        assert out.read_bytes()==locked;execpe(out.read_bytes())
    (pkg/'cao.package').write_text(base,newline='\n');ws.write_text(ws.read_text().replace('image\taslr\n',''))
    caolib=root/'linux-x64/caolib';cd=d/'caolib.dep'
    q=sp.run([caolib,'deps-lock',reg,ws,cd],env=env,capture_output=True,timeout=180);assert q.returncode==0,q.stderr
    for mode in ('author','locked'):
        out=d/('caolib-'+mode+'.exe');params=(aa,of) if mode=='author' else (lk,)
        q=sp.run([caolib,'deps-exe',reg,ws,cd,sdk,out,'--win64-'+mode,*params,'--runner',h],env=env,capture_output=True,timeout=180)
        assert q.returncode==0,(mode,q.stderr);assert out.read_bytes()==locked;execpe(out.read_bytes())
    corrupt=bytearray(lock);corrupt[-9]^=1
    q=run(dist/'cao-coff-build-stdlib.exe',bytes(corrupt));assert q.returncode==1 and not q.stdout
    receipt['negatives'].append('tampered lock')
    receipt['managed']={'selected_imports':n,'archive_bytes':len(xs[-1]),'lock_bytes':len(lock),'pe_bytes':len(locked),'explicit_archive_exact':True,'fresh_review_replay_caolib_exact':True,'exit':42}
    print('managed:',receipt['managed'],flush=True)
if args.receipt:args.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
