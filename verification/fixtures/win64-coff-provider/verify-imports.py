# SPDX-License-Identifier: MIT
"""CMX1 short import objects to CWP4 named PE imports; actual Windows or limited Linux ABI fixture."""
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
def imp(name,dll,flags=4,ordinal=0):
    data=name+b'\0'+dll+b'\0'
    return struct.pack('<HHHHIIHH',0,0xffff,0,0x8664,0,len(data),ordinal,flags)+data
def u32(b,at):return struct.unpack_from('<I',b,at)[0]
def u64(b,at):return struct.unpack_from('<Q',b,at)[0]
# Cross-object call then an imported function pointer loaded through MOV.
# Preserve provider result in the stack home area; return zero on PID failure.
app_code=bytearray.fromhex('4883ec38e80000000089442420488b0500000000ffd085c074048b4424204883c438c3')
app=obj([(b'.text',bytes(app_code),5,[(5,1,4),(16,2,4)])],[(b'cao_pfn',0,1,0x20,2),(b'helper_sum',0,0,0x20,2),(b'__imp_GetCurrentProcessId',0,0,0,2)])
def helper(text=b'hello\0'):
    # lstrlenA(text) + abs(-37); two imported calls, distinct DLLs.
    code=bytes.fromhex('4883ec38488d0d00000000ff150000000089442420b9dbffffffff1500000000034424204883c438c3')
    return obj([(b'.text',code,5,[(7,1,4),(13,2,4),(28,3,4)]),(b'.rdata',text,1,[])],
        [(b'helper_sum',0,1,0x20,2),(b'text',0,2,0,3),(b'__imp_lstrlenA',0,0,0,2),(b'__imp_abs',0,0,0,2)])
