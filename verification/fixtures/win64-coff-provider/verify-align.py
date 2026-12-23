#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""COFF section alignment, explicit padding and staged/direct/locked PE equality.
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

def make(text_align,ro_align=None):
    # Independently specified AMD64 code:
    # test actual provider base mod 64; if RO exists, test its alignment
    # and load its constant, then return the scalar sum + 13.
    code=bytearray.fromhex('4c8d15f9ffffff41f6c23f7500')
    jumps=[len(code)-1]; rels=[]
    if ro_align is not None:
        code+=bytes.fromhex('4c8d1500000000')
        rels.append((len(code)-4,1,4))
        mask=(1<<(ro_align-1))-1 if ro_align else 15
        code+=bytes.fromhex('41f6c2')+bytes([mask])+b'\x75\x00'
        jumps.append(len(code)-1)
        code+=bytes.fromhex('8d0411410302c3')
    else:
        code+=bytes.fromhex('8d44110dc3')
    fail=len(code)
    code+=bytes.fromhex('b863000000c3')
    for pos in jumps:code[pos]=fail-pos-1
    # Keep raw text size unaligned, irrespective of declared alignment.
    code+=b'\x90'
    cross=ro_align is not None
    count=2 if cross else 1
    start=20+count*40
    data=struct.pack('<I',13) if cross else b''
    rel=start+len(code)+len(data)
    sym=rel+10*len(rels)
    h=struct.pack('<HHIIIHH',0x8664,count,0,sym,count,0,0)
    h+=struct.pack('<8sIIIIIIHHI',b'.text',0,0,len(code),start,rel if rels else 0,0,len(rels),0,0x60000020|(text_align<<20))
    if cross:h+=struct.pack('<8sIIIIIIHHI',b'.rdata',0,0,len(data),start+len(code),0,0,0,0,0x40000040|(ro_align<<20))
    row=lambda name,sec,typ,cls: struct.pack('<8sIhHBB',name,0,sec,typ,cls,0)
    raw=h+code+data+b''.join(struct.pack('<IIH',*x) for x in rels)+row(b'cao_pfn',1,0x20,2)
    if cross:raw+=row(b'constant',2,0,3)
    raw+=struct.pack('<I',4)
    expected=bytearray(code)
    if cross:
        align=1<<(ro_align-1) if ro_align else 16
        at=(len(code)+align-1)&-align
        struct.pack_into('<i',expected,rels[0][0],at-rels[0][0]-4)
        expected+=bytes(at-len(code))+data
    return bytes(raw),bytes(expected)

def locked(source,obj):
    a=sha(abi).encode()
    parts=[source,b'CAO-SOURCE-BIND 1 '+sha(source).encode()+b'\nimport cao-winpair 1.0.0\nbind winpair.sum -\n',abi,
        b'CAO-NATIVE-LOCK\t1\tcao-winpair\t1.0.0\t'+a+b'\n',
        b'CAO-STATIC-OBJECT\t1\tcao-winpair\t1.0.0\t'+a+b'\t'+sha(obj).encode()+b'\n',obj]
    return b'CWB3'+struct.pack('<5I',*[len(x) for x in parts[:-1]])+b''.join(parts)

with tempfile.TemporaryDirectory(prefix='Cao AMD64 alignment ') as td:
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

    # Check every alignment flag in each section, including unspecified,
    # plus the text-only no-relocation path.
    cases=[(i,None) for i in range(8)]+[(i,i) for i in range(8)]+[(1,7),(7,1)]
    for tx,ro in cases:
        obj,expect=make(tx,ro)
        receipt=ok('cao-coff-provider.exe',obj)
        assert receipt==b'CWP1'+struct.pack('<II',0,len(expect))+expect,(tx,ro)
        direct=ok('cao-coff-build.exe',obj)
        assert direct==ok('cao-coff-pe-link.exe',receipt)
        execute(direct,55,f'direct-{tx}-{ro}')
        execute(ok('cao-coff-build-locked.exe',locked(small,obj)),32,f'locked-{tx}-{ro}')
        frame=b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+obj
        execute(ok('cao-coff-build-stdlib.exe',ok('cao-coff-lock-author.exe',frame)),32,f'stdlib-{tx}-{ro}')
    print(f'{len(cases)} alignment combinations: staged/direct PE equal, {3*len(cases)} executable checks passed',flush=True)
    obj=make(7,7)[0]
    for sec in (56,96):
        for flag in range(8,16):
            bad=bytearray(obj);ch=struct.unpack_from('<I',bad,sec)[0]
            struct.pack_into('<I',bad,sec,(ch&0xff0fffff)|(flag<<20))
            reject('cao-coff-provider.exe',bad)
            reject('cao-coff-build.exe',bad)
            reject('cao-coff-build-locked.exe',locked(small,bad))
            reject('cao-coff-lock-author.exe',b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+bad)
    print('64 oversized/reserved alignment flag attempts rejected before publication',flush=True)
    # Real native file driver and unified package-to-build workstream on 64-byte aligned code and read-only references.
    obj=make(7,7)[0];o=d/'provider.obj';o.write_bytes(obj)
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
    print('Unified fresh/reviewed/replay with 64-byte code/RO alignment passed; malformed object refused without partial output',flush=True)
    print('Windows OS' if native else 'Linux Win64 ABI harness; not Windows OS',flush=True)
