#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Raw writable Win64 COFF capacity and actual live high-RIP relocation rows."""
import argparse,hashlib,json,os,statistics,struct,subprocess as sp,tempfile,time
from pathlib import Path
repo=Path(__file__).resolve().parents[2];here=repo/'verification/fixtures/win64-coff-provider'
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path);p.add_argument('--prior',type=Path);a=p.parse_args()
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve();dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
sha=lambda b:hashlib.sha256(b).hexdigest()
u32=lambda b,o:struct.unpack_from('<I',b,o)[0]
def mut(b,o,v,f='I'):
    b=bytearray(b);struct.pack_into('<'+f,b,o,v);return bytes(b)
def raw(nrel,nrows,*,prefix=b'',long_names=False):
    assert nrows>=4
    st=bytearray(4)+prefix
    def row(name,sec,typ,cls,aux=0):
        if len(name)>8:
            field=struct.pack('<II',0,len(st));st.extend(name+b'\0')
        else:field=struct.pack('<8s',name)
        return field+struct.pack('<IhHBB',0,sec,typ,cls,aux)
    code=b'\xb8\x03\0\0\0'+b'\x03\x05\0\0\0\0'*nrel+b'\xc3'
    syms=[row(b'cao_pfn',1,0x20,2)]
    for i in range(nrows-4):
        nm=(f'local_{i:08d}'+'x'*45).encode() if long_names else f'l{i:07d}'.encode()
        syms.append(row(nm,1,0,3))
    # Section auxiliary pair; its primary is a valid target but its auxiliary is not.
    syms+=[row(b'.text',1,0,3,1),struct.pack('<IHHIhBBH',len(code),nrel,0,0,1,0,0,0)]
    syms+=[row(b'counter',2,0,3)]
    assert len(syms)==nrows
    struct.pack_into('<I',st,0,len(st))
    rel=b''.join(struct.pack('<IIH',7+6*i,nrows-1,4) for i in range(nrel))
    start=100;ar=start+len(code)+4;so=ar+len(rel)
    return (struct.pack('<HHIIIHH',0x8664,2,0,so,nrows,0,0)+
        struct.pack('<8sIIIIIIHHI',b'.text',0,0,len(code),start,ar if nrel else 0,0,nrel,0,0x60500020)+
        struct.pack('<8sIIIIIIHHI',b'.data',0,0,4,start+len(code),0,0,0,0,0xc0300040)+
        code+struct.pack('<I',7)+rel+b''.join(syms)+st)
def second():
    return (struct.pack('<HHIIIHH',0x8664,1,0,61,1,0,0)+
        struct.pack('<8sIIIIIIHHI',b'.text',0,0,1,60,0,0,0,0,0x60100020)+
        b'\xc3'+struct.pack('<8sIhHBB',b'other',0,1,0x20,3,0)+struct.pack('<I',4))
