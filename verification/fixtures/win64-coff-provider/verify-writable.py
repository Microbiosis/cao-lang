#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Writable native COFF -> CWP2 -> PE, actual RX/RW/NX mappings.
Linux mode tests Win64 ABI using the fixture harness, not Windows OS."""
import hashlib, os, struct, subprocess as sp, tempfile
from pathlib import Path

here=Path(__file__).resolve().parent
repo=here.parents[2]
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve()
dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt'
env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ: env[k]=os.environ[k]
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
sha=lambda b:hashlib.sha256(b).hexdigest()
small=(here/'source-small.cao').read_bytes()
stdlib=(here/'stdlib-small.cao').read_bytes()

def make(ro,da,bs,bias=7):
    # The test provider checks zero initialization, increments initialized
    # and BSS counters, reads each updated value and returns their sum.
    code=bytearray.fromhex('8d0411'); jumps=[]; rels=[]; names=[]
    sections=[(b'.text',b'',0,0x60700020)]
    if ro:sections.append((b'.rdata',struct.pack('<I',4),4,0x40500040));names.append((b'constant',len(sections),4))
    if da:sections.append((b'.data',struct.pack('<I',bias),4,0xc0500040));names.append((b'counter',len(sections),bias+1))
    if bs:sections.append((b'.bss',b'',4097,0xc0700080));names.append((b'zeroctr',len(sections),1))
    want=sum(v for _,_,v in names)
    for i,(name,sec,v) in enumerate(names,1):
        if name!=b'constant':
            code+=bytes.fromhex('833d00000000')+bytes([v-1]);rels.append((len(code)-5,i,5))
            code+=b'\x75\0';jumps.append(len(code)-1)
            code+=bytes.fromhex('ff0500000000');rels.append((len(code)-4,i,4))
            code+=bytes.fromhex('833d00000000')+bytes([v]);rels.append((len(code)-5,i,5))
            code+=b'\x75\0';jumps.append(len(code)-1)
        code+=bytes.fromhex('030500000000');rels.append((len(code)-4,i,4))
    code+=b'\xc3';fail=len(code);code+=bytes.fromhex('b863000000c3')
    for j in jumps:code[j]=fail-j-1
    sections[0]=(b'.text',bytes(code),len(code),0x60700020)
    start=20+40*len(sections);raw=b''.join(x[1] for x in sections);relat=start+len(raw);sym=relat+10*len(rels)
    h=struct.pack('<HHIIIHH',0x8664,len(sections),0,sym,len(sections),0,0)
    cur=start
    for i,(name,data,size,ch) in enumerate(sections):
        h+=struct.pack('<8sIIIIIIHHI',name,0,0,size,cur if data else 0,relat if i==0 else 0,0,len(rels) if i==0 else 0,0,ch)
        cur+=len(data)
    row=lambda name,sec,typ,cls:struct.pack('<8sIhHBB',name,0,sec,typ,cls,0)
    obj=h+raw+b''.join(struct.pack('<IIH',*x) for x in rels)+row(b'cao_pfn',1,0x20,2)+b''.join(row(name,sec,0,3) for name,sec,v in names)+struct.pack('<I',4)
    return obj,want

def pe_check(raw,da,bs):
    assert struct.unpack_from('<H',raw,0x86)[0]==3
    name,virt,rva,n,off,_,_,_,_,flags=struct.unpack_from('<8sIIIIIIHHI',raw,0x1d8)
    assert name.rstrip(b'\0')==(b'.data' if da else b'.bss')
    assert flags==(0xc0000040 if da else 0xc0000080)
    assert rva%4096==0 and flags&0x80000000 and not flags&0x20000000
    assert n==(512 if da else 0)
    assert (off+n==len(raw) if da else off==0)
    if bs:assert virt>4096 and virt>n
    else:assert virt==4
    if da:assert struct.unpack_from('<I',raw,off)[0] in (7,8)

def locked(source,obj):
    a=sha(abi).encode()
    parts=[source,b'CAO-SOURCE-BIND 1 '+sha(source).encode()+b'\nimport cao-winpair 1.0.0\nbind winpair.sum -\n',abi,
        b'CAO-NATIVE-LOCK\t1\tcao-winpair\t1.0.0\t'+a+b'\n',
        b'CAO-STATIC-OBJECT\t1\tcao-winpair\t1.0.0\t'+a+b'\t'+sha(obj).encode()+b'\n',obj]
    return b'CWB3'+struct.pack('<5I',*[len(x) for x in parts[:-1]])+b''.join(parts)

with tempfile.TemporaryDirectory(prefix='Cao AMD64 writable ') as td:
    d=Path(td).resolve();runner=[]
    if not native:
        h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
    def run(exe,*args,data=b''):
        if native:
            with tempfile.TemporaryFile() as stream:
                stream.write(data);stream.seek(0)
                return sp.run([*runner,exe,*args],stdin=stream,env=env,capture_output=True,timeout=60)
        return sp.run([*runner,exe,*args],input=data,env=env,capture_output=True,timeout=60)
    def ok(name,data):
        out=run(dist/name,data=data)
        assert out.returncode==0,(name,out.returncode,out.stderr)
        return out.stdout
    def execute(raw,want,label):
        app=d/(label+'.exe');app.write_bytes(raw)
        assert run(app).returncode==want,(label,want)
    def reject(name,data):
        r=run(dist/name,data=data);assert r.returncode==1 and not r.stdout,(name,r.returncode)

    cases=[(False,True,False),(False,False,True),(False,True,True),(True,True,False),(True,False,True),(True,True,True)]
    for i,(ro,da,bs) in enumerate(cases):
        obj,bias=make(ro,da,bs)
        receipt=ok('cao-coff-provider.exe',obj)
        assert receipt[:4]==b'CWP2'
        direct=ok('cao-coff-build.exe',obj)
        assert direct==ok('cao-coff-pe-link.exe',receipt)
        pe_check(direct,da,bs)
        execute(direct,42+bias,f'direct-{i}')
        execute(direct,42+bias,f'restart-{i}')
        execute(ok('cao-coff-build-locked.exe',locked(small,obj)),19+bias,f'locked-{i}')
        frame=b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+obj
        execute(ok('cao-coff-build-stdlib.exe',ok('cao-coff-lock-author.exe',frame)),19+bias,f'stdlib-{i}')
    print('Six data/BSS/RO combinations: separate RW/NX section, actual read/write and restart zero, 24 runtime checks',flush=True)
    obj,_=make(True,True,True)
    rel=struct.unpack_from('<I',obj,44)[0]
    sym=struct.unpack_from('<I',obj,8)[0]
    defects=[obj[:-1],obj+b'X']
    for offset,fmt,val in [(136,'I',0xe0500040),(176,'I',0x40700080),(160,'I',1),(156,'I',0),(rel+8,'H',10),(rel+4,'I',0),(rel+4,'I',4),(rel,'I',0xffff),(sym+18+12,'H',5)]:
        b=bytearray(obj);struct.pack_into('<'+fmt,b,offset,val);defects.append(b)
    for bad in defects:
        reject('cao-coff-provider.exe',bad)
        reject('cao-coff-build.exe',bad)
        reject('cao-coff-build-locked.exe',locked(small,bad))
        reject('cao-coff-lock-author.exe',b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+bad)
    frame=ok('cao-coff-provider.exe',obj)
    for off,val in [(4,0xffffffff),(8,0),(12,0xffffffff),(16,1),(20,1)]:
        bad=bytearray(frame);struct.pack_into('<I',bad,off,val);reject('cao-coff-pe-link.exe',bad)
    print(f'{4*len(defects)+5} malformed COFF/carrier attempts rejected before output',flush=True)
    # Real native file driver and unified package-to-build workstream on writable/BSS objects.
    obj=make(True,True,True)[0];o=d/'provider.obj';o.write_bytes(obj)
    a=d/'abi';a.write_bytes(abi);src=d/'source.cao';src.write_bytes(stdlib)
    reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True)
    lic=(repo/'LICENSE').read_bytes();(pkg/'LICENSE').write_bytes(lic)
    (pkg/'fragments'/'main.cao').write_bytes(stdlib)
    (pkg/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(stdlib)}\n',encoding='utf-8',newline='\n')
    (reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n',encoding='utf-8',newline='\n')
    ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',encoding='utf-8',newline='\n')
    workspace=dist/'cao-coff-workspace.exe';unified=dist/'cao-workspace-build.exe'
    dep=d/'deps';lock=d/'lock';app=d/'app.exe';lock2=d/'lock2';app2=d/'app2.exe'
    def command(tool,*args,want=0):
        out=run(tool,*args);assert out.returncode==want and not out.stdout,(tool,args,out.returncode,out.stdout,out.stderr)
    command(workspace,'--fresh',src,a,o,lock,app)
    command(unified,'--fresh',reg,ws,a,o,dep,lock2,app2)
    assert lock.read_bytes()==lock2.read_bytes() and app.read_bytes()==app2.read_bytes()
    assert run(app).returncode==run(app2).returncode==32
    for name,cmd in [('reviewed',('--reviewed',reg,ws,a,o,dep,lock2)),('replay',('--replay',lock2))]:
        dst=d/(name+'.exe');command(unified,*cmd,dst);assert dst.read_bytes()==app.read_bytes() and run(dst).returncode==32
    bad=bytearray(obj);struct.pack_into('<H',bad,struct.unpack_from('<I',obj,44)[0]+8,10);o.write_bytes(bad)
    baddep,badlock,badapp=(d/'baddeps',d/'badlock',d/'badapp')
    command(unified,'--fresh',reg,ws,a,o,baddep,badlock,badapp,want=1)
    assert not any(q.exists() for q in (baddep,badlock,badapp))
    command(unified,'--reviewed',reg,ws,a,o,dep,lock2,badapp,want=1);assert not badapp.exists()
    print('Unified fresh/reviewed/replay with data and BSS passed; malformed object refused without partial output',flush=True)
    print('Windows OS' if native else 'Linux Win64 ABI harness; not Windows OS',flush=True)
