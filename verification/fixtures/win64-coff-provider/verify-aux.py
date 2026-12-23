#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Section definition auxiliary rows and reordered entry symbol on native PE tools.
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

def base(cross,nsyms,too_long=False):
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
    string_table=bytearray(4); rows=[]
    for i,(name,value,section,typ,cls) in enumerate(symbols):
        if i and (nsyms>=60 or name!=b'constant'):
            if nsyms>=60:
                name=(f'long_symbol_{i:02}_'.encode()+b'a'*63)[:64 if too_long else 63]
                if too_long:name+=b'x' if len(name)==63 else b''
            else:
                name=b'helper_A9' if name==b'helper_A' else b'helper_B_with_long_identifier'
                if too_long and name==b'helper_A9':name=b'a'*64
            field=struct.pack('<II',0,len(string_table))
            string_table.extend(name+b'\0')
        else:field=struct.pack('<8s',name)
        rows.append(field+struct.pack('<IhHBB',value,section,typ,cls,0))
    struct.pack_into('<I',string_table,0,len(string_table))
    raw=h+text+data+b''.join(struct.pack('<IIH',*x) for x in rel)+b''.join(rows)+string_table
    expected=bytearray(text+data)
    for site,idx,kind in rel:
        target=symbols[idx][1]+(len(text) if symbols[idx][2]==2 else 0)
        struct.pack_into('<i',expected,site,target-site-4)
    return raw,bytes(expected)


def make(cross,nsyms):
    # Canonical section definitions precede named symbols, and the entry
    # appears last. Relocations refer to principal row indices, not ordinal
    # symbol numbers. A section definition is a legitimate relocation base.
    raw,expected=base(cross,nsyms-(4 if cross else 2))
    b=bytearray(raw); sym=struct.unpack_from('<I',b,8)[0]
    n=struct.unpack_from('<I',b,12)[0]; rel=struct.unpack_from('<I',b,44)[0]
    rows=[b[sym+i*18:sym+(i+1)*18] for i in range(n)]
    tail=b[sym+n*18:]
    tx=struct.unpack_from('<I',b,36)[0]; nr=struct.unpack_from('<H',b,52)[0]
    def sec(name,num,length,relocs):
        return struct.pack('<8sIhHBB',name,0,num,0,3,1)+struct.pack('<IHHIhBBH',length,relocs,0,0x12345678,num,0,0,0)
    ahead=sec(b'.text',1,tx,nr)
    if cross:ahead+=sec(b'.rdata',2,struct.unpack_from('<I',b,76)[0],0)
    shift=len(ahead)//18
    for i in range(nr):
        idx=struct.unpack_from('<I',b,rel+10*i+4)[0]
        new_idx=idx-1+shift
        if cross and idx==1:new_idx=2 # .rdata section symbol directly
        if i==0:
            new_idx=0 # .text section symbol plus offset to helper_A
            struct.pack_into('<i',b,20+40*(2 if cross else 1)+8,22)
        struct.pack_into('<I',b,rel+10*i+4,new_idx)
    struct.pack_into('<I',b,12,n+shift)
    return bytes(b[:sym]+ahead+b''.join(rows[1:])+rows[0]+tail),expected

def locked(source,obj):
    a=sha(abi).encode()
    parts=[source,b'CAO-SOURCE-BIND 1 '+sha(source).encode()+b'\nimport cao-winpair 1.0.0\nbind winpair.sum -\n',abi,
        b'CAO-NATIVE-LOCK\t1\tcao-winpair\t1.0.0\t'+a+b'\n',
        b'CAO-STATIC-OBJECT\t1\tcao-winpair\t1.0.0\t'+a+b'\t'+sha(obj).encode()+b'\n',obj]
    return b'CWB3'+struct.pack('<5I',*[len(x) for x in parts[:-1]])+b''.join(parts)

with tempfile.TemporaryDirectory(prefix='Cao AMD64 long symbols ') as td:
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
        for count in ((8,64) if cross else (5,64)):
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
        defects=[obj[:-1],obj+b'X']
        for offset,fmt,val in [
            (sym+8,'I',1),(sym+12,'H',2),(sym+14,'H',0x20),
            (sym+16,'B',2),(sym+17,'B',0),(sym+17,'B',2),
            (sym+18,'I',99),(sym+22,'H',99),(sym+24,'H',1),
            (sym+30,'H',3),(sym+32,'B',1),(sym+33,'B',1),(sym+34,'H',1),
            (rel+4,'I',1),(rel+4,'I',63),(rel+4,'I',64),
            (sym+63*18,'8s',b'missing'),(sym+63*18+16,'B',3),
        ]:
            b=bytearray(obj);struct.pack_into('<'+fmt,b,offset,val);defects.append(b)
        if cross:
            for offset,fmt,val in [(sym+36,'8s',b'.text'),(sym+54,'I',99),(sym+58,'H',1),(rel+24,'I',3)]:
                b=bytearray(obj);struct.pack_into('<'+fmt,b,offset,val);defects.append(b)
        for bad in defects:
            reject('cao-coff-provider.exe',bad)
            reject('cao-coff-build.exe',bad)
            reject('cao-coff-build-locked.exe',locked(small,bad))
            reject('cao-coff-lock-author.exe',b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+bad)
        print('mixed' if cross else 'text only',f'reordered entry and section auxiliary records up to 64 rows executed; {4*len(defects)} invalid attempts refused',flush=True)
    # A no-relocation object with one real section definition and entry last.
    original=(here/'provider.obj').read_bytes()
    sym=struct.unpack_from('<I',original,8)[0]
    if struct.unpack_from('<I',original,12)[0]==1:
        tx=struct.unpack_from('<I',original,36)[0]
        b=bytearray(original[:sym]);struct.pack_into('<I',b,12,3)
        b+=struct.pack('<8sIhHBB',b'.text',0,1,0,3,1)+struct.pack('<IHHIhBBH',tx,0,0,0,1,0,0,0)+original[sym:]
        assert ok('cao-coff-provider.exe',b)==ok('cao-coff-provider.exe',original)
        print('No-relocation section metadata accepted and receipt identical',flush=True)
    # Real native file driver and unified package-to-build workstream on mixed code/data section-definition references.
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
    print('Unified fresh/reviewed/replay with 64 COFF records including auxiliary rows passed; malformed object refused without partial output',flush=True)
    print('Windows OS' if native else 'Linux Win64 ABI harness; not Windows OS',flush=True)
