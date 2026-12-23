#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""REL32 through REL32_5 on actual native PE tools, including full workspace.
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

def coffer(text,where,kind,ro=None,target=0):
    # Exact canonical COFF shape; the type is a real AMD64 relocation record.
    count=1 if ro is None else 2
    start=20+40*count
    dat=b'' if ro is None else ro
    rel=start+len(text)+len(dat)
    sym=rel+10
    h=struct.pack('<HHIIIHH',0x8664,count,0,sym,2,0,0)
    h+=struct.pack('<8sIIIIIIHHI',b'.text',0,0,len(text),start,rel,0,1,0,0x60100020)
    if ro is not None:
        h+=struct.pack('<8sIIIIIIHHI',b'.rdata',0,0,len(dat),start+len(text),0,0,0,0,0x40100040)
    row=lambda name,val,sec,typ,cls:struct.pack('<8sIhHBB',name,val,sec,typ,cls,0)
    return h+text+dat+struct.pack('<IIH',where,1,kind)+row(b'cao_pfn',0,1,0x20,2)+row(b'cao_lcl' if ro is None else b'cao_ro',target,count,0x20 if ro is None else 0,3)+struct.pack('<I',4)

def make(n,cross):
    # LEA target minus the REL32_N bias, then compensate in actual code.
    # Cross-section path uses the result as a pointer; intra-section path
    # jumps to the addressed helper. Both return a real ABI sum + 13.
    if cross:
        text=b'\x8d\x04\x11\x4c\x8d\x15'+b'\0'*4+b'\x49\x83\xc2'+bytes([n])+b'\x41\x03\x02\xc3'
        return coffer(text,6,4+n,struct.pack('<I',13)),text,6,len(text)
    text=b'\x48\x8d\x05'+b'\0'*4+b'\x48\x83\xc0'+bytes([n])+b'\xff\xe0'+b'\x8d\x44\x11\x0d\xc3'
    return coffer(text,3,4+n,target=13),text,3,13

def real_immediate(n):
    # Actual RIP-relative CMP with 1, 2, or 4 trailing immediate bytes.
    op={1:b'\x80\x3d',2:b'\x66\x81\x3d',4:b'\x81\x3d'}[n]
    text=op+b'\0'*4+(13).to_bytes(n,'little')+b'\x75\x05\x8d\x44\x11\x0d\xc3\xb8\x63\0\0\0\xc3'
    return coffer(text,len(op),4+n,struct.pack('<I',13))

def locked(source,obj):
    a=sha(abi).encode()
    parts=[source,b'CAO-SOURCE-BIND 1 '+sha(source).encode()+b'\nimport cao-winpair 1.0.0\nbind winpair.sum -\n',abi,
        b'CAO-NATIVE-LOCK\t1\tcao-winpair\t1.0.0\t'+a+b'\n',
        b'CAO-STATIC-OBJECT\t1\tcao-winpair\t1.0.0\t'+a+b'\t'+sha(obj).encode()+b'\n',obj]
    return b'CWB3'+struct.pack('<5I',*[len(x) for x in parts[:-1]])+b''.join(parts)

with tempfile.TemporaryDirectory(prefix='Cao AMD64 REL32 family ') as td:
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
    for n in range(6):
        for cross in (False,True):
            obj,code,at,target=make(n,cross)
            receipt=ok('cao-coff-provider.exe',obj)
            expected=bytearray(code);struct.pack_into('<i',expected,at,target-at-4-n)
            if cross:expected+=struct.pack('<I',13)
            assert receipt==b'CWP1'+struct.pack('<II',0,len(expected))+expected
            old=ok('cao-coff-pe-link.exe',receipt)
            direct=ok('cao-coff-build.exe',obj)
            assert old==direct
            execute(direct,55,f'direct-{cross}-{n}')
            app=ok('cao-coff-build-locked.exe',locked(small,obj))
            execute(app,32,f'locked-{cross}-{n}')
            frame=b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+obj
            cwb=ok('cao-coff-lock-author.exe',frame)
            app=ok('cao-coff-build-stdlib.exe',cwb)
            execute(app,32,f'stdlib-{cross}-{n}')
        print('REL32 variant',n,'same-section and cross-section: staged, direct, reviewed and stdlib provider executed',flush=True)
    for n in (1,2,4):
        obj=real_immediate(n)
        app=ok('cao-coff-build.exe',obj)
        execute(app,55,f'immediate-{n}')
    # Wrong relocation types and adjusted place outside code must refuse.
    for cross in (False,True):
        obj,_,_,_=make(5,cross)
        rel=struct.unpack_from('<I',obj,44)[0]
        textlen=struct.unpack_from('<I',obj,36)[0]
        for offset,fmt,val in [(rel+8,'H',3),(rel+8,'H',10),(rel+8,'H',0xffff),(rel,'I',textlen-4),(rel,'I',textlen-8)]:
            bad=bytearray(obj);struct.pack_into('<'+fmt,bad,offset,val)
            for name in ('cao-coff-provider.exe','cao-coff-build.exe'):
                reject(name,bad)
            reject('cao-coff-build-locked.exe',locked(small,bad))
            reject('cao-coff-lock-author.exe',b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+bad)
    # Real native file driver and unified package-to-build workstream on new type 9.
    obj=make(5,True)[0];o=d/'provider.obj';o.write_bytes(obj)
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
    print('3 actual CMP forms, 40 invalid relocation attempts and unified fresh/reviewed/replay passed; no partial output',flush=True)
    print('Windows OS' if native else 'Linux Win64 ABI harness; not Windows OS',flush=True)
