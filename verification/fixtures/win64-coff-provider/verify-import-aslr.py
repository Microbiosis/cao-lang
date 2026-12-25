# SPDX-License-Identifier: MIT
"""CMX2/CWP5 combined named DLL imports, direct import thunks and DIR64."""
import os, struct, subprocess as sp, tempfile, hashlib
from pathlib import Path
here=Path(__file__).resolve().parent
repo=here.parents[2]
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve()
dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt'
env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
def obj(sections,rows):
    # sections: (name, data, align, [(site, symbol, type)])
    count=len(sections); off=20+40*count
    data=[]; reloc=[]; headers=[]; table=bytearray(4)
    for name,raw,align,rels in sections:
        base=name.split(b'$',1)[0]
        if base==b'.bss':
            assert isinstance(raw,int) and not rels
            size,rawptr=raw,0;raw=b''
        else:size,rawptr=len(raw),off
        flags={b'.text':0x60000020,b'.rdata':0x40000040,b'.data':0xc0000040,b'.bss':0xc0000080}[base]
        if len(name)>8:
            field=('/'+str(len(table))).encode();table+=name+b'\0'
        else:field=name
        data.append(raw);headers.append([field,0,0,size,rawptr,0,0,len(rels),0,flags|(align<<20)])
        off+=len(raw);reloc.append(b''.join(struct.pack('<IIH',*r) for r in rels))
    for h,r in zip(headers,reloc):
        h[5]=off if r else 0;off+=len(r)
    sym=[]
    for name,value,section,typ,cls in rows:
        if len(name)>8:
            field=struct.pack('<II',0,len(table));table+=name+b'\0'
        else:field=struct.pack('<8s',name)
        sym.append(field+struct.pack('<IhHBB',value,section,typ,cls,0))
    struct.pack_into('<I',table,0,len(table))
    return struct.pack('<HHIIIHH',0x8664,count,0,off,len(rows),0,0)+b''.join(struct.pack('<8sIIIIIIHHI',*h) for h in headers)+b''.join(data)+b''.join(reloc)+b''.join(sym)+table
def frame(*objects):
    return b'CMX1'+struct.pack('<I',len(objects))+b''.join(struct.pack('<I',len(x))+x for x in objects)
def imp(name,dll,flags=4):
    data=name+b'\0'+dll+b'\0'
    return struct.pack('<HHHHIIHH',0,0xffff,0,0x8664,0,len(data),0,flags)+data
def u32(b,at):return struct.unpack_from('<I',b,at)[0]
def u64(b,at):return struct.unpack_from('<Q',b,at)[0]
# Assemble small canonical relocation slots directly. The produced COFF is
# independent of the native linker and no external assembler is used.
def code_builder():
    code=bytearray();rels=[]
    def emit(h):code.extend(bytes.fromhex(h))
    def ref(h,sym,typ=4):
        emit(h);rels.append((len(code),sym,typ));code.extend(bytes(8 if typ==1 else 4))
    return code,rels,emit,ref
def application(typ=0x20, direct='e8', pointer=True):
    code,rels,e,r=code_builder()
    e('4883ec38');r('e8',1);e('89442420')
    # Original PID export through direct code thunk; zero is failure.
    r(direct,2);e('85c0740d8b4c2420')
    # RO function address points to the same abs thunk as helper's RW address.
    r('488b05',3);e('ffd04883c438c3')
    return obj([(b'.text',bytes(code),5,rels),(b'.rdata',bytes(8),4,[(0,4,1 if pointer else 2)])],
        [(b'cao_pfn',0,1,0x20,2),(b'helper_sum',0,0,0x20,2),(b'GetCurrentProcessId',0,0,typ,2),(b'ptr_ro',0,2,0,3),(b'abs',0,0,0x20,2)])
def helper(text=b'hello\0'):
    code,rels,e,r=code_builder()
    e('4883ec38');r('488d0d',1);r('e8',2);e('89442420')
    # Same symbol through direct thunk and IAT: compare actual returned length.
    r('488d0d',1);r('ff15',3);e('2b44242089442424')
    e('b9dbffffff');r('488b05',4);e('ffd003442420034424244883c438c3')
    return obj([(b'.text',bytes(code),5,rels),(b'.rdata',text,1,[]),(b'.data',bytes(8),4,[(0,5,1)])],
        [(b'helper_sum',0,1,0x20,2),(b'text',0,2,0,3),(b'lstrlenA',0,0,0x20,2),(b'__imp_lstrlenA',0,0,0,2),(b'ptr_rw',0,3,0,3),(b'abs',0,0,0x20,2)])
pid=imp(b'GetCurrentProcessId',b'KERNEL32.DLL')
strlen=imp(b'lstrlenA',b'kernel32.dll')
ab=imp(b'abs',b'msvcrt.dll')
def cohort(app=application(),worker=helper(),*extra):
    return b'CMX2'+frame(app,worker,pid,strlen,ab,*extra)[4:]
