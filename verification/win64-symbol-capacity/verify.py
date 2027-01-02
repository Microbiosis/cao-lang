#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native Win64 COFF symbol row and string-table capacity, exact locked replay."""
import argparse, hashlib, json, os, struct, subprocess as sp, tempfile, time, statistics
from pathlib import Path
repo=Path(__file__).resolve().parents[2]
here=repo/'verification/fixtures/win64-coff-provider'
p=argparse.ArgumentParser()
p.add_argument('--prior',type=Path)
p.add_argument('--receipt',type=Path)
a=p.parse_args()
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve()
dist=sdk/'native-toolchain/experimental/win64'
env={'PATH':''};native=os.name=='nt'
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
sha=lambda b:hashlib.sha256(b).hexdigest()
u32=lambda b,o:struct.unpack_from('<I',b,o)[0]
def mut(data,offset,value,fmt='I'):
    b=bytearray(data);struct.pack_into('<'+fmt,b,offset,value);return bytes(b)
def uleb(n):
    out=[]
    while n>=128:out.append(128|(n&127));n>>=7
    return bytes(out+[n])
def frame(*objs):
    return b'CMX1'+struct.pack('<I',len(objs))+b''.join(struct.pack('<I',len(x))+x for x in objs)
def archive(*objects):
    out=bytearray(b'!<arch>\n')
    for i,x in enumerate(objects):
        out+=(f'm{i}.obj/'.ljust(16)+'0'.ljust(12)+'0'.ljust(6)+'0'.ljust(6)+'100644'.ljust(8)+str(len(x)).ljust(10)+'`\n').encode()
        out+=x
        if len(x)&1:out+=b'\n'
    return bytes(out)
def make(rows,sections,relocs,*,addrsig=None,str_prefix=b''):
    # long symbol names precede .llvm_addrsig's section-name entry.
    st=bytearray(4)+str_prefix
    def field(n):
        if len(n)<=8:return struct.pack('<8s',n)
        o=len(st);st.extend(n+b'\0');return struct.pack('<II',0,o)
    syms=[]
    for name,value,sec,typ,cls in rows:
        syms.append(field(name)+struct.pack('<IhHBB',value,sec,typ,cls,0))
    sections=list(sections);relocs=list(relocs)
    if addrsig is not None:
        i=len(sections)+1
        off=len(st);nm=b'.llvm_addrsig';st.extend(nm+b'\0')
        sections.append((('/'+str(off)).encode(),addrsig,0x00100800))
        relocs.append([])
        syms.append(struct.pack('<II',0,off)+struct.pack('<IhHBB',0,i,0,3,1))
        syms.append(struct.pack('<IHHIhBBH',len(addrsig),0,0,0,0,0,0,0))
    struct.pack_into('<I',st,0,len(st))
    cnt=len(sections);pos=20+40*cnt;head=[];data=[];rels=[]
    for name,raw,flags in sections:
        head.append([name,0,0,len(raw),pos,0,0,0,0,flags])
        data.append(raw);pos+=len(raw)
    for h,rr in zip(head,relocs):
        h[5]=pos if rr else 0;h[7]=len(rr)
        r=b''.join(struct.pack('<IIH',*x) for x in rr);rels.append(r);pos+=len(r)
    return (struct.pack('<HHIIIHH',0x8664,cnt,0,pos,len(syms),0,0)+
            b''.join(struct.pack('<8sIIIIIIHHI',*h) for h in head)+b''.join(data+rels+syms)+st)
textflag=0x60500020
app=make([(b'cao_pfn',0,1,0x20,2),(b'combine_arguments',0,0,0x20,2)],
         [(b'.text',bytes.fromhex('4883ec28e8000000004883c428c3'),textflag)], [[(5,1,4)]])
