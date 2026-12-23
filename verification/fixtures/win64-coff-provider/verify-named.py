#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Multiple short COFF symbols and mixed code/data relocations on native PE tools.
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

def make(cross,nsyms):
    text=bytes.fromhex('8d04114883ec28e800000000e8000000004883c428c383c005c3')
    text+=bytes.fromhex('030500000000c3' if cross else '83c008c3')
    data=struct.pack('<I',8) if cross else b''
    symbols=[(b'cao_pfn',0,1,0x20,2),(b'constant',0,2,0,3),(b'helper_B',26,1,0x20,3),(b'helper_A',22,1,0x20,3)] if cross else [(b'cao_pfn',0,1,0x20,2),(b'helper_B',26,1,0x20,3),(b'helper_A',22,1,0x20,3)]
    rel=[(8,3 if cross else 2,4),(13,2 if cross else 1,4)]
    if cross:rel.append((28,1,4))
    while len(symbols)<nsyms:
        symbols.append((f'label{len(symbols):03}'.encode(),22,1,0,3))
    count=2 if cross else 1
    start=20+40*count;r=start+len(text)+len(data);sym=r+10*len(rel)
    h=struct.pack('<HHIIIHH',0x8664,count,0,sym,len(symbols),0,0)
    h+=struct.pack('<8sIIIIIIHHI',b'.text',0,0,len(text),start,r,0,len(rel),0,0x60100020)
    if cross:h+=struct.pack('<8sIIIIIIHHI',b'.rdata',0,0,len(data),start+len(text),0,0,0,0,0x40100040)
    raw=h+text+data+b''.join(struct.pack('<IIH',*x) for x in rel)+b''.join(struct.pack('<8sIhHBB',*x,0) for x in symbols)+struct.pack('<I',4)
    expected=bytearray(text+data)
    for site,idx,kind in rel:
        target=symbols[idx][1]+(len(text) if symbols[idx][2]==2 else 0)
        struct.pack_into('<i',expected,site,target-site-4)
    return raw,bytes(expected)

def locked(source,obj):
    a=sha(abi).encode()
    parts=[source,b'CAO-SOURCE-BIND 1 '+sha(source).encode()+b'\nimport cao-winpair 1.0.0\nbind winpair.sum -\n',abi,
        b'CAO-NATIVE-LOCK\t1\tcao-winpair\t1.0.0\t'+a+b'\n',
        b'CAO-STATIC-OBJECT\t1\tcao-winpair\t1.0.0\t'+a+b'\t'+sha(obj).encode()+b'\n',obj]
    return b'CWB3'+struct.pack('<5I',*[len(x) for x in parts[:-1]])+b''.join(parts)

with tempfile.TemporaryDirectory(prefix='Cao AMD64 named symbols ') as td:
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
    for cross in (False,True):
        for count in ((4,64) if cross else (3,64)):
            obj,expected=make(cross,count)
            receipt=ok('cao-coff-provider.exe',obj)
            assert receipt==b'CWP1'+struct.pack('<II',0,len(expected))+expected
            assert ok('cao-coff-pe-link.exe',receipt)==ok('cao-coff-build.exe',obj)
            execute(ok('cao-coff-build.exe',obj),55,f'direct-{cross}-{count}')
            execute(ok('cao-coff-build-locked.exe',locked(small,obj)),32,f'locked-{cross}-{count}')
            frame=b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+obj
            execute(ok('cao-coff-build-stdlib.exe',ok('cao-coff-lock-author.exe',frame)),32,f'stdlib-{cross}-{count}')
        obj,_=make(cross,64)
        rel=struct.unpack_from('<I',obj,44)[0];sym=struct.unpack_from('<I',obj,8)[0]
        defects=[make(cross,65)[0]]
        for offset,fmt,val in [(sym+18,'8s',b'cao_pfn'),(sym+18,'8s',b'1bad'),(sym+18,'8s',b'a\0bad'),(sym+18,'8s',b'bad-name'),(sym+30,'H',3),(sym+32,'H',0x10),(sym+34,'B',2),(sym+35,'B',1),(sym+26,'I',0xffffffff),(rel+4,'I',64),(rel+4,'I',0),(rel+8,'H',10)]:
            b=bytearray(obj);struct.pack_into('<'+fmt,b,offset,val);defects.append(b)
        for bad in defects:
            reject('cao-coff-provider.exe',bad)
            reject('cao-coff-build.exe',bad)
            reject('cao-coff-build-locked.exe',locked(small,bad))
            reject('cao-coff-lock-author.exe',b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+bad)
        print('mixed' if cross else 'text only','minimum and 64 symbols executed, 52 invalid attempts refused',flush=True)
    # Real native file driver and unified package-to-build workstream on mixed code/data references.
    obj=make(True,64)[0];o=d/'provider.obj';o.write_bytes(obj)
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
    print('Unified fresh/reviewed/replay with 64 symbols passed; malformed object refused without partial output',flush=True)
    print('Windows OS' if native else 'Linux Win64 ABI harness; not Windows OS',flush=True)
