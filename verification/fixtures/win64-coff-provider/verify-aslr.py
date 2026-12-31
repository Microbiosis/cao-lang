# SPDX-License-Identifier: MIT
"""Opt-in CMX2 relocation table tests; Linux ABI loading at alternate bases, not Windows OS."""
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
    return b'CMX2'+struct.pack('<I',len(objects))+b''.join(struct.pack('<I',len(x))+x for x in objects)
def u32(b,at):return struct.unpack_from('<I',b,at)[0]
def u64(b,at):return struct.unpack_from('<Q',b,at)[0]
app=obj([(b'.text',bytes.fromhex('4883ec28ff15000000004883c428c3'),5,[(6,1,4)]),
         (b'.rdata',bytes(8),4,[(0,2,1)])],
        [(b'cao_pfn',0,1,0x20,2),(b'local_pointer',0,2,0,3),(b'combine_arguments',0,0,0x20,2)])
def helper(code32=False):
    code=bytearray.fromhex('8d0411');rels=[]
    code.extend(bytes.fromhex('41ba' if code32 else '49ba'));rels.append((len(code),1,2 if code32 else 1));code.extend(bytes(4 if code32 else 8))
    code.extend(bytes.fromhex('41ff02410302'))
    for sym,op in [(2,'41ff02410302'),(3,'410302')]:
        code.extend(bytes.fromhex('4c8b15'));rels.append((len(code),sym,4));code.extend(bytes(4));code.extend(bytes.fromhex(op))
    code.extend(bytes.fromhex('49ba'));rels.append((len(code),4,1));code.extend(bytes(8));code.extend(bytes.fromhex('4103c2c3'))
    return obj([(b'.text',bytes(code),7,rels)],[(b'combine_arguments',0,1,0x20,2),(b'external_counter',0,0,0,2),
        (b'zero_ptr',0,0,0,2),(b'const_ptr',0,0,0,2),(b'scalar',2,-1,0,2)])
def storage(v):
    return obj([(b'.rdata',struct.pack('<Qi',0,0),4,[(0,2,1),(8,2,3)]),
                (b'.data',struct.pack('<I',v),7,[]),(b'.bss',4097,7,[])],
        [(b'const_ptr',0,1,0,2),(b'external_counter',0,2,0,2),(b'external_constant',0,0,0,2),(b'external_zero',0,3,0,2)])