def frame(*objs):return b'CMX1'+struct.pack('<I',len(objs))+b''.join(struct.pack('<I',len(o))+o for o in objs)
stdlib=(here/'stdlib-small.cao').read_bytes()
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,'cases':[],'strings':[],'negative':[],'benchmark':{}}
with tempfile.TemporaryDirectory() as td:
    d=Path(td);runner=[]
    if not native:
        h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
    def invoke(exe,*args,data=b'',extra=None):
        e={**env,**(extra or {})}
        if native:
            with tempfile.TemporaryFile() as stream:
                stream.write(data);stream.seek(0);return sp.run([*runner,exe,*args],stdin=stream,env=e,capture_output=True,timeout=120)
        return sp.run([*runner,exe,*args],input=data,env=e,capture_output=True,timeout=120)
    def tool(name,data,rc=0):
        r=invoke(dist/(name+'.exe'),data=data);assert r.returncode==rc,(name,r.returncode,r.stderr[:200])
        if rc:assert not r.stdout
        return r.stdout
    def execute(image,want):
        f=d/'run.exe';f.write_bytes(image);r=invoke(f);assert r.returncode==want,(r.returncode,want)
    def build(obj,nrel,cmx=False):
        packet=frame(obj,second()) if cmx else obj
        carrier=tool('cao-coff-provider',packet)
        if cmx:assert carrier==tool('cao-coff-multi-link',packet)
        # Independent exact displacement oracle: every original instruction
        # is preserved with only its own four-byte field changed, including
        # the 10,000th site. Runtime exit code alone is only eight bits.
        assert carrier[:4]==b'CWP2' and u32(carrier,4)==0
        rx=u32(carrier,8);rw=((128+rx+4095)&~4095)-128
        code=bytearray(obj[100:100+u32(obj,36)])
        for i in range(nrel):
            pos=7+6*i;struct.pack_into('<i',code,pos,rw-pos-4)
        assert carrier[24:24+len(code)]==code
        assert carrier[24+rx:24+rx+4]==struct.pack('<I',7)
        image=tool('cao-coff-pe-link',carrier);assert image==tool('cao-coff-build',packet)
        execute(image,(3+7*nrel)%256)
        return carrier,image
    for nrel,nrows,names in [(1,63,False),(1,64,False),(1,65,False),(255,4,False),(256,4,False),(257,4,False),(4096,4,False),(10000,4,False),(4096,16388,True)]:
        obj=raw(nrel,nrows,long_names=names);car,pe=build(obj,nrel);cmcar,cmpe=build(obj,nrel,True)
        if a.prior:
            prev=invoke(a.prior/'cao-coff-provider.exe',data=obj)
            if nrows<=64 and nrel<=256:assert prev.returncode==0 and prev.stdout==car
            else:assert prev.returncode==1 and not prev.stdout
            old=invoke(a.prior/'cao-coff-multi-link.exe',data=frame(obj,second()))
            if nrel<=256:assert old.returncode==0 and old.stdout==cmcar
            else:assert old.returncode==1 and not old.stdout
        result['cases'].append(dict(relocations=nrel,exact_displacement_oracle=True,symbol_rows=nrows,bytes=len(obj),string_bytes=u32(obj,u32(obj,8)+18*nrows),last_symbol=nrows-1,exit=(3+7*nrel)%256,raw_sha256=sha(pe),cmx_sha256=sha(cmpe)))
    for size in (4095,4096,4097,1048577):
        # Legal unused string entries preceding the actual named rows.
        x=raw(1,5,prefix=b'X\0'*((size-4)//2)+b'\0'*((size-4)%2))
        assert u32(x,u32(x,8)+90)==size
        c,_=build(x,1)
        if a.prior:
            prior=invoke(a.prior/'cao-coff-provider.exe',data=x)
            if size<=4096:assert prior.returncode==0 and prior.stdout==c
            else:assert prior.returncode==1 and not prior.stdout
        result['strings'].append(size)
    obj=raw(4096,16388,long_names=True);so=u32(obj,8);rel=u32(obj,44);nr=u32(obj,12);last=rel+10*4095
    bad={'forged-symbol-count':mut(obj,12,0xffffffff),'truncated-string':obj[:-1],
         'forged-string-size':mut(obj,so+18*nr,0xffffffff),'late-name-duplicate':mut(obj,so+18*100+4,u32(obj,so+18*1+4)),
         'late-auxiliary-target':mut(obj,last+4,nr-2),'late-symbol-oob':mut(obj,last+4,nr),
         'entry-relocation-target':mut(obj,last+4,0),'late-reloc-overlap':mut(obj,last,u32(obj,last-10)),
         'late-reloc-type':mut(obj,last+8,10,'H'),'extended-count-flag':mut(obj,56,u32(obj,56)|0x01000000),
         'auxiliary-count-mismatch':mut(obj,so+18*(nr-2)+4,4095,'H'),'trailing-byte':obj+b'X'}
    for name,b in bad.items():
        for toolname in ('cao-coff-provider','cao-coff-build'):tool(toolname,b,1)
        # Entry targets and SECTION relocation types have different supported
        # semantics in CMX: check only the common invalid structures.
        if name not in ('entry-relocation-target','late-reloc-type'):
            tool('cao-coff-multi-link',frame(b,second()),1)
        result['negative'].append(name)
    if not native:
        r=invoke(dist/'cao-coff-provider.exe',data=obj,extra={'CAO_PE_ALLOC_FAIL_ABOVE':'400000'})
        assert r.returncode==1 and not r.stdout
        result['negative'].append('snapshot-allocation-refusal')
        short=raw(1,12000)
        # Input 216 KiB-ish fits the 256 KiB snapshot; 12,000 dynamic
        # Sym/index records require 336,000 bytes and exceed 300,000.
        assert len(short)<262144
        ok=invoke(dist/'cao-coff-provider.exe',data=short,extra={'CAO_PE_ALLOC_FAIL_ABOVE':'400000'})
        denied=invoke(dist/'cao-coff-provider.exe',data=short,extra={'CAO_PE_ALLOC_FAIL_ABOVE':'300000'})
        assert ok.returncode==0 and ok.stdout and denied.returncode==1 and not denied.stdout
        result['negative'].append('symbol-allocation-refusal')
    # Same large raw object through exact CWB3 author/replay and workspace.
    req=b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+obj
    lock=tool('cao-coff-lock-author',req);locked=tool('cao-coff-build-stdlib',lock);execute(locked,3)
    reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True)
    lic=(repo/'LICENSE').read_bytes();(pkg/'LICENSE').write_bytes(lic);(pkg/'fragments/main.cao').write_bytes(stdlib)
    (pkg/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(stdlib)}\n',newline='\n')
    (reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n',newline='\n')
    ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
    aa=d/'abi';aa.write_bytes(abi);oo=d/'obj';oo.write_bytes(obj)
    dep,lk,exe=[d/x for x in ('dep','lock','app.exe')]
    def cmd(*args,rc=0):
        r=invoke(dist/'cao-workspace-build.exe',*args);assert r.returncode==rc and not r.stdout,(args,r.returncode,r.stderr[:200])
    cmd('--fresh',reg,ws,aa,oo,dep,lk,exe);execute(exe.read_bytes(),3)
    rev=d/'review.exe';cmd('--reviewed',reg,ws,aa,oo,dep,lk,rev);assert rev.read_bytes()==exe.read_bytes()
    replay=d/'replay.exe';cmd('--replay',lk,replay);assert replay.read_bytes()==exe.read_bytes()
    oo.write_bytes(mut(obj,100+5,0,'B'));failed=d/'tamper.exe';cmd('--reviewed',reg,ws,aa,oo,dep,lk,failed,rc=1);assert not failed.exists()
    result['locked']={'object_bytes':len(obj),'lock_bytes':lk.stat().st_size,'exit':3,'review_replay_exact':True,'tamper_rejected':True,'image_sha256':sha(exe.read_bytes())}
    # A same-input interleaved benchmark at the largest old supported count.
    if a.prior:
        data=raw(256,64);expected=invoke(a.prior/'cao-coff-provider.exe',data=data);assert expected.returncode==0
        assert tool('cao-coff-provider',data)==expected.stdout
        samples=[[],[]];cpu=[[],[]];rss=[[],[]]
        for k in range(21):
            for j in ((0,1) if not k%2 else (1,0)):
                toolpath=(a.prior if j==0 else dist)/'cao-coff-provider.exe'
                t=time.perf_counter_ns()
                if native:
                    r=invoke(toolpath,data=data);assert r.returncode==0 and r.stdout==expected.stdout
                else:
                    with tempfile.TemporaryFile() as fi,tempfile.TemporaryFile() as fo:
                        fi.write(data);fi.seek(0);child=sp.Popen([*runner,toolpath],stdin=fi,stdout=fo,env=env)
                        _,st,usage=os.wait4(child.pid,0);child.returncode=os.waitstatus_to_exitcode(st);assert child.returncode==0
                        fo.seek(0);assert fo.read()==expected.stdout
                        cpu[j].append(1000*(usage.ru_utime+usage.ru_stime));rss[j].append(usage.ru_maxrss)
                samples[j].append((time.perf_counter_ns()-t)/1e6)
        result['benchmark']={'runs':21,'prior_elapsed_ms':statistics.median(samples[0]),'new_elapsed_ms':statistics.median(samples[1])}
        if not native:result['benchmark'].update(prior_cpu_ms=statistics.median(cpu[0]),new_cpu_ms=statistics.median(cpu[1]),prior_rss_kib=statistics.median(rss[0]),new_rss_kib=statistics.median(rss[1]))
    print(json.dumps(result,indent=2),flush=True)
    if a.receipt:a.receipt.write_text(json.dumps(result,indent=2)+'\n')