const=make([(b'external_constant',0,1,0,2)],[(b'.rdata',struct.pack('<I',13),0x40300040)],[[]])
def helper(count,*,global_rows=False,addrsig=True,metadata=None,str_prefix=b''):
    # Place both callable provider symbol and used relocation target at the
    # end. Alias symbols carry real legal section offsets, not invalid padding.
    n=count-(4 if addrsig else 2)
    assert n>=0
    rows=[(f'alias_symbol_{i:08d}'.encode(),0,1,0x20,2 if global_rows else 3) for i in range(n)]
    rows += [(b'combine_arguments',0,1,0x20,2),(b'external_constant',0,0,0,2)]
    sig=metadata if metadata is not None else uleb(n+1)
    return make(rows,[(b'.text',bytes.fromhex('8d0411030500000000c3'),textflag)],
        [[(5,n+1,4)]],addrsig=sig if addrsig else None,str_prefix=str_prefix)
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
stdlib=(here/'stdlib-small.cao').read_bytes()
receipt={'runtime':'Windows AMD64 OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'cases':[],'string_boundaries':[],'negative':[],'benchmark':{},'managed':{}}
with tempfile.TemporaryDirectory() as td:
    d=Path(td);runner=[]
    if not native:
        h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
    def run(exe,*args,data=b'',extra=None):
        child={**env,**(extra or {})}
        if native:
            with tempfile.TemporaryFile() as f:
                f.write(data);f.seek(0);return sp.run([*runner,exe,*args],stdin=f,env=child,capture_output=True,timeout=120)
        return sp.run([*runner,exe,*args],input=data,env=child,capture_output=True,timeout=120)
    def tool(name,packet,rc=0):
        r=run(dist/(name+'.exe'),data=packet)
        assert r.returncode==rc,(name,r.returncode,r.stderr[:300])
        if rc:assert not r.stdout
        return r.stdout
    def execute(image,want):
        f=d/'run.exe';f.write_bytes(image);r=run(f);assert r.returncode==want,(r.returncode,want)
    def build(packet):
        carrier=tool('cao-coff-multi-link',packet)
        assert tool('cao-coff-provider',packet)==carrier
        image=tool('cao-coff-pe-link',carrier)
        assert image==tool('cao-coff-build',packet)
        execute(image,55);return carrier,image
    baseline,_=build(frame(app,helper(4),const))
    if a.prior:
        prev=run(a.prior.resolve(),data=frame(app,helper(256),const))
        assert prev.returncode==0 and prev.stdout==baseline
    for count in (127,128,129,130,131,255,256,257,1024,4096,16386,16387,16388):
        obj=helper(count,global_rows=count>=1024)
        assert u32(obj,12)==count
        packet=frame(app,obj,const)
        carrier,image=build(packet)
        assert carrier==baseline
        assert build(frame(app,archive(const,obj)))[0]==baseline
        if a.prior and count>256:
            r=run(a.prior.resolve(),data=packet);assert r.returncode==1 and not r.stdout
        receipt['cases'].append(dict(symbol_rows=count,object_bytes=len(obj),string_bytes=u32(obj,u32(obj,8)+18*count),
          relocation_row=count-3,carrier_sha256=sha(carrier),pe_sha256=sha(image)))
    # Isolate the old string-table limit with just four real rows.
    # Both real long symbol names and the .llvm_addrsig section name
    # now begin past pre-existing unused legal string entries.
    little=helper(4);base=u32(little,u32(little,8)+4*18)
    for size in (16383,16384,16385,65536):
        extra=size-base
        wide=helper(4,str_prefix=b'X\0'*(extra//2)+b'\0'*(extra%2))
        assert u32(wide,u32(wide,8)+4*18)==size
        inp=frame(app,wide,const)
        assert build(inp)[0]==baseline
        if a.prior and size>16384:
            r=run(a.prior.resolve(),data=inp);assert r.returncode==1 and not r.stdout
        receipt['string_boundaries'].append(size)
    # Addrsig with 3-byte canonical index, and a string table well past old 16 KiB.
    large=helper(16388,global_rows=True);packet=frame(app,large,const)
    assert u32(large,12)==16388
    so=u32(large,8);st=so+18*16388
    small=helper(1024);ss=u32(small,8)
    duplicate=mut(small,ss+18*800+4,u32(small,ss+4))
    bad={
        'duplicate-late':duplicate,
        'forged-count':mut(small,12,0xffffffff),
        'truncated-string-table':small[:-1],
        'bad-string-length':mut(small,ss+18*1024,0xffffffff),
        'end-of-string-table-offset':mut(large,so+4,u32(large,st)),
        'relocation-row-outside-table':mut(small,u32(small,44)+4,1024),
        'addrsig-noncanonical':helper(1024,metadata=b'\x80\x00'),
        'addrsig-truncated':helper(1024,metadata=b'\x80'),
        'addrsig-overflow':helper(1024,metadata=b'\xff\xff\xff\xff\x10'),
        'addrsig-outside':helper(1024,metadata=uleb(1024)),
        'addrsig-auxiliary':helper(1024,metadata=uleb(1023)),
    }
    for label,x in bad.items():
        for name in ('cao-coff-multi-link','cao-coff-build','cao-coff-provider'):
            tool(name,frame(app,x,const),1)
        # Validate even an unused malformed candidate.
        if label!='relocation-row-outside-table':tool('cao-coff-multi-link',frame(app,helper(4),const,archive(x)),1)
        receipt['negative'].append(label)
    if not native:
        # Dynamic name slices shrink each Sym + index from 100 to 60 bytes.
        # Reject the exact geometric 32768-row allocation, not a stale 2 MiB threshold.
        r=run(dist/'cao-coff-multi-link.exe',data=packet,extra={'CAO_PE_ALLOC_FAIL_EXACT':str(32768*60)})
        assert r.returncode==1 and not r.stdout
        receipt['negative'].append('symbol-allocation-failure')
    # Native full lock author and exact build consume the high-row packet.
    req=b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+packet
    lock=tool('cao-coff-lock-author',req);locked=tool('cao-coff-build-stdlib',lock);execute(locked,32)
    # Existing workspace public path, then automatic declaration discovery.
    reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True);(pkg/'objects').mkdir()
    lic=(repo/'LICENSE').read_bytes();(pkg/'LICENSE').write_bytes(lic)
    (pkg/'fragments/main.cao').write_bytes(stdlib)
    rows=f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(stdlib)}\n'
    for name,obj in [('app',app),('constant',const),('helper',large)]:
        (pkg/f'objects/{name}.obj').write_bytes(obj);rows+=f'file\tobject\t{name}\t{sha(obj)}\n'
    (pkg/'cao.package').write_text(rows,newline='\n');(reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n',newline='\n')
    ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
    aa=d/'abi';aa.write_bytes(abi)
    def cmd(*args,rc=0):
        r=run(dist/'cao-workspace-build.exe',*args);assert r.returncode==rc and not r.stdout,(args,r.returncode,r.stderr)
    dep,lk,exe=[d/x for x in ('dep','lock','managed.exe')]
    cmd('--fresh-managed',reg,ws,aa,dep,lk,exe);execute(exe.read_bytes(),32)
    rev=d/'review.exe';cmd('--reviewed-managed',reg,ws,aa,dep,lk,rev);assert rev.read_bytes()==exe.read_bytes()
    replay=d/'replay.exe';cmd('--replay',lk,replay);assert replay.read_bytes()==exe.read_bytes()
    changed=bytearray(large);changed[-2]^=1;(pkg/'objects/helper.obj').write_bytes(changed)
    failed=d/'tampered.exe';cmd('--reviewed-managed',reg,ws,aa,dep,lk,failed,rc=1);assert not failed.exists()
    receipt['managed']={'rows':16388,'lock_bytes':lk.stat().st_size,'sha256':sha(exe.read_bytes()),'exit':32,'review_replay_equal':True,'tamper_rejected':True}
    # Comparable old/new process elapsed time; use interleaved same inputs.
    if a.prior:
        for count in (128,256):
            inp=frame(app,helper(count,global_rows=True),const)
            samples=[[],[]];cpu=[[],[]];rss=[[],[]]
            for pair in range(21):
                for j in (range(2) if pair%2==0 else (1,0)):
                    executable=a.prior.resolve() if j==0 else dist/'cao-coff-multi-link.exe'
                    if native:
                        start=time.perf_counter_ns();r=run(executable,data=inp)
                        assert r.returncode==0 and r.stdout==baseline
                        samples[j].append((time.perf_counter_ns()-start)/1e6)
                    else:
                        # wait4 measures the actual native-code harness child
                        # and avoids conflating CPU or peak RSS with Python.
                        with tempfile.TemporaryFile() as fi,tempfile.TemporaryFile() as fo:
                            fi.write(inp);fi.seek(0);start=time.perf_counter_ns()
                            child=sp.Popen([*runner,executable],stdin=fi,stdout=fo,env=env)
                            _,status,use=os.wait4(child.pid,0);child.returncode=os.waitstatus_to_exitcode(status)
                            samples[j].append((time.perf_counter_ns()-start)/1e6)
                            fo.seek(0);assert child.returncode==0 and fo.read()==baseline
                            cpu[j].append(1000*(use.ru_utime+use.ru_stime));rss[j].append(use.ru_maxrss)
            receipt['benchmark'][str(count)]={'prior_ms':statistics.median(samples[0]),'new_ms':statistics.median(samples[1]),'host_process_elapsed':True,'paired_runs':21}
            if not native:
                receipt['benchmark'][str(count)].update(prior_cpu_ms=statistics.median(cpu[0]),new_cpu_ms=statistics.median(cpu[1]),
                    prior_rss_kib=statistics.median(rss[0]),new_rss_kib=statistics.median(rss[1]))
    print(json.dumps(receipt,indent=2),flush=True)
    if a.receipt:a.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