packet=cohort()
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
stdlib=(here/'stdlib-small.cao').read_bytes()
sha=lambda b:hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory() as td:
    d=Path(td);runner=[]
    if not native:
        h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
    def run(exe,*args,data=b'',base=None):
        e=env.copy()
        if base:e['CAO_PE_TEST_BASE']=base
        if native:
            with tempfile.TemporaryFile() as stream:
                stream.write(data);stream.seek(0);return sp.run([*runner,exe,*args],stdin=stream,env=e,capture_output=True,timeout=60)
        return sp.run([*runner,exe,*args],input=data,env=e,capture_output=True,timeout=60)
    def ok(name,data):
        r=run(dist/name,data=data);assert r.returncode==0,(name,r.returncode,r.stderr);return r.stdout
    rejects=0
    def bad(name,data):
        global rejects
        r=run(dist/name,data=data);assert r.returncode==1 and not r.stdout,(name,r.returncode);rejects+=1
    def execheck(img,want,tag,rebased=True):
        f=d/(tag+'.exe');f.write_bytes(img)
        for base in ([None] if native or not rebased else [None,'preferred','alternate']):
            result=run(f,base=base);assert result.returncode==want,(tag,base,result.returncode)
    carrier=ok('cao-coff-multi-link.exe',packet)
    assert carrier[:4]==b'CWP5' and ok('cao-coff-provider.exe',packet)==carrier
    rx,dl,mem,count=struct.unpack_from('<4I',carrier,8)
    off=24+rx+dl
    nsite,nimp=struct.unpack_from('<II',carrier,off)
    assert nsite==2 and nimp==3 and count==52 and len(carrier)==off+4*count
    sites=list(struct.unpack_from('<2I',carrier,off+8))
    assert sites==sorted(set(sites))
    rw=0x2000+((128+rx+4095)&~4095)
    values=[u64(carrier,24+site-0x2080 if site<rw else 24+rx+site-rw) for site in sites]
    # Both cross-object pointers resolved to exactly one RX thunk.
    assert values[0]==values[1];thunk=values[0]-0x400000-0x2080
    assert carrier[24+thunk:24+thunk+2]==b'\xff\x25'
    target=0x2080+thunk+6+struct.unpack_from('<i',carrier,24+thunk+2)[0]
    assert target==0x1140
    pe=ok('cao-coff-pe-link.exe',carrier);assert ok('cao-coff-build.exe',packet)==pe
    assert u32(pe,0x114)==120 and u32(pe,0x16c)==208 and pe[0xde]&0x60==0x60 and not pe[0x96]&1
    assert u32(pe,0xd4)==0x400 and u32(pe,0x19c)==0x400
    sections=[struct.unpack_from('<8sIIIIIIHHI',pe,0x188+40*i) for i in range(4)]
    assert sections[-1][0].rstrip(b'\0')==b'.reloc'
    rel=pe[sections[-1][4]:sections[-1][4]+sections[-1][1]]
    pos=0;actual=[]
    while pos<len(rel):
        page,sz=struct.unpack_from('<II',rel,pos);assert not page%4096 and sz>=12
        for r in struct.unpack_from('<'+'H'*((sz-8)//2),rel,pos+8):
            if r:assert r>>12==10;actual.append(page+(r&4095))
        pos+=sz
    assert actual==sites
    # Validate moved import raw bytes at their unchanged RVAs.
    assert u32(pe,0x400+40+16)==0x1120 and u32(pe,0x400+60+16)==0x1130 and u32(pe,0x400+80+16)==0x1140
    execheck(pe,42,'combined')
    fixed=ok('cao-coff-build.exe',b'CMX1'+packet[4:])
    execheck(fixed,42,'fixed-direct',False)
    # A direct tail jump uses the same compiler-generated import thunk
    # as CALL; no extra stack frame or base-dependent immediate.
    small=obj([(b'.text',bytes.fromhex('4883ec28e8000000004883c428c3'),5,[(5,1,4)])],
        [(b'cao_pfn',0,1,0x20,2),(b'helper_sum',0,0,0x20,2)])
    tail=obj([(b'.text',bytes.fromhex('b9d6ffffffe900000000'),5,[(6,1,4)])],
        [(b'helper_sum',0,1,0x20,2),(b'abs',0,0,0x20,2)])
    execheck(ok('cao-coff-build.exe',frame(small,tail,ab)),42,'direct-tail',False)
    def mut(b,at,val,fmt='I'):
        a=bytearray(b);struct.pack_into('<'+fmt,a,at,val);return bytes(a)
    # Direct import type, non-CALL/JMP code, image ADDR32, absent source and duplicate import name.
    invalid=[cohort(application(typ=0)),cohort(application(direct='90')),cohort(application(pointer=False)),
             b'CMX2'+frame(application(),helper(),pid,strlen)[4:],
             b'CMX2'+frame(application(),helper(),pid,strlen,ab,ab)[4:]]
    # Canonical call relocation nonzero addend from app's raw .text offset.
    invalid.append(cohort(mut(application(),100+14,1,'B')))
    for v in invalid:
        for name in ('cao-coff-multi-link.exe','cao-coff-provider.exe','cao-coff-build.exe'):bad(name,v)
    for v in (carrier[:-1],mut(carrier,20,51),mut(carrier,off,0),mut(carrier,off+4,0),
              mut(carrier,off+8+4,sites[0]),mut(carrier,off+8,0x1120),mut(carrier,off+16,0,'B'),
              mut(carrier,off+16+32,ord('/'),'B')):
        bad('cao-coff-pe-link.exe',v)
    request=b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+packet
    lock=ok('cao-coff-lock-author.exe',request)
    execheck(ok('cao-coff-build-stdlib.exe',lock),42,'locked')
    bad('cao-coff-lock-author.exe',b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+invalid[0])
    # Managed source/binary package, opt-in ASLR directive, lock replay.
    registry=d/'registry';lic=(repo/'LICENSE').read_bytes()
    aa=d/'abi';aa.write_bytes(abi);ws=d/'workspace'
    ws.write_text('CAO-WORKSPACE\t1\nimage\taslr\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
    def emitter(raw):
        current=0;lines=[]
        for byte in raw:
            delta=(byte-current+128)%256-128
            q,r=divmod(abs(delta),16);t,u=divmod(r,10)
            ops=('曹草','曹·','草·') if delta>=0 else ('操草','操·','草艹')
            lines.append(ops[0]*q+ops[1]*t+ops[2]*u+'·艹');current=byte
        return ('\n'.join(lines)+'\n').encode()
    def pack(name,version,objects,source=None,deps=(),emit=False):
        folder=name+'-'+version;p=registry/folder;(p/'objects').mkdir(parents=True,exist_ok=True);(p/'LICENSE').write_bytes(lic)
        rows=f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{sha(lic)}\n'
        if source:
            (p/'fragments').mkdir(exist_ok=True);(p/'fragments/main.cao').write_bytes(source);rows+=f'file\tfragment\tmain\t{sha(source)}\n'
        for key,raw in objects:
            if emit:
                raw=emitter(raw);(p/'objects'/f'{key}.cao').write_bytes(raw);rows+=f'file\tobject-source\t{key}\t{sha(raw)}\n'
            else:
                (p/'objects'/f'{key}.obj').write_bytes(raw);rows+=f'file\tobject\t{key}\t{sha(raw)}\n'
        (p/'cao.package').write_text(rows,newline='\n')
        if deps:(p/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{dep}\t{v}\n' for dep,v in deps),newline='\n')
        return f'package\t{name}\t{version}\t{folder}\n'
    rows=[pack('app','1.0.0',[('app',application())],stdlib,[('provider','^1.0.0')]),
          pack('provider','1.0.0',[('helper',helper())],deps=[('imports','1.0.0')]),
          pack('imports','1.0.0',[('a-pid',pid),('b-strlen',strlen),('c-abs',ab)],emit=True)]
    def reg(rows):(registry/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(rows),newline='\n')
    reg(rows)
    tool=dist/'cao-workspace-build.exe'
    def cmd(*args,want=0):
        r=run(tool,*args);assert r.returncode==want and not r.stdout,(args,r.returncode,r.stderr)
    dep=d/'dep';lk=d/'lk';out=d/'out.exe'
    cmd('--fresh-managed',registry,ws,aa,dep,lk,out);execheck(out.read_bytes(),42,'managed')
    review=d/'review.exe';cmd('--reviewed-managed',registry,ws,aa,dep,lk,review);assert review.read_bytes()==out.read_bytes()
    rows.append(pack('provider','1.1.0',[('helper',helper(b'hello!\0'))],deps=[('imports','1.0.0')],emit=True));reg(rows)
    dep2=d/'dep2';lk2=d/'lk2';out2=d/'out2.exe'
    cmd('--fresh-managed',registry,ws,aa,dep2,lk2,out2);execheck(out2.read_bytes(),43,'managed-upgrade')
    old=d/'old.exe';cmd('--replay',lk,old);assert old.read_bytes()==out.read_bytes()
    stale=d/'stale.exe';cmd('--reviewed-managed',registry,ws,aa,dep,lk2,stale,want=1);assert not stale.exists();rejects+=1
    print(f'CMX2/CWP5 named import thunks, direct/IAT calls and shared RO/RW relocated function pointers, managed 42->43 old42, {rejects} refusals. '+('Windows OS execution' if native else 'Linux Win64 ABI fixture imports and three load bases, not Windows OS'))