pid=imp(b'GetCurrentProcessId',b'KERNEL32.DLL')
strlen=imp(b'lstrlenA',b'kernel32.dll')
ab=imp(b'abs',b'msvcrt.dll')
packet=frame(app,helper(),pid,strlen,ab)
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
stdlib=(here/'stdlib-small.cao').read_bytes()
sha=lambda b:hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory() as td:
    d=Path(td);runner=[]
    if not native:
        h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
    def run(exe,*args,data=b'',base=None):
        test_env=dict(env)
        if base is not None:test_env['CAO_PE_TEST_BASE']=base
        if native:
            with tempfile.TemporaryFile() as stream:
                stream.write(data);stream.seek(0);return sp.run([*runner,exe,*args],stdin=stream,env=test_env,capture_output=True,timeout=60)
        return sp.run([*runner,exe,*args],input=data,env=test_env,capture_output=True,timeout=60)
    def ok(name,data):
        r=run(dist/name,data=data);assert r.returncode==0,(name,r.returncode,r.stderr);return r.stdout
    rejects=0
    def bad(name,data):
        global rejects
        r=run(dist/name,data=data);assert r.returncode==1 and not r.stdout,(name,r.returncode);rejects+=1
    def execheck(img,want,tag):
        f=d/(tag+'.exe');f.write_bytes(img)
        result=run(f);assert result.returncode==want,(tag,result.returncode)
    carrier=ok('cao-coff-multi-link.exe',packet)
    assert carrier[:4]==b'CWP4' and ok('cao-coff-provider.exe',packet)==carrier
    rx,dl,mem,count=struct.unpack_from('<4I',carrier,8)
    assert count==48 and dl==mem==0 and len(carrier)==24+rx+64*3
    pe=ok('cao-coff-pe-link.exe',carrier);assert ok('cao-coff-build.exe',packet)==pe
    assert u32(pe,0x110)==0x1000 and u32(pe,0x114)==120 and u32(pe,0x168)==0x1080 and u32(pe,0x16c)==208
    names=[]
    for i in range(3):
        ilt,_,_,dll,slot=struct.unpack_from('<5I',pe,0x200+40+20*i)
        assert ilt==0x11a0+i*16 and slot==0x1120+i*16
        name=u64(pe,ilt-0xe00);assert name==u64(pe,slot-0xe00)
        assert u64(pe,ilt-0xe00+8)==u64(pe,slot-0xe00+8)==0
        def z(rva):return pe[rva-0xe00:].split(b'\0',1)[0]
        names.append((z(dll),z(name+2)))
    assert names==[(b'kernel32.dll',b'GetCurrentProcessId'),(b'kernel32.dll',b'lstrlenA'),(b'msvcrt.dll',b'abs')]
    execheck(pe,42,'direct')
    # One and two imported symbols, including canonical tail JMP and RW presence.
    small=obj([(b'.text',bytes.fromhex('4883ec28e8000000004883c428c3'),5,[(5,1,4)])],
        [(b'cao_pfn',0,1,0x20,2),(b'helper_sum',0,0,0x20,2)])
    tail=obj([(b'.text',bytes.fromhex('b9d6ffffffff2500000000'),5,[(7,1,4)]),
              (b'.data',bytes(4),3,[])],
        [(b'helper_sum',0,1,0x20,2),(b'__imp_abs',0,0,0,2),(b'writable',0,2,0,3)])
    for n,objects in ((1,(small,tail,ab)),(2,(small,helper(),strlen,ab))):
        data=frame(*objects);c=ok('cao-coff-multi-link.exe',data)
        assert u32(c,20)==16*n
        im=ok('cao-coff-pe-link.exe',c);assert im==ok('cao-coff-build.exe',data)
        assert u32(im,0x114)==20*(3+n) and u32(im,0x16c)==160+16*n
        execheck(im,42,f'direct-{n}')
    repeated=obj([(b'.text',bytes.fromhex('4883ec28e80000000089c1488b0500000000ffd04883c428c3'),5,[(5,1,4),(14,2,4)])],
        [(b'cao_pfn',0,1,0x20,2),(b'helper_sum',0,0,0x20,2),(b'__imp_abs',0,0,0,2)])
    c=ok('cao-coff-multi-link.exe',frame(repeated,ab,tail))
    assert u32(c,20)==16
    execheck(ok('cao-coff-pe-link.exe',c),42,'shared-slot')
    # IMPORT_DATA (named) shares the ordinary PE IAT but does not permit a
    # direct thunk or a CALL/JMP through the data slot. Two independent objects
    # write then read the same DLL variable; a third import is not needed.
    datum=imp(b'_fmode',b'msvcrt.dll',5)
    data_app=obj([(b'.text',bytes.fromhex('4883ec28e800000000488b05000000008b08f7d9ff15000000004883c428c3'),5,
                   [(5,1,4),(12,2,4),(22,3,4)])],
                 [(b'cao_pfn',0,1,0x20,2),(b'helper_sum',0,0,0x20,2),
                  (b'__imp__fmode',0,0,0,2),(b'__imp_abs',0,0,0,2)])
    def data_helper(value=42):
        code=bytes.fromhex('488b0500000000c700')+struct.pack('<I',value)+b'\xc3'
        return obj([(b'.text',code,5,[(3,1,4)])],
                   [(b'helper_sum',0,1,0x20,2),(b'__imp__fmode',0,0,0,2)])
    data_pkt=frame(data_app,data_helper(),datum,ab)
    data_carrier=ok('cao-coff-multi-link.exe',data_pkt)
    assert data_carrier[:4]==b'CWP4' and u32(data_carrier,20)==32
    data_image=ok('cao-coff-pe-link.exe',data_carrier)
    assert data_image==ok('cao-coff-build.exe',data_pkt)
    execheck(data_image,42,'data-mixed')
    # The ordinary import directory also composes with a real DIR64 site.
    # Call an independent provider through a relocated RO function pointer.
    aslr_app=obj([(b'.text',bytes.fromhex('4883ec28ff1500000000488b05000000008b08f7d9ff15000000004883c428c3'),5,
                   [(6,4,4),(13,2,4),(23,3,4)]),
                  (b'.rdata',bytes(8),4,[(0,1,1)])],
                 [(b'cao_pfn',0,1,0x20,2),(b'helper_sum',0,0,0x20,2),
                  (b'__imp__fmode',0,0,0,2),(b'__imp_abs',0,0,0,2),(b'ptr',0,2,0,3)])
    aslr_pkt=b'CMX2'+frame(aslr_app,data_helper(),datum,ab)[4:]
    aslr_carrier=ok('cao-coff-multi-link.exe',aslr_pkt)
    assert aslr_carrier[:4]==b'CWP5'
    aslr_image=ok('cao-coff-pe-link.exe',aslr_carrier)
    assert aslr_image==ok('cao-coff-build.exe',aslr_pkt)
    f=d/'data-aslr.exe';f.write_bytes(aslr_image)
    for base in (None,) if native else (None,'preferred','alternate'):
        r=run(f,base=base);assert r.returncode==42,(base,r.returncode,r.stderr)
    # Lock the short import and both object payloads exactly.
    data_req=b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+data_pkt
    data_lock=ok('cao-coff-lock-author.exe',data_req)
    execheck(ok('cao-coff-build-stdlib.exe',data_lock),42,'data-locked')
    bare=obj([(b'.text',bytes.fromhex('e900000000'),5,[(1,1,4)])],
              [(b'helper_sum',0,1,0x20,2),(b'_fmode',0,0,0x20,2)])
    through=obj([(b'.text',bytes.fromhex('ff2500000000'),5,[(2,1,4)])],
              [(b'helper_sum',0,1,0x20,2),(b'__imp__fmode',0,0,0,2)])
    for broken in (frame(small,bare,datum),frame(small,through,datum),
                   frame(data_app,data_helper(),datum),frame(data_app,data_helper(),datum,ab,datum)):
        for name in ('cao-coff-multi-link.exe','cao-coff-provider.exe','cao-coff-build.exe'):
            bad(name,broken)
    def mut(b,at,val,fmt='H'):
        a=bytearray(b);struct.pack_into('<'+fmt,a,at,val);return bytes(a)
    # Unresolved, duplicate, unsupported short import flags and ABI shape;
    # ASLR remains a separate profile; no unused dependency injection.
    invalid=[frame(app,helper(),pid,strlen),frame(app,helper(),pid,strlen,ab,ab),
             frame(app,helper(),pid,strlen,imp(b'abs',b'msvcrt.dll',5)),
             frame(app,helper(),pid,strlen,imp(b'abs',b'msvcrt.dll',0)),
             frame(app,helper(),pid,strlen,mut(ab,6,0x14c)),
             frame(app,helper(),pid,strlen,ab+b'\0'),frame(app,helper(),pid,strlen,ab,imp(b'unused',b'msvcrt.dll')),
             b'CMX2'+packet[4:]]
    # Invalid imported relocation addend / opcode, and reserved-name collision.
    invalid.append(frame(mut(app,60+16,1,'I'),helper(),pid,strlen,ab))
    invalid.append(frame(mut(app,60+14,0x01,'B'),helper(),pid,strlen,ab))
    collision=obj([(b'.rdata',bytes(8),4,[])],[(b'__imp_abs',0,1,0,2)])
    invalid.append(frame(app,helper(),pid,strlen,ab,collision))
    for b in invalid:
        for name in ('cao-coff-multi-link.exe','cao-coff-provider.exe','cao-coff-build.exe'):
            bad(name,b)
    for b in (carrier[:-1],mut(carrier,20,47,'I'),mut(carrier,24+rx,0,'B'),mut(carrier,24+rx+32,ord('/'),'B')):
        bad('cao-coff-pe-link.exe',b)
    dual=bytearray(carrier);dual[24+rx+64:24+rx+96]=dual[24+rx:24+rx+32];bad('cao-coff-pe-link.exe',dual)
    request=b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+packet
    lock=ok('cao-coff-lock-author.exe',request)
    execheck(ok('cao-coff-build-stdlib.exe',lock),42,'locked')
    bad('cao-coff-lock-author.exe',b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+invalid[0])
    # Managed source/binary package, transitive lock/replay and upgrade.
    registry=d/'registry';lic=(repo/'LICENSE').read_bytes()
    aa=d/'abi';aa.write_bytes(abi);ws=d/'workspace'
    ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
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
    rows=[pack('app','1.0.0',[('app',app)],stdlib,[('provider','^1.0.0')]),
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
    stale=d/'stale.exe';cmd('--reviewed-managed',registry,ws,aa,dep,lk2,stale,want=1);assert not stale.exists()
    rejects+=1
    # A fresh managed registry selects the mixed function/data source package.
    registry=d/'data-registry'
    rows=[pack('app','1.0.0',[('app',data_app)],stdlib,[('provider','^1.0.0')]),
          pack('provider','1.0.0',[('helper',data_helper())],deps=[('imports','1.0.0')],emit=True),
          pack('imports','1.0.0',[('a-data',datum),('b-abs',ab)],emit=True)]
    reg(rows)
    dep=d/'data-dep';lk=d/'data-lk';out=d/'data-out.exe'
    cmd('--fresh-managed',registry,ws,aa,dep,lk,out);execheck(out.read_bytes(),42,'managed-data')
    rows.append(pack('provider','1.1.0',[('helper',data_helper(43))],deps=[('imports','1.0.0')],emit=True));reg(rows)
    dep2=d/'data-dep2';lk2=d/'data-lk2';out2=d/'data-out2.exe'
    cmd('--fresh-managed',registry,ws,aa,dep2,lk2,out2);execheck(out2.read_bytes(),43,'managed-data-upgrade')
    old=d/'data-old.exe';cmd('--replay',lk,old);assert old.read_bytes()==out.read_bytes()
    stale=d/'data-stale.exe';cmd('--reviewed-managed',registry,ws,aa,dep,lk2,stale,want=1);assert not stale.exists();rejects+=1
    print('Named IMPORT_DATA + IMPORT_CODE: IAT data write/read across objects, locked and managed 42->43 old42; 13 data-specific refusals.')
    print(f'CMX1/CWP4 three named imports across two DLLs, real indirect calls and pointers, managed 42->43 old42, {rejects} refusals. '+('Windows OS execution' if native else 'Linux Win64 ABI fixture imports, not Windows OS'))
    # Ordinal short imports use the PE32+ ordinal bit, not a hint/name RVA.
    # On Windows select actual exported ordinals at test time; on Linux use
    # only the explicitly synthetic harness mappings (same ordinal, two DLLs).
    def exported_ordinal(dll,name,fallback):
        if not native:return fallback
        import ctypes
        lib=ctypes.WinDLL(dll.decode());base=lib._handle
        def read(off,n):return ctypes.string_at(base+off,n)
        pe=struct.unpack('<I',read(0x3c,4))[0]
        assert read(pe,4)==b'PE\0\0' and struct.unpack('<H',read(pe+24,2))[0]==0x20b
        er,es=struct.unpack('<II',read(pe+24+112,8));assert er and es>=40
        ordinal_base,nf,nn,fr,nr,orr=struct.unpack('<6I',read(er+16,24))
        for i in range(nn):
            nrva=struct.unpack('<I',read(nr+4*i,4))[0]
            if ctypes.string_at(base+nrva)==name:
                index=struct.unpack('<H',read(orr+2*i,2))[0]
                assert index<nf and 0<ordinal_base+index<=65535
                return ordinal_base+index
        raise AssertionError((dll,name,'missing actual export'))
    num_pid=exported_ordinal(b'kernel32.dll',b'GetCurrentProcessId',101)
    num_abs=exported_ordinal(b'msvcrt.dll',b'abs',101)
    num_data=exported_ordinal(b'msvcrt.dll',b'_fmode',102)
    ord_pid=imp(b'GetCurrentProcessId',b'KERNEL32.DLL',0,num_pid)
    ord_abs=imp(b'abs',b'msvcrt.dll',0,num_abs)
    ord_data=imp(b'_fmode',b'msvcrt.dll',1,num_data)
    def check_table(image,expected,both=False):
        raw=0x400 if both else 0x200
        result=[]
        for i,want in enumerate(expected):
            ilt,_,_,dll,slot=struct.unpack_from('<5I',image,raw+40+20*i)
            at=lambda r:raw+r-0x1000
            v=u64(image,at(ilt));assert v==u64(image,at(slot))
            assert u64(image,at(ilt)+8)==u64(image,at(slot)+8)==0
            dn=image[at(dll):].split(b'\0',1)[0]
            if v>>63:
                assert v==0x8000000000000000|want[1]
                result.append((dn,v&65535))
            else:result.append((dn,image[at(v)+2:].split(b'\0',1)[0]))
        assert result==expected,(result,expected)
    ordinal_packet=frame(app,helper(),ord_pid,strlen,ord_abs)
    ca=ok('cao-coff-multi-link.exe',ordinal_packet)
    assert ca[:4]==b'CWP4'
    pe=ok('cao-coff-pe-link.exe',ca);assert pe==ok('cao-coff-build.exe',ordinal_packet)
    check_table(pe,[(b'kernel32.dll',num_pid),(b'kernel32.dll',b'lstrlenA'),(b'msvcrt.dll',num_abs)])
    execheck(pe,42,'ordinal-mixed')
    # Local symbol need not match the name of the export; exercise direct tail thunk.
    alias=imp(b'abs_alias',b'msvcrt.dll',0,num_abs)
    alias_helper=obj([(b'.text',bytes.fromhex('b9d6ffffffe900000000'),5,[(6,1,4)])],
        [(b'helper_sum',0,1,0x20,2),(b'abs_alias',0,0,0x20,2)])
    execheck(ok('cao-coff-build.exe',frame(small,alias_helper,alias)),42,'ordinal-direct-alias')
    # Full 16-bit ordinal range in PE metadata, no assumption that this
    # arbitrary high ordinal exists on the host's DLL.
    high=ok('cao-coff-build.exe',frame(small,alias_helper,imp(b'abs_alias',b'msvcrt.dll',0,65535)))
    check_table(high,[(b'msvcrt.dll',65535)])
    # Ordinal data and function compose with actual DIR64 relocation sites.
    ord_aslr=b'CMX2'+frame(aslr_app,data_helper(),ord_data,ord_abs)[4:]
    ca2=ok('cao-coff-multi-link.exe',ord_aslr);assert ca2[:4]==b'CWP5'
    image=ok('cao-coff-pe-link.exe',ca2);assert image==ok('cao-coff-build.exe',ord_aslr)
    check_table(image,[(b'msvcrt.dll',num_data),(b'msvcrt.dll',num_abs)],True)
    f=d/'ordinal-aslr.exe';f.write_bytes(image)
    for base in (None,) if native else (None,'preferred','alternate'):
        r=run(f,base=base);assert r.returncode==42,(base,r.returncode,r.stderr)
    ordinal_req=b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+ordinal_packet
    ordinal_lock=ok('cao-coff-lock-author.exe',ordinal_req)
    execheck(ok('cao-coff-build-stdlib.exe',ordinal_lock),42,'ordinal-locked')
    before=rejects
    for broken in (frame(app,helper(),imp(b'GetCurrentProcessId',b'kernel32.dll',0),strlen,ord_abs),
                   frame(app,helper(),ord_pid,strlen,imp(b'abs',b'msvcrt.dll',2,num_abs)),
                   frame(app,helper(),ord_pid,strlen,ord_abs,alias),
                   frame(small,bare,ord_data),frame(small,through,ord_data)):
        for toolname in ('cao-coff-multi-link.exe','cao-coff-provider.exe','cao-coff-build.exe'):bad(toolname,broken)
    at=24+u32(ca,8)+u32(ca,12)
    for bad_carrier in (mut(ca,at+1,0),mut(ca,at+3,1,'B'),mut(ca,at,0,'B')):
        bad('cao-coff-pe-link.exe',bad_carrier)
    # A fresh managed package emits ordinal objects from Cao source, then
    # upgrade/replay preserves exact old objects and the DLL/ordinal pair.
    registry=d/'ordinal-registry'
    rows=[pack('app','1.0.0',[('app',data_app)],stdlib,[('provider','^1.0.0')]),
          pack('provider','1.0.0',[('helper',data_helper())],deps=[('imports','1.0.0')],emit=True),
          pack('imports','1.0.0',[('a-data',ord_data),('b-abs',ord_abs)],emit=True)]
    reg(rows)
    dep=d/'ordinal-dep';lk=d/'ordinal-lk';out=d/'ordinal-out.exe'
    cmd('--fresh-managed',registry,ws,aa,dep,lk,out);execheck(out.read_bytes(),42,'managed-ordinal')
    review=d/'ordinal-reviewed.exe';cmd('--reviewed-managed',registry,ws,aa,dep,lk,review);assert review.read_bytes()==out.read_bytes()
    rows.append(pack('provider','1.1.0',[('helper',data_helper(43))],deps=[('imports','1.0.0')],emit=True));reg(rows)
    dep2=d/'ordinal-dep2';lk2=d/'ordinal-lk2';out2=d/'ordinal-out2.exe'
    cmd('--fresh-managed',registry,ws,aa,dep2,lk2,out2);execheck(out2.read_bytes(),43,'managed-ordinal-upgrade')
    old=d/'ordinal-old.exe';cmd('--replay',lk,old);assert old.read_bytes()==out.read_bytes();execheck(old.read_bytes(),42,'managed-ordinal-old')
    stale=d/'ordinal-stale.exe';cmd('--reviewed-managed',registry,ws,aa,dep,lk2,stale,want=1);assert not stale.exists();rejects+=1
    print(f'Ordinal IMPORT_CODE/DATA: named+ordinal, direct alias thunk, DIR64 three Linux bases or native OS, managed upgrade/replay, {rejects-before} refusals.')

    # Real LLVM/MS archive format: two linker-member indexes and standard
    # descriptor/null-thunk COFF metadata, plus unused short imports.
    karchive=(here/'import-kernel32.lib').read_bytes()
    marchive=(here/'import-msvcrt.lib').read_bytes()
    apk=frame(app,helper(),karchive,marchive)
    archive_pe=ok('cao-coff-build.exe',apk)
    assert archive_pe==ok('cao-coff-build.exe',packet)
    assert ok('cao-coff-pe-link.exe',ok('cao-coff-multi-link.exe',apk))==archive_pe
    execheck(archive_pe,42,'import-archive')
    # Keep ordinary explicit imports authoritative over identical archive members.
    assert ok('cao-coff-build.exe',frame(app,helper(),pid,strlen,ab,karchive,marchive))==archive_pe
    # Canonical short-member archives can carry target-specific ordinals
    # selected at runtime on the actual OS, or synthetic Linux fixture values.
    def archive(*members):
        out=bytearray(b'!<arch>\n')
        for i,member in enumerate(members):
            name=f'm{i}.obj/'.encode()
            out+=name.ljust(16)+b'0'.ljust(12)+b'0'.ljust(6)+b'0'.ljust(6)+b'644'.ljust(8)+str(len(member)).encode().ljust(10)+b'`\n'+member
            if len(member)&1:out+=b'\n'
        return bytes(out)
    # Order matches explicit short imports; an unused symbol never consumes IAT.
    oa=archive(ord_data,ord_abs,imp(b'never_used',b'msvcrt.dll'))
    ap2=b'CMX2'+frame(aslr_app,data_helper(),oa)[4:]
    assert ok('cao-coff-build.exe',ap2)==image
    f=d/'archive-aslr.exe';f.write_bytes(image)
    for base in (None,) if native else (None,'preferred','alternate'):
        assert run(f,base=base).returncode==42
    locked=ok('cao-coff-lock-author.exe',b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+apk)
    execheck(ok('cao-coff-build-stdlib.exe',locked),42,'archive-locked')
    # GNU long-name table and reference; no index authority.
    def record(name,raw):
        return name.ljust(16)+b'0'.ljust(12)+b'0'.ljust(6)+b'0'.ljust(6)+b'644'.ljust(8)+str(len(raw)).encode().ljust(10)+b'`\n'+raw+(b'\n' if len(raw)&1 else b'')
    long_archive=b'!<arch>\n'+record(b'//',b'long_import_member.obj/\n')+record(b'/0',ord_abs)
    execheck(ok('cao-coff-build.exe',frame(small,tail,long_archive)),42,'archive-long-name')
    before=rejects
    for malformed in (frame(app,helper(),karchive,marchive[:-1]),
                      frame(app,helper(),karchive,archive(ab,ab)),
                      frame(app,helper(),karchive,archive(datum)),
                      frame(app,helper(),karchive,archive(imp(b'abs',b'msvcrt.dll',0))),
                      frame(app,helper(),karchive,marchive+b'junk'),
                      frame(small,tail,b'!<arch>\n'+record(b'/99',ord_abs))):
        for toolname in ('cao-coff-multi-link.exe','cao-coff-provider.exe','cao-coff-build.exe'):bad(toolname,malformed)
    registry=d/'archive-registry'
    rows=[pack('app','1.0.0',[('app',app)],stdlib,[('provider','^1.0.0')]),
          pack('provider','1.0.0',[('helper',helper())],deps=[('imports','^1.0.0')],emit=True),
          pack('imports','1.0.0',[('a-kernel',karchive),('b-msvcrt',marchive)],emit=True)]
    reg(rows)
    dep=d/'archive-dep';lk=d/'archive-lk';out=d/'archive-out.exe'
    cmd('--fresh-managed',registry,ws,aa,dep,lk,out);execheck(out.read_bytes(),42,'managed-archive')
    assert out.read_bytes()==ok('cao-coff-build-stdlib.exe',locked)
    # Unused member mutation changes the complete archive/lock, not the image.
    changed=marchive.replace(b'unused_msvcrt',b'unused_msvcrx')
    assert changed!=marchive
    rows.append(pack('imports','1.1.0',[('a-kernel',karchive),('b-msvcrt',changed)],emit=True));reg(rows)
    dep2=d/'archive-dep2';lk2=d/'archive-lk2';out2=d/'archive-out2.exe'
    cmd('--fresh-managed',registry,ws,aa,dep2,lk2,out2)
    assert out.read_bytes()==out2.read_bytes() and lk.read_bytes()!=lk2.read_bytes()
    stale=d/'archive-stale.exe';cmd('--reviewed-managed',registry,ws,aa,dep,lk2,stale,want=1);assert not stale.exists();rejects+=1
    old=d/'archive-old.exe';cmd('--replay',lk,old);assert old.read_bytes()==out.read_bytes()
    rows.append(pack('provider','1.1.0',[('helper',helper(b'hello!\0'))],deps=[('imports','^1.0.0')],emit=True));reg(rows)
    dep3=d/'archive-dep3';lk3=d/'archive-lk3';out3=d/'archive-out3.exe'
    cmd('--fresh-managed',registry,ws,aa,dep3,lk3,out3);execheck(out3.read_bytes(),43,'managed-archive-upgrade')
    review=d/'archive-review.exe';cmd('--reviewed-managed',registry,ws,aa,dep3,lk3,review);assert review.read_bytes()==out3.read_bytes()
    print(f'Native import archives: real LLVM dual-index and descriptor members, unused import selection, ordinal DIR64, full archive lock/replay, upgrade 42->43; {rejects-before} refusals.')

    # Ordinary static COFF members: a provider pulls a previously scanned
    # leaf; a third, unreferenced member never contributes to the image.
    leaf=lambda v:obj([(b'.text',b'\xb8'+struct.pack('<I',v)+b'\xc3',5,[])],[(b'leaf',0,1,0x20,2)])
    provider=obj([(b'.text',bytes.fromhex('e900000000'),5,[(1,1,4)])],
                 [(b'helper_sum',0,1,0x20,2),(b'leaf',0,0,0x20,2)])
    unused=obj([(b'.text',bytes.fromhex('b863000000c3'),5,[])],[(b'unused',0,1,0x20,2)])
    static=(here/'static-recursive.lib').read_bytes()
    direct=frame(small,provider,leaf(42))
    expect=ok('cao-coff-build.exe',direct)
    assert ok('cao-coff-build.exe',frame(small,static))==expect
    assert ok('cao-coff-build.exe',frame(small,archive(leaf(42),provider,unused)))==expect
    assert ok('cao-coff-build.exe',frame(small,provider,static))==expect
    assert ok('cao-coff-build.exe',frame(small,archive(leaf(42)),archive(provider)))==expect
    execheck(expect,42,'static-recursive')
    # Mixed ordinary member and actual DLL import archive, with explicit
    # provider precedence and imports demanded by the selected member.
    mixed=frame(small,archive(tail),marchive)
    assert ok('cao-coff-build.exe',mixed)==ok('cao-coff-build.exe',frame(small,tail,ab))
    execheck(ok('cao-coff-build.exe',mixed),42,'mixed-static-import')
    assert ok('cao-coff-build.exe',frame(small,archive(ab,tail)))==ok('cao-coff-build.exe',mixed)
    assert ok('cao-coff-build.exe',frame(app,helper(),karchive,archive(ab,helper())))==archive_pe
    before=rejects
    conflict=obj([(b'.text',bytes.fromhex('b82a000000c3'),5,[])],
                 [(b'leaf',0,1,0x20,2),(b'cao_pfn',0,1,0x20,2)])
    corrupt=bytearray(unused);corrupt[0]=0
    for malformed in (frame(small,archive(provider)),frame(small,archive(leaf(42))),
                      frame(small,archive(provider,conflict)),frame(small,archive(provider,leaf(42),corrupt)),
                      frame(small,static[:-1])):
        for t in ('cao-coff-multi-link.exe','cao-coff-provider.exe','cao-coff-build.exe'):bad(t,malformed)
    registry=d/'static-registry'
    rows=[pack('app','1.0.0',[('app',small)],stdlib,[('provider','^1.0.0')]),
          pack('provider','1.0.0',[('static',static)],emit=True)]
    reg(rows)
    dep=d/'static-dep';lk=d/'static-lk';out=d/'static-out.exe'
    cmd('--fresh-managed',registry,ws,aa,dep,lk,out);execheck(out.read_bytes(),42,'managed-static')
    lock=out.read_bytes()
    unused_changed=unused.replace(b'\x63\x00\x00\x00',b'\x64\x00\x00\x00')
    assert unused_changed!=unused and static.count(unused)==1
    changed_static=static.replace(unused,unused_changed)
    rows.append(pack('provider','1.0.1',[('static',changed_static)],emit=True));reg(rows)
    du=d/'static-depu';lu=d/'static-lku';ou=d/'static-outu.exe'
    cmd('--fresh-managed',registry,ws,aa,du,lu,ou)
    assert ou.read_bytes()==lock and lu.read_bytes()!=lk.read_bytes()
    rows.append(pack('provider','1.1.0',[('static',archive(leaf(43),provider,unused))],emit=True));reg(rows)
    dep2=d/'static-dep2';lk2=d/'static-lk2';out2=d/'static-out2.exe'
    cmd('--fresh-managed',registry,ws,aa,dep2,lk2,out2);execheck(out2.read_bytes(),43,'managed-static-upgrade')
    old=d/'static-old.exe';cmd('--replay',lk,old);assert old.read_bytes()==lock
    stale=d/'static-stale.exe';cmd('--reviewed-managed',registry,ws,aa,dep,lk2,stale,want=1);assert not stale.exists();rejects+=1
    review=d/'static-review.exe';cmd('--reviewed-managed',registry,ws,aa,dep2,lk2,review);assert review.read_bytes()==out2.read_bytes()
    print(f'Ordinary COFF archives: real LLVM .lib; recursively selected members, mixed short imports, explicit precedence, source-managed upgrade 42->43 and old lock, {rejects-before} refusals.')

    # Wide import directory: four, five and six actual imported symbols.
    # Preserve the original IAT/ILT addresses; directory moves to tail only
    # for wide profiles. Calls check pseudo-handles, data write/read/restore.
    process_imp=imp(b'GetCurrentProcess',b'kernel32.dll')
    thread_imp=imp(b'GetCurrentThread',b'kernel32.dll')
    def wide_helper(n,text=b'hello\0',aslr=False):
        code=bytearray();rels=[];jumps=[]
        rows=[(b'helper_sum',0,1,0x20,2),(b'text',0,2,0,3)]
        def e(h): code.extend(bytes.fromhex(h))
        def refer(h,symbol):
            e(h);rels.append((len(code),symbol,4));e('00000000')
        def ext(name):
            rows.append((b'__imp_'+name,0,0,0,2));return len(rows)-1
        def fail_if_ne():
            e('0f85');jumps.append(len(code));e('00000000')
        e('4883ec38');refer('488d0d',1);refer('ff15',ext(b'lstrlenA'));e('89442420')
        e('b9dbffffff');refer('ff15',ext(b'abs'));e('01442420')
        refer('ff15',ext(b'GetCurrentProcess'));e('4883f8ff');fail_if_ne()
        if n>=5:
            refer('ff15',ext(b'GetCurrentThread'));e('4883f8fe');fail_if_ne()
        if n>=6:
            refer('488b05',ext(b'_fmode'));e('8b08c70025000000833825');fail_if_ne();e('8908')
        if aslr:
            rows.append((b'pointer',0,3,0,3))
            refer('488b05',len(rows)-1);refer('488d0d',0);e('4839c8');fail_if_ne()
        e('8b4424204883c438c3');fail=len(code);e('31c04883c438c3')
        for j in jumps:struct.pack_into('<i',code,j,fail-j-4)
        sections=[(b'.text',bytes(code),5,rels),(b'.rdata',text,1,[])]
        if aslr:sections.append((b'.data',bytes(8),4,[(0,0,1)]))
        return obj(sections,rows)
    before=rejects
    all_imports=[pid,strlen,ab,process_imp,thread_imp,datum]
    for n in (4,5,6):
        wide=frame(app,wide_helper(n),*all_imports[:n])
        carrier_w=ok('cao-coff-multi-link.exe',wide)
        assert u32(carrier_w,20)==16*n and carrier_w==ok('cao-coff-provider.exe',wide)
        image=ok('cao-coff-pe-link.exe',carrier_w)
        assert image==ok('cao-coff-build.exe',wide)
        assert u32(image,0x110)==0x1348 and u32(image,0x114)==20*(3+n) and u32(image,0x16c)==160+16*n
        assert image[0x200+0x348:0x200+0x348+40]==pe[0x200:0x200+40]
        actual=[];dlls={}
        for i in range(n):
            ilt,_,_,dll,slot=struct.unpack_from('<5I',image,0x200+0x348+40+20*i)
            assert ilt==0x11a0+i*16 and slot==0x1120+i*16
            hint=u64(image,ilt-0xe00)
            assert hint==u64(image,slot-0xe00) and 0x1000<=hint<0x107e and 0x1000<=dll<0x1080
            lib=image[dll-0xe00:].split(b'\0',1)[0]
            name=image[hint+2-0xe00:].split(b'\0',1)[0]
            if lib in dlls:assert dlls[lib]==dll
            dlls[lib]=dll
            actual.append((lib,name))
        assert len(actual)==n and len(dlls)==2
        execheck(image,42,f'wide-{n}')
    wide_packet=frame(app,wide_helper(6),*all_imports)
    wide_aslr=frame(app,wide_helper(6,aslr=True),*all_imports).replace(b'CMX1',b'CMX2',1)
    wide_carrier=ok('cao-coff-multi-link.exe',wide_aslr);assert wide_carrier[:4]==b'CWP5'
    wide_image=ok('cao-coff-pe-link.exe',wide_carrier)
    assert wide_image==ok('cao-coff-build.exe',wide_aslr)
    execheck(wide_image,42,'wide-aslr')
    wf=d/'wide-aslr-base.exe';wf.write_bytes(wide_image)
    if not native:
        for base in (None,'preferred','alternate'):
            assert run(wf,base=base).returncode==42
    # Wide mixed named/ordinal metadata also shares DLL name storage.
    wide_ord=frame(app,wide_helper(6),ord_pid,strlen,ord_abs,process_imp,thread_imp,ord_data)
    oi=ok('cao-coff-build.exe',wide_ord);execheck(oi,42,'wide-ordinal')
    for index,ordinal in ((0,num_pid),(2,num_abs),(5,num_data)):
        assert u64(oi,0x200+0x120+16*index)==(0x8000000000000000|ordinal)
    # Full archive extraction of six named imports produces the same image
    # if archive order and resolved demand order agree on the final IAT.
    ka=archive(pid,strlen,process_imp,thread_imp)
    ma=archive(ab,datum)
    archive_image=ok('cao-coff-build.exe',frame(app,wide_helper(6),ka,ma))
    execheck(archive_image,42,'wide-archives')
    for malformed in (frame(app,wide_helper(6),*all_imports[:-1]),
                      frame(app,wide_helper(6),*all_imports,imp(b'unused',b'kernel32.dll')),
                      frame(app,wide_helper(6),*all_imports[:-1],all_imports[0])):
        for name in ('cao-coff-multi-link.exe','cao-coff-provider.exe','cao-coff-build.exe'):bad(name,malformed)
    # Invalid or oversized wide CWP metadata must never generate a PE.
    c=ok('cao-coff-multi-link.exe',wide_packet);rx=u32(c,8)
    for raw in (c[:-1],mut(c,20,112,'I'),mut(c,24+rx+32,ord('/'),'B')):
        bad('cao-coff-pe-link.exe',raw)
    oversized=bytearray(c)
    for i in range(6):
        at=24+rx+64*i
        oversized[at:at+32]=bytes([65+i])*31+b'\0'
    bad('cao-coff-pe-link.exe',oversized)
    # Use the normal public managed entry with archive-emitter inputs;
    # upgrading the selected provider retains the old locked application.
    registry=d/'wide-registry'
    rows=[pack('app','1.0.0',[('app',app)],stdlib,[('provider','^1.0.0')]),
          pack('provider','1.0.0',[('helper',wide_helper(6))],deps=[('imports','1.0.0')],emit=True),
          pack('imports','1.0.0',[('a-kernel',ka),('b-msvcrt',ma)],emit=True)]
    reg(rows)
    dep=d/'wide-dep';lk=d/'wide-lk';out=d/'wide-out.exe'
    cmd('--fresh-managed',registry,ws,aa,dep,lk,out);execheck(out.read_bytes(),42,'wide-managed')
    rows.append(pack('provider','1.1.0',[('helper',wide_helper(6,b'hello!\0'))],deps=[('imports','1.0.0')],emit=True));reg(rows)
    dep2=d/'wide-dep2';lk2=d/'wide-lk2';out2=d/'wide-out2.exe'
    cmd('--fresh-managed',registry,ws,aa,dep2,lk2,out2);execheck(out2.read_bytes(),43,'wide-managed-upgrade')
    old=d/'wide-old.exe';cmd('--replay',lk,old);assert old.read_bytes()==out.read_bytes()
    stale=d/'wide-stale.exe';cmd('--reviewed-managed',registry,ws,aa,dep,lk2,stale,want=1);assert not stale.exists();rejects+=1
    print(f'Wide import directory: 4/5/6 named imports, six mixed function/data + DIR64 at three Linux bases, source-archive managed 42->43 old42; {rejects-before} refusals.')

    # A live combined 16-entry graph: app + eleven wrappers + actual
    # library helper + three short-import records. Archive selection must
    # count the selected import records as well as physical COFF members.
    def wrap_chain(n):
        names=[b'helper_sum']+[f'widehop{i:02}'.encode() for i in range(1,n)]+[b'chain_last']
        return [obj([(b'.text',b'\xe9'+bytes(4),3,[(1,1,4)])],
                    [(names[i],0,1,0x20,2),(names[i+1],0,0,0x20,2)]) for i in range(n)]
    renamed=helper().replace(b'helper_sum\0',b'chain_last\0')
    assert renamed!=helper() and len(renamed)==len(helper())
    wrappers=wrap_chain(11)
    wide16=frame(app,*wrappers,renamed,pid,strlen,ab)
    wide16_archive=frame(app,archive(renamed,*reversed(wrappers)),archive(pid,strlen,ab))
    base16=ok('cao-coff-build.exe',wide16)
    assert ok('cao-coff-build.exe',wide16_archive)==base16
    execheck(base16,42,'combined-sixteen')
    increased=wrap_chain(12)
    oldrejects=rejects
    for pkt in (frame(app,*increased,renamed,pid,strlen,ab),
                frame(app,archive(renamed,*reversed(increased)),archive(pid,strlen,ab))):
        for name in ('cao-coff-multi-link.exe','cao-coff-provider.exe','cao-coff-build.exe'):bad(name,pkt)
    assert rejects-oldrejects==6
    print('16 live COFF/import entries: explicit and recursively selected archives, 42, 6 expanded-cohort overflow refusals',flush=True)