ptr=obj([(b'.data',bytes(8),4,[(0,1,1)])],[(b'zero_ptr',0,1,0,2),(b'external_zero',0,0,0,2)])
constant=obj([(b'.rdata',struct.pack('<I',13),4,[])],[(b'external_constant',0,1,0,2)])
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
    def bad(name,data):
        r=run(dist/name,data=data);assert r.returncode==1 and not r.stdout,(name,r.returncode)
    def execheck(img,want,tag):
        f=d/(tag+'.exe');f.write_bytes(img)
        for base in ([None] if native else [None,'preferred','alternate']):
            result=run(f,base=base);assert result.returncode==want,(tag,base,result.returncode)
    packet=frame(app,helper(),storage(7),ptr,constant)
    carrier=ok('cao-coff-multi-link.exe',packet)
    assert carrier[:4]==b'CWP3' and ok('cao-coff-provider.exe',packet)==carrier
    rx,dl,mem,count=struct.unpack_from('<IIII',carrier,8)
    assert count==4 and mem>4096 and len(carrier)==24+rx+dl+4*count
    sites=list(struct.unpack_from('<4I',carrier,24+rx+dl))
    assert sites==sorted(set(sites))
    pe=ok('cao-coff-pe-link.exe',carrier)
    assert ok('cao-coff-build.exe',packet)==pe
    assert struct.unpack_from('<H',pe,0x86)[0]==4 and not pe[0x96]&1 and pe[0xde]&0x60==0x60
    assert u32(pe,0xd4)==0x400 and u64(pe,0xb0)==0x400000
    section=[struct.unpack_from('<8sIIIIIIHHI',pe,0x188+40*i) for i in range(4)]
    assert section[-1][0].rstrip(b'\0')==b'.reloc' and section[-1][-1]==0x42000040
    assert section[0][4]==0x400 and section[1][4]==0x800
    assert u32(pe,0x130)==section[-1][2] and u32(pe,0x134)==section[-1][1]
    rel=pe[section[-1][4]:section[-1][4]+section[-1][1]]
    pos=0;relocs=[];pages=[]
    while pos<len(rel):
        page,size=struct.unpack_from('<II',rel,pos);assert page%4096==0 and size>=12 and size%4==0
        pages.append(page)
        for value in struct.unpack_from('<'+'H'*((size-8)//2),rel,pos+8):
            assert value==0 or value>>12==10
            if value:relocs.append(page+(value&4095))
        pos+=size
    assert relocs==sites and len(pages)>=2 and pos==len(rel)
    execheck(pe,66,'rebased-direct')
    # 65 live objects through CMX2, with all the same DIR64 claims.
    names=[b'combine_arguments']+[f'aslrhop{i:03}'.encode() for i in range(1,60)]+[b'final_chain_entry']
    wrappers=[obj([(b'.text',bytes.fromhex('e900000000'),3,[(1,1,4)])],
        [(names[i],0,1,0x20,2),(names[i+1],0,0,0x20,2)]) for i in range(60)]
    renamed=helper().replace(b'combine_arguments\0',names[-1]+b'\0')
    assert len(renamed)==len(helper()) and renamed!=helper()
    wide_packet=frame(app,*wrappers,renamed,storage(7),ptr,constant)
    wide_carrier=ok('cao-coff-multi-link.exe',wide_packet)
    assert wide_carrier[:4]==b'CWP3' and ok('cao-coff-provider.exe',wide_packet)==wide_carrier
    wide_pe=ok('cao-coff-pe-link.exe',wide_carrier)
    assert ok('cao-coff-build.exe',wide_packet)==wide_pe
    execheck(wide_pe,66,'65-rebased-direct')
    # Read-only image without RW contributes a separate relocation section too.
    simple=obj([(b'.text',bytes.fromhex('8d0411c3'),5,[])],[(b'combine_arguments',0,1,0x20,2)])
    ro=ok('cao-coff-build.exe',frame(app,simple));assert struct.unpack_from('<H',ro,0x86)[0]==3
    execheck(ro,42,'rebased-ro')
    # No tracked base relocation / unsupported 32-bit image address.
    badpacket=frame(app,helper(True),storage(7),ptr,constant)
    nop=obj([(b'.text',bytes.fromhex('8d0411c3'),5,[])],[(b'cao_pfn',0,1,0x20,2)])
    for v in (badpacket,frame(nop,constant),packet+b'\0'):
        for name in ('cao-coff-multi-link.exe','cao-coff-provider.exe','cao-coff-build.exe'):bad(name,v)
    for offset,val in [(20,0),(20,257),(24+rx+dl,0x2020),(24+rx+dl+4,sites[0]),(24+rx+dl+4,sites[0]+4),(24+rx+dl+12,0xffffffff)]:
        b=bytearray(carrier);struct.pack_into('<I',b,offset,val);bad('cao-coff-pe-link.exe',b)
    b=bytearray(carrier);at=sites[0]-0x2080;struct.pack_into('<Q',b,24+at,0x1234);bad('cao-coff-pe-link.exe',b)
    bad('cao-coff-pe-link.exe',carrier[:-1])
    # Explicit author/lock/replay uses the same native CWB3 contract.
    request=b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+packet
    lock=ok('cao-coff-lock-author.exe',request)
    execheck(ok('cao-coff-build-stdlib.exe',lock),43,'locked')
    bad('cao-coff-lock-author.exe',b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+badpacket)
    # Independently declared binary objects (native prior emitter/lock path).
    registry=d/'registry'; lic=(repo/'LICENSE').read_bytes()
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
    rows=[pack('app','1.0.0',[],stdlib,[('provider','^1.0.0')]),
          pack('provider','1.0.0',[('start',app),('worker',helper()),('storage',storage(7)),('pointer',ptr),('constant',constant)])]
    def reg(rows): (registry/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(rows),newline='\n')
    reg(rows)
    tool=dist/'cao-workspace-build.exe'
    def cmd(*args,want=0):
        r=run(tool,*args);assert r.returncode==want and not r.stdout,(args,r.returncode,r.stderr)
    dep=d/'dep';lk=d/'lk';out=d/'out.exe'
    cmd('--fresh-managed',registry,ws,aa,dep,lk,out)
    execheck(out.read_bytes(),43,'managed')
    review=d/'review.exe';cmd('--reviewed-managed',registry,ws,aa,dep,lk,review);assert review.read_bytes()==out.read_bytes()
    rows.append(pack('provider','1.1.0',[('start',app),('worker',helper()),('storage',storage(8)),('pointer',ptr),('constant',constant)],emit=True));reg(rows)
    dep2=d/'dep2';lk2=d/'lk2';out2=d/'out2.exe';cmd('--fresh-managed',registry,ws,aa,dep2,lk2,out2)
    execheck(out2.read_bytes(),44,'managed-source-upgrade')
    assert b'CMX2' in lk2.read_bytes() and b'CMX2' in lk.read_bytes()
    old=d/'old.exe';cmd('--replay',lk,old);assert old.read_bytes()==out.read_bytes()
    stale=d/'stale.exe';cmd('--reviewed-managed',registry,ws,aa,dep,lk2,stale,want=1);assert not stale.exists()
    fixedws=d/'fixed';fixedws.write_bytes(ws.read_bytes().replace(b'image\taslr\n',b''))
    cmd('--reviewed-managed',registry,fixedws,aa,dep,lk,stale,want=1);assert not stale.exists()
    cmd('--fresh-managed',registry,ws,aa,dep2,lk2,out2,want=1)
    assert run(out2).returncode==44
    print('65 live CMX2 objects at all test load bases; CMX2/CWP3 DIR64 code and RO/RW data, actual indirect function/data/BSS, scalar and RVA excluded; managed 43->44 old43, 21 refusals including stale/occupied. '+('Windows OS execution' if native else 'Linux Win64 ABI harness: 3 load bases, not Windows OS'))
