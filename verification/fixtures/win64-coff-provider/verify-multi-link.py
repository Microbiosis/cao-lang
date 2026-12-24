# SPDX-License-Identifier: MIT
"""Native CMX1 linker: independently constructed COFF records and actual app execution."""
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
    data=[]; reloc=[]; headers=[]
    for name,raw,align,rels in sections:
        if name==b'.bss':
            assert isinstance(raw,int) and not rels
            size,rawptr=raw,0;raw=b''
        else:size,rawptr=len(raw),off
        flags={b'.text':0x60000020,b'.rdata':0x40000040,b'.data':0xc0000040,b'.bss':0xc0000080}[name]
        data.append(raw);headers.append([name,0,0,size,rawptr,0,0,len(rels),0,flags|(align<<20)])
        off+=len(raw);reloc.append(b''.join(struct.pack('<IIH',*r) for r in rels))
    for h,r in zip(headers,reloc):
        h[5]=off if r else 0;off+=len(r)
    table=bytearray(4);sym=[]
    for name,value,section,typ,cls in rows:
        if len(name)>8:
            field=struct.pack('<II',0,len(table));table+=name+b'\0'
        else:field=struct.pack('<8s',name)
        sym.append(field+struct.pack('<IhHBB',value,section,typ,cls,0))
    struct.pack_into('<I',table,0,len(table))
    return struct.pack('<HHIIIHH',0x8664,count,0,off,len(rows),0,0)+b''.join(struct.pack('<8sIIIIIIHHI',*h) for h in headers)+b''.join(data)+b''.join(reloc)+b''.join(sym)+table
def frame(*objects):
    return b'CMX1'+struct.pack('<I',len(objects))+b''.join(struct.pack('<I',len(x))+x for x in objects)
# incoming ecx,edx; provider calls helper with native shadow space then returns.
app=obj([(b'.text',bytes.fromhex('4883ec28e8000000004883c428c3'),5,[(5,1,4)])],[(b'cao_pfn',0,1,0x20,2),(b'combine_arguments',0,0,0x20,2)])
# Helper computes ecx+edx then adds data from unrelated third object.
helper=obj([(b'.text',bytes.fromhex('8d0411030500000000c3'),7,[(5,1,4)])],[(b'combine_arguments',0,1,0x20,2),(b'external_constant',0,0,0,2)])
constant=lambda x:obj([(b'.rdata',struct.pack('<I',x),7,[])],[(b'external_constant',0,1,0,2)])
# 4th object verifies count-independent arbitrary global graph.
wrapper=obj([(b'.text',bytes.fromhex('e900000000'),4,[(1,1,4)])],[(b'combine_arguments',0,1,0x20,2),(b'next_helper',0,0,0x20,2)])
nested=obj([(b'.text',bytes.fromhex('8d0411030500000000c3'),7,[(5,1,4)])],[(b'next_helper',0,1,0x20,2),(b'external_constant',0,0,0,2)])
# Cross-object mutable globals: provider calls helper, independently
# defined initialized and uninitialized external objects are read/written.
mutable_helper=obj([(b'.text',bytes.fromhex('8d0411ff0500000000ff0500000000030500000000030500000000c3'),7,[(5,1,4),(11,2,4),(17,1,4),(23,2,4)])],[(b'combine_arguments',0,1,0x20,2),(b'external_counter',0,0,0,2),(b'external_zero',0,0,0,2)])
counter=lambda x:obj([(b'.data',struct.pack('<I',x),7,[])],[(b'external_counter',0,1,0,2)])
bss=obj([(b'.bss',4097,7,[])],[(b'external_zero',0,1,0,2)])
# Fixed-base initialized data relocations. Local pointer cell, external
# function, cross-object data/BSS, RVA plus nonzero in-section addend.
indirect_app=obj([
    (b'.text',bytes.fromhex('4883ec28ff15000000004883c428c3'),5,[(6,1,4)]),
    (b'.rdata',bytes(8),4,[(0,2,1)])],
    [(b'cao_pfn',0,1,0x20,2),(b'local_pointer',0,2,0,3),
     (b'combine_arguments',0,0,0x20,2)])
def pointer_helper():
    code=bytearray.fromhex('8d0411');rels=[]
    def load(prefix,symbol):
        code.extend(bytes.fromhex(prefix));rels.append((len(code),symbol,4));code.extend(bytes(4))
    load('4c8b15',1) # mov r10,[rip+counter_ptr]
    code.extend(bytes.fromhex('41ff02410302')) # inc dword [r10]; add eax,[r10]
    load('448b15',2) # mov r10d,[rip+zero_ptr]
    code.extend(bytes.fromhex('41ff02410302'))
    load('448b15',3) # mov r10d,[rip+const_rva]
    code.extend(bytes.fromhex('4981c200004000410302c3')) # add r10,imagebase; add eax,[r10]; ret
    return obj([(b'.text',bytes(code),7,rels)],[(b'combine_arguments',0,1,0x20,2),
      (b'counter_ptr',0,0,0,2),(b'zero_ptr',0,0,0,2),(b'const_rva',0,0,0,2)])
ph=pointer_helper()
def pointers(*,rva_add=4, counter_add=0, zero_add=0, overlap=False, alignment=4):
    rel=[(0,3,1),(8,4,2)]
    if overlap:rel.insert(1,(4,4,2))
    return obj([(b'.rdata',struct.pack('<i',rva_add),3,[(0,5,3)]),
                (b'.data',struct.pack('<qi',counter_add,zero_add),alignment,rel)],
      [(b'const_rva',0,1,0,2),(b'counter_ptr',0,2,0,2),(b'zero_ptr',8,2,0,2),
       (b'external_counter',0,0,0,2),(b'external_zero',0,0,0,2),(b'external_constant',0,0,0,2)])
const_pair=obj([(b'.rdata',struct.pack('<II',99,13),4,[])],[(b'external_constant',0,1,0,2)])
def absolute_packet(v=7):
    return frame(indirect_app,ph,pointers(),const_pair,counter(v),bss)
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
stdlib=(here/'stdlib-small.cao').read_bytes()
sha=lambda b:hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory() as td:
    d=Path(td);runner=[]
    if not native:
        h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
    def run(exe,*args,data=b''):
        if native:
            with tempfile.TemporaryFile() as stream:
                stream.write(data);stream.seek(0);return sp.run([*runner,exe,*args],stdin=stream,env=env,capture_output=True,timeout=60)
        return sp.run([*runner,exe,*args],input=data,env=env,capture_output=True,timeout=60)
    link=dist/'cao-coff-multi-link.exe'
    peel=dist/'cao-coff-pe-link.exe'
    def check(objects,want,label):
        r=run(link,data=frame(*objects));assert r.returncode==0 and r.stdout[:4]==b'CWP1',(label,r.returncode)
        pe=run(peel,data=r.stdout);assert pe.returncode==0,(label,pe.returncode)
        p=d/(label+'.exe');p.write_bytes(pe.stdout)
        actual=run(p).returncode;assert actual==want,(label,actual,want)
        return r.stdout
    import itertools
    for i,permutation in enumerate(itertools.permutations((app,helper,constant(13)))):
        check(permutation,55,f'permutation-{i}')
    check((app,wrapper,nested,constant(13)),55,'four-object')
    check((app,helper,constant(21)),63,'replacement')
    pair_helper=obj([(b'.rdata',struct.pack('<I',13),7,[]),(b'.text',bytes.fromhex('8d0411030500000000c3'),7,[(5,1,4)])],[(b'combine_arguments',0,2,0x20,2),(b'local_constant',0,1,0,3)])
    check((app,pair_helper),55,'two-object-reversed-sections')
    padding=[obj([(b'.text',b'\xc3',1,[])],[(f'extra_{i}'.encode(),0,1,0x20,2)]) for i in range(5)]
    check((app,helper,constant(13),*padding),55,'eight-object')
    payload=frame(app,helper,constant(13))
    for n in range(len(payload)):
        r=run(link,data=payload[:n]);assert r.returncode==1 and not r.stdout,n
    cases=[frame(app,helper),frame(app,helper,constant(13),constant(14)),frame(app,app,helper,constant(13)),payload+b'X',frame(app),frame(*([app]*9))]
    # Undefined symbol incompatible with function reference; mutate relocation and flags.
    bad=bytearray(helper);struct.pack_into('<H',bad,60+len(bytes.fromhex('8d0411030500000000c3'))+8,10);cases.append(frame(app,bad,constant(13)))
    bad=bytearray(helper);struct.pack_into('<I',bad,56,0x60800020);cases.append(frame(app,bad,constant(13)))
    bad=bytearray(helper);struct.pack_into('<i',bad,65,4);cases.append(frame(app,bad,constant(13)))
    bad=bytearray(helper);struct.pack_into('<i',bad,65,-1);cases.append(frame(app,bad,constant(13)))
    for i,case in enumerate(cases):
        r=run(link,data=case);assert r.returncode==1 and not r.stdout,i
    print(f'10 actual linked app checks, 6 permutations, 2/3/4/8 objects, replacement 55->63; {len(payload)} truncations and {len(cases)} invalid cases rejected')
    # Mixed multi-object CWP2 output and the formal locked workspace path
    # use the exact same resolver; no external linker or subprocess.
    packet=frame(app,mutable_helper,counter(7),bss)
    carrier=run(link,data=packet);assert carrier.returncode==0 and carrier.stdout[:4]==b'CWP2'
    pe=run(peel,data=carrier.stdout);assert pe.returncode==0
    direct=run(dist/'cao-coff-build.exe',data=packet);assert direct.returncode==0 and direct.stdout==pe.stdout
    out=d/'mutable-direct.exe';out.write_bytes(pe.stdout)
    assert run(out).returncode==run(out).returncode==51
    assert struct.unpack_from('<H',pe.stdout,0x86)[0]==3
    assert struct.unpack_from('<I',pe.stdout,0x1d8+8)[0]>4096
    assert struct.unpack_from('<I',pe.stdout,0x1d8+36)[0]==0xc0000040
    # Native package resolver uses a CMX1 packet as the entire locked provider
    # artifact. Any constituent byte change invalidates the approved lock.
    reg=d/'registry';pkg=reg/'app';(pkg/'fragments').mkdir(parents=True)
    lic=(repo/'LICENSE').read_bytes();(pkg/'LICENSE').write_bytes(lic)
    (pkg/'fragments'/'main.cao').write_bytes(stdlib)
    (pkg/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\tapp\t1.0.0\nlicense\t{sha(lic)}\nfile\tfragment\tmain\t{sha(stdlib)}\n',encoding='utf-8',newline='\n')
    (reg/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\n',encoding='utf-8',newline='\n')
    ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',encoding='utf-8',newline='\n')
    aa=d/'abi';aa.write_bytes(abi);oo=d/'providers.cmx';oo.write_bytes(packet)
    tool=dist/'cao-workspace-build.exe';dep=d/'dep';lock=d/'lock';exe=d/'app.exe'
    def command(*args,want=0):
        r=run(tool,*args);assert r.returncode==want and not r.stdout,(args,r.returncode,r.stderr)
    command('--fresh',reg,ws,aa,oo,dep,lock,exe)
    assert run(exe).returncode==28
    review=d/'review.exe';command('--reviewed',reg,ws,aa,oo,dep,lock,review)
    assert review.read_bytes()==exe.read_bytes()
    replay=d/'replay.exe';command('--replay',lock,replay);assert replay.read_bytes()==exe.read_bytes() and run(replay).returncode==28
    oo.write_bytes(frame(app,mutable_helper,counter(8),bss))
    stale=d/'stale.exe';command('--reviewed',reg,ws,aa,oo,dep,lock,stale,want=1);assert not stale.exists()
    dep2=d/'dep2';lock2=d/'lock2';exe2=d/'app2.exe';command('--fresh',reg,ws,aa,oo,dep2,lock2,exe2)
    assert run(exe2).returncode==29 and lock2.read_bytes()!=lock.read_bytes()
    old=d/'old.exe';command('--replay',lock,old);assert old.read_bytes()==exe.read_bytes() and run(old).returncode==28
    oo.write_bytes(frame(app,mutable_helper,counter(7)))
    reject_paths=[d/'bdep',d/'block',d/'bexe'];command('--fresh',reg,ws,aa,oo,*reject_paths,want=1);assert not any(x.exists() for x in reject_paths)
    print('Mixed multi-object .data/.bss and code linked; native workspace fresh/reviewed/replay, 28->29 upgrade, stale/missing refusal, exact lock replay passed')
    # Independent manifest-declared objects discovered by the native manager.
    # The caller supplies no assembled CMX1; the approved dependency lock
    # pins all selected packages including the metadata-only transitive ones.
    mgr=d/'managed';mgr.mkdir()
    def package(name,version,objects=(),deps=(),source=None,effect=None,source_objects=(),source_effect=None):
        rel=f'{name}-{version}';pkg=mgr/rel
        pkg.mkdir(exist_ok=True);(pkg/'LICENSE').write_bytes(lic)
        lines=[f'CAO-PACKAGE\t1','package\t'+name+'\t'+version,'license\t'+sha(lic)]
        if source is not None:
            (pkg/'fragments').mkdir(exist_ok=True);(pkg/'fragments'/'main.cao').write_bytes(source)
            lines.append(f'file\tfragment\tmain\t{sha(source)}')
        if objects:
            (pkg/'objects').mkdir(exist_ok=True)
            for entry,raw in objects:
                (pkg/'objects'/(entry+'.obj')).write_bytes(raw)
                lines.append(f'file\tobject\t{entry}\t{sha(raw)}')
        if source_objects:
            (pkg/'objects').mkdir(exist_ok=True)
            for entry,raw in source_objects:
                (pkg/'objects'/(entry+'.cao')).write_bytes(raw)
                lines.append(f'file\tobject-source\t{entry}\t{sha(raw)}')
        (pkg/'cao.package').write_bytes(('\n'.join(lines)+'\n').encode())
        if deps or effect is not None:
            rows=['CAO-DEPS\t'+('2' if effect is not None else '1')]
            rows += [f'require\t{n}\t{v}' for n,v in deps]
            if effect is not None:
                if source is not None:rows.append('effect\tfragment\tmain\tpure')
                rows.extend(f'effect\tobject\t{n}\t{effect}' for n,_ in objects)
                if source_effect != 'missing':
                    rows.extend(f'effect\tobject-source\t{n}\t{source_effect or effect}' for n,_ in source_objects)
            (pkg/'cao.deps').write_bytes(('\n'.join(rows)+'\n').encode())
        return f'package\t{name}\t{version}\t{rel}'
    entries=[package('app','1.0.0',deps=[('native-provider','^1.0.0')],source=stdlib,effect='pure'),
             package('native-provider','1.0.0',[('start',app)],deps=[('helper','1.0.0')],effect='pure'),
             package('helper','1.0.0',[('work',mutable_helper)],deps=[('storage','^1.0.0')],effect='pure'),
             package('storage','1.0.0',[('z-zero',bss),('a-counter',counter(7))],effect='pure'),
             package('unused','1.0.0',[('duplicate',app)],effect='pure')]
    def registry(entries):
        (mgr/'cao.registry').write_bytes(('CAO-REGISTRY\t1\n'+'\n'.join(entries)+'\n').encode())
    registry(entries)
    spec=d/'managed-workspace'
    spec.write_bytes(b'CAO-WORKSPACE\t2\nallow\tpure\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n')
    mdep=d/'mdep';mlock=d/'mlock';mexe=d/'mexe.exe'
    command('--fresh-managed',mgr,spec,aa,mdep,mlock,mexe)
    assert run(mexe).returncode==28
    assert b'package\tunused\t' not in mdep.read_bytes()
    # CMX1 in the provider lock is sorted by package, then object name.
    assert mlock.read_bytes().endswith(frame(mutable_helper,app,counter(7),bss))
    registry(entries[::-1])
    reordered=d/'reordered.exe'
    command('--reviewed-managed',mgr,spec,aa,mdep,mlock,reordered)
    assert reordered.read_bytes()==mexe.read_bytes()
    upgraded=package('storage','1.1.0',[('a-counter',counter(8)),('z-zero',bss)],effect='pure')
    registry([*entries,upgraded])
    mdep2=d/'mdep2';mlock2=d/'mlock2';mexe2=d/'mexe2.exe'
    command('--fresh-managed',mgr,spec,aa,mdep2,mlock2,mexe2)
    assert run(mexe2).returncode==29
    assert b'package\tstorage\t1.1.0\t' in mdep2.read_bytes()
    pinned=d/'pinned.exe'
    command('--reviewed-managed',mgr,spec,aa,mdep,mlock,pinned)
    assert pinned.read_bytes()==mexe.read_bytes()
    frozen=d/'managed-frozen.exe'
    command('--replay',mlock,frozen);assert frozen.read_bytes()==mexe.read_bytes()
    def refuse_managed():
        paths=[d/'bad-mdep',d/'bad-mlock',d/'bad-mexe']
        command('--fresh-managed',mgr,spec,aa,*paths,want=1)
        assert not any(x.exists() for x in paths)
    # Changed bytes, missing object, wrong target, duplicate symbol,
    # count limit, and effect outside approved policy.
    rawpath=mgr/'storage-1.1.0'/'objects'/'a-counter.obj'
    registry([e for e in entries if not e.startswith('package\tstorage\t')]+[upgraded])
    rawpath.write_bytes(counter(9));refuse_managed()
    rawpath.unlink();refuse_managed()
    for objects,effect in [
        ([('a-counter',b'\x7fELF'+counter(8)[4:]),('z-zero',bss)],'pure'),
        ([('a-counter',counter(8)),('dup',counter(9)),('z-zero',bss)],'pure'),
        ([('a-counter',counter(8)),('z-zero',bss)]+[(f'extra-{i}',x) for i,x in enumerate(padding)],'pure'),
        ([('a-counter',counter(8)),('z-zero',bss)],'write'),
    ]:
        package('storage','1.1.0',objects,effect=effect)
        # Remove the old candidate so solver cannot legitimately backtrack.
        registry([e for e in entries if not e.startswith('package\tstorage\t')]+[upgraded])
        refuse_managed()
    # Reach the eight-member native limit through separate manifest entries.
    package('storage','1.1.0',[('z-zero',bss),('a-counter',counter(8))]+[(f'extra-{i}',x) for i,x in enumerate(padding[:4])],effect='pure')
    manydep=d/'manydep';manylock=d/'manylock';manyexe=d/'many.exe'
    command('--fresh-managed',mgr,spec,aa,manydep,manylock,manyexe)
    assert run(manyexe).returncode==29
    assert manylock.read_bytes().endswith(frame(mutable_helper,app,counter(8),*padding[:4],bss))
    # An approved object lock cannot be silently replaced by a new manifest.
    package('storage','1.1.0',[('a-counter',counter(9)),('z-zero',bss)],effect='pure')
    bad_review=d/'managed-bad-review'
    command('--reviewed-managed',mgr,spec,aa,mdep2,mlock2,bad_review,want=1)
    assert not bad_review.exists()
    print('Managed independent COFF objects: four/eight objects, transitive pins, deterministic order, 28->29, old approved lock and frozen replay; seven negative cases',flush=True)
    # Source-only COFF packages: a bounded Cao byte-emitter grammar, not
    # arbitrary high-level COFF compilation, and no external process.
    def emitter(raw):
        current=0;lines=[]
        for byte in raw:
            delta=(byte-current+128)%256-128
            q,r=divmod(abs(delta),16);t,u=divmod(r,10)
            ops=('曹草','曹·','草·') if delta>=0 else ('操草','操·','草艹')
            lines.append(ops[0]*q+ops[1]*t+ops[2]*u+'·艹');current=byte
        return ('\n'.join(lines)+'\n').encode()
    entries_source=[entries[0],
        package('native-provider','1.0.0',deps=[('helper','1.0.0')],effect='pure',source_objects=[('start',emitter(app))]),
        package('helper','1.0.0',deps=[('storage','^1.0.0')],effect='pure',source_objects=[('work',emitter(mutable_helper))]),
        package('storage','1.0.0',effect='pure',source_objects=[('z-zero',emitter(bss)),('a-counter',emitter(counter(7)))]),
        entries[-1]]
    registry(entries_source)
    sdep=d/'sdep';slock=d/'slock';sexe=d/'sexe.exe'
    command('--fresh-managed',mgr,spec,aa,sdep,slock,sexe)
    assert run(sexe).returncode==28
    assert slock.read_bytes()==mlock.read_bytes()
    assert sexe.read_bytes()==mexe.read_bytes()
    assert sdep.read_bytes()!=mdep.read_bytes()
    sreview=d/'sreview.exe'
    registry(entries_source[::-1])
    command('--reviewed-managed',mgr,spec,aa,sdep,slock,sreview)
    assert sreview.read_bytes()==sexe.read_bytes()
    # Mixed source and prebuilt, 8 objects, independent source-only upgrade.
    mixed=package('storage','1.1.0',[('z-zero',bss),('extra-3',padding[3])],effect='pure',
        source_objects=[('a-counter',emitter(counter(8))),*((f'extra-{i}',emitter(x)) for i,x in enumerate(padding[:3]))])
    registry([*entries_source,mixed])
    smdep=d/'smdep';smlock=d/'smlock';smexe=d/'smexe.exe'
    command('--fresh-managed',mgr,spec,aa,smdep,smlock,smexe)
    assert run(smexe).returncode==29 and smlock.read_bytes()==manylock.read_bytes()
    assert smexe.read_bytes()==manyexe.read_bytes()
    oldsrc=d/'oldsrc.exe';command('--reviewed-managed',mgr,spec,aa,sdep,slock,oldsrc)
    assert oldsrc.read_bytes()==sexe.read_bytes()
    frozensrc=d/'frozensrc.exe';command('--replay',slock,frozensrc)
    assert frozensrc.read_bytes()==sexe.read_bytes()
    # Refusals: hash mismatch, missing input, invalid canonical grammar,
    # dangling addition, wrong object, policy, duplicate source/raw labels.
    registry([e for e in entries_source if not e.startswith('package\tstorage\t')]+[mixed])
    srcpath=mgr/'storage-1.1.0'/'objects'/'a-counter.cao'
    srcpath.write_bytes(emitter(counter(9)));refuse_managed()
    srcpath.unlink();refuse_managed()
    for raw,effect,extra in [
        (emitter(counter(8))+b'X','pure',()),
        (emitter(counter(8))+'草·'.encode(),'pure',()),
        (emitter(b'\x7fELF'+counter(8)[4:]),'pure',()),
        (emitter(counter(8)),'write',()),
        (emitter(counter(8)),'missing',()),
        (emitter(counter(8)),'pure',[('a-counter',counter(8))]),
    ]:
        package('storage','1.1.0',[('z-zero',bss),*extra],effect='pure',
                source_objects=[('a-counter',raw)],source_effect=effect)
        refuse_managed()
    print('Managed Cao COFF emitters: source-only four objects, mixed eight, exact prebuilt parity, 28->29, old lock, eight refusals',flush=True)
    # Direct, split-stage and native locked one-command entries share the
    # same CMX1 resolver; actual provider reads all three relocation kinds.
    absolute=absolute_packet()
    stage=run(link,data=absolute);assert stage.returncode==0 and stage.stdout[:4]==b'CWP2'
    provider_stage=run(dist/'cao-coff-provider.exe',data=absolute)
    assert provider_stage.returncode==0 and provider_stage.stdout==stage.stdout
    peabs=run(peel,data=stage.stdout);assert peabs.returncode==0
    directabs=run(dist/'cao-coff-build.exe',data=absolute)
    assert directabs.returncode==0 and directabs.stdout==peabs.stdout
    absexe=d/'absolute.exe';absexe.write_bytes(peabs.stdout)
    assert run(absexe).returncode==run(absexe).returncode==64
    # Fixed PE header has no ASLR/base relocations; inspect encoded absolute
    # pointer to text and data pointer slots by known COFF input layout.
    image=peabs.stdout
    assert struct.unpack_from('<Q',image,0xb0)[0]==0x400000
    assert not struct.unpack_from('<H',image,0xde)[0]&0x40
    rx=struct.unpack_from('<I',stage.stdout,8)[0]
    dat=stage.stdout[24+rx:]
    assert struct.unpack_from('<Q',dat,0)[0]>=0x403000
    assert struct.unpack_from('<I',dat,8)[0]>=0x403000
    assert struct.unpack_from('<Q',dat,0)[0]!=struct.unpack_from('<I',dat,8)[0]
    # Read-only absolute function pointer without RW data also links as CWP1.
    simple_helper=obj([(b'.text',bytes.fromhex('8d0411c3'),5,[])],[(b'combine_arguments',0,1,0x20,2)])
    check((indirect_app,simple_helper),42,'readonly-absolute')
    local_text=bytes.fromhex('4883ec28ff15000000004883c428c3')
    local_indirect=obj([(b'.text',local_text+bytes.fromhex('8d0411c3'),5,[(6,1,4)]),
                        (b'.rdata',bytes(8),4,[(0,2,1)])],
                       [(b'cao_pfn',0,1,0x20,2),(b'local_pointer',0,2,0,3),
                        (b'local_function',len(local_text),1,0x20,3)])
    check((local_indirect,const_pair),42,'local-absolute-function')
    # Positive and negative in-section addends are actual addresses, not
    # truncated low words or relocations silently ignored by the writer.
    for j,(symoff,add,words) in enumerate(((0,4,(99,7)),(4,-4,(7,99)))):
        ar_counter=obj([(b'.data',struct.pack('<II',*words),7,[])],
                       [(b'external_counter',symoff,1,0,2)])
        packet_add=frame(indirect_app,ph,pointers(counter_add=add,zero_add=4),const_pair,ar_counter,bss)
        result=run(dist/'cao-coff-build.exe',data=packet_add)
        assert result.returncode==0
        add_exe=d/f'absolute-add-{j}.exe';add_exe.write_bytes(result.stdout)
        assert run(add_exe).returncode==64
    # Native manager generates the same objects from separate Cao source packages.
    ab_entries=[
       package('app','1.0.0',deps=[('native-provider','1.0.0')],source=stdlib,effect='pure'),
       package('native-provider','1.0.0',deps=[('helper','1.0.0')],effect='pure',source_objects=[('start',emitter(indirect_app))]),
       package('helper','1.0.0',deps=[('storage','^2.0.0'),('pointers','1.0.0')],effect='pure',source_objects=[('work',emitter(ph))]),
       package('pointers','1.0.0',effect='pure',source_objects=[('table',emitter(pointers()))]),
       package('storage','2.0.0',effect='pure',source_objects=[('a-constant',emitter(const_pair)),('b-counter',emitter(counter(7))),('z-zero',emitter(bss))])]
    registry(ab_entries)
    ad,al,ae=d/'abs-dep',d/'abs-lock',d/'abs-app.exe'
    command('--fresh-managed',mgr,spec,aa,ad,al,ae)
    assert run(ae).returncode==41
    ab_order=frame(ph,indirect_app,pointers(),const_pair,counter(7),bss)
    assert al.read_bytes().endswith(ab_order)
    # Compare direct bare packet, locked native workspace and source packages.
    oo.write_bytes(ab_order)
    ad0,al0,ae0=d/'abs-raw-dep',d/'abs-raw-lock',d/'abs-raw.exe'
    # Earlier independent app registry uses the identical Cao application.
    command('--fresh',reg,ws,aa,oo,ad0,al0,ae0)
    assert al0.read_bytes()==al.read_bytes() and ae0.read_bytes()==ae.read_bytes()
    registry(ab_entries[::-1])
    ar=d/'abs-review.exe';command('--reviewed-managed',mgr,spec,aa,ad,al,ar)
    assert ar.read_bytes()==ae.read_bytes()
    ab_upgrade=package('storage','2.1.0',[('a-constant',const_pair),('z-zero',bss)],effect='pure',
                         source_objects=[('b-counter',emitter(counter(8)))])
    registry([*ab_entries,ab_upgrade])
    ad2,al2,ae2=d/'abs-dep2',d/'abs-lock2',d/'abs-app2.exe'
    command('--fresh-managed',mgr,spec,aa,ad2,al2,ae2)
    assert run(ae2).returncode==42
    aold=d/'abs-old.exe';command('--reviewed-managed',mgr,spec,aa,ad,al,aold)
    assert aold.read_bytes()==ae.read_bytes() and run(aold).returncode==41
    afr=d/'abs-frozen.exe';command('--replay',al,afr)
    assert afr.read_bytes()==ae.read_bytes()
    # Invalid addends/slot alignment/overlap/typed function target; no partial image.
    badfn=bytearray(indirect_app)
    # Section raw data is after both 40-byte headers and the text.
    struct.pack_into('<Q',badfn,100+15,4)
    # Text bytes 15; length and pointer origin deliberately malformed.
    mistyped=bytearray(ph)
    symoff=struct.unpack_from('<I',mistyped,8)[0]
    struct.pack_into('<H',mistyped,symoff+14,0)
    badcases=[frame(indirect_app,mistyped,pointers(),const_pair,counter(7),bss),
       frame(indirect_app,ph,pointers(rva_add=8),const_pair,counter(7),bss),
       frame(indirect_app,ph,pointers(counter_add=4),const_pair,counter(7),bss),
       frame(indirect_app,ph,pointers(counter_add=-(1<<63)),const_pair,counter(7),bss),
       frame(indirect_app,ph,pointers(zero_add=4097),const_pair,counter(7),bss),
       frame(indirect_app,ph,pointers(overlap=True),const_pair,counter(7),bss),
       frame(indirect_app,ph,pointers(alignment=3),const_pair,counter(7),bss),
       frame(bytes(badfn),ph,pointers(),const_pair,counter(7),bss),
       frame(indirect_app,ph,pointers(),const_pair,counter(7)),
       frame(indirect_app,ph,pointers(),const_pair,counter(7),bss,counter(8))]
    for j,packet_abs in enumerate(badcases):
        for exe_abs in (link,dist/'cao-coff-provider.exe',dist/'cao-coff-build.exe'):
            result=run(exe_abs,data=packet_abs);assert result.returncode==1 and not result.stdout,(j,exe_abs,result.returncode)
    # Tamper exact reviewed object packet while leaving the lock unchanged.
    broken=bytearray(al.read_bytes());broken[-1]^=1
    badlock=d/'abs-bad-lock';badlock.write_bytes(broken)
    noexe=d/'abs-bad.exe';command('--replay',badlock,noexe,want=1);assert not noexe.exists()
    print('Fixed-base COFF ADDR64/ADDR32/ADDR32NB, six objects, split/direct exact, managed source 41->42 old41, 10 invalid packets in 3 entries and stale-lock refusal',flush=True)
    # COFF weak external SEARCH_ALIAS (3): local defined fallback,
    # strong definition in another object wins regardless of order.
    def weak_obj(sections,rows,aliases):
        raw=bytearray(obj(sections,rows));so=struct.unpack_from('<I',raw,8)[0]
        for weak,tag,search in aliases:
            raw[so+18*weak+17]=1
            raw[so+18*(weak+1):so+18*(weak+2)]=struct.pack('<II10x',tag,search)
        return bytes(raw)
    def weak_call(tag=3,search=3,fallback_type=0x20):
        return weak_obj([(b'.text',bytes.fromhex('e9000000008d441107c3'),5,[(1,1,4)])],
            [(b'cao_pfn',0,1,0x20,2),(b'optional_func',0,0,0x20,105),
             (b'aux',0,0,0,3),(b'fallback_func',5,1,fallback_type,3)],[(1,tag,search)])
    override=obj([(b'.text',bytes.fromhex('8d44110dc3'),5,[])],[(b'optional_func',0,1,0x20,2)])
    check((weak_call(),const_pair),49,'weak-fallback')
    for n,pair in enumerate(((weak_call(),override),(override,weak_call()))):
        check(pair,55,f'weak-strong-{n}')
    # Address relocation of an optional data symbol: read through a
    # fixed-base pointer in read-only storage, including strong override.
    weak_data=weak_obj([(b'.text',bytes.fromhex('8d04114c8b1500000000410302c3'),5,[(6,1,4)]),
                       (b'.rdata',bytes(8)+struct.pack('<I',5),4,[(0,2,1)])],
        [(b'cao_pfn',0,1,0x20,2),(b'local_ptr',0,2,0,3),
         (b'optional_data',0,0,0,105),(b'aux',0,0,0,3),(b'local_value',8,2,0,3)],[(2,4,3)])
    data_override=obj([(b'.data',struct.pack('<I',11),3,[])],[(b'optional_data',0,1,0,2)])
    check((weak_data,const_pair),47,'weak-data-fallback')
    data_packet=frame(weak_data,data_override)
    dr=run(dist/'cao-coff-build.exe',data=data_packet);assert dr.returncode==0
    dp=d/'weak-data-override.exe';dp.write_bytes(dr.stdout);assert run(dp).returncode==53
    # A defined strong row of incompatible type is not a missing row.
    wrong_type=obj([(b'.rdata',bytes(8),4,[])],[(b'optional_func',0,1,0,2)])
    reserved=bytearray(weak_call());so=struct.unpack_from('<I',reserved,8)[0];reserved[so+18*2+8]=1
    alias_other=weak_obj([(b'.text',bytes.fromhex('8d441103c3'),5,[])],
        [(b'optional_func',0,0,0x20,105),(b'aux',0,0,0,3),(b'other_fallback',0,1,0x20,3)],[(0,2,3)])
    badweak=[frame(weak_call(),alias_other),frame(weak_call(tag=99),const_pair),frame(weak_call(tag=1),const_pair),
             frame(weak_call(tag=2),const_pair),frame(weak_call(search=1),const_pair),
             frame(weak_call(search=2),const_pair),frame(weak_call(search=4),const_pair),
             frame(weak_call(fallback_type=0),const_pair),frame(bytes(reserved),const_pair),
             frame(weak_call(),wrong_type),frame(weak_call(),override,override)]
    for j,packet_weak in enumerate(badweak):
        for tool_weak in (link,dist/'cao-coff-provider.exe',dist/'cao-coff-build.exe'):
            result=run(tool_weak,data=packet_weak)
            assert result.returncode==1 and not result.stdout,(j,tool_weak,result.returncode)
    # Automatic discovery from locked independent source-object packages.
    # Version 1 contains only a benign auxiliary object; version 2
    # provides the strong definition, without changing the caller.
    weak_entries=[package('app','1.0.0',deps=[('native-provider','1.0.0')],source=stdlib,effect='pure'),
        package('native-provider','1.0.0',deps=[('optional','^1.0.0')],effect='pure',
                source_objects=[('start',emitter(weak_call()))]),
        package('optional','1.0.0',effect='pure',source_objects=[('entry',emitter(const_pair))])]
    registry(weak_entries)
    wd,wl,we=d/'weak-dep',d/'weak-lock',d/'weak-app.exe'
    command('--fresh-managed',mgr,spec,aa,wd,wl,we)
    assert run(we).returncode==26
    assert wl.read_bytes().endswith(frame(weak_call(),const_pair))
    strong_entry=package('optional','1.1.0',effect='pure',source_objects=[('entry',emitter(override))])
    registry([*weak_entries,strong_entry])
    wd2,wl2,we2=d/'weak-dep2',d/'weak-lock2',d/'weak-app2.exe'
    command('--fresh-managed',mgr,spec,aa,wd2,wl2,we2)
    assert run(we2).returncode==32
    assert wl2.read_bytes().endswith(frame(weak_call(),override))
    wo=d/'weak-old.exe';command('--reviewed-managed',mgr,spec,aa,wd,wl,wo)
    assert wo.read_bytes()==we.read_bytes() and run(wo).returncode==26
    wf=d/'weak-frozen.exe';command('--replay',wl,wf);assert wf.read_bytes()==we.read_bytes()
    damaged=bytearray(wl2.read_bytes());damaged[-1]^=1
    wbad=d/'weak-bad-lock';wbad.write_bytes(damaged)
    wbadexe=d/'weak-bad.exe';command('--replay',wbad,wbadexe,want=1);assert not wbadexe.exists()
    print('COFF SEARCH_ALIAS weak function/data, strong override, source packages 26->32 old26, 11 invalid packets in 3 entries, stale lock refused',flush=True)
    # Two native generations reconstruct the executable from Cao source, with empty PATH.
    old=dist/'cao-sdk-rebuild.exe';source=repo/'source/runtime/win64-coff-multi-link.cao'
    seedsource=repo/'source/runtime/win64-sdk-rebuild.cao'
    for g in ('g1','g2'):
        rebuild=d/(g+'-rebuild.exe')
        rr=sp.run([*runner,old,'--emit-native',seedsource,rebuild],env=env,capture_output=True,timeout=120)
        assert rr.returncode==0 and rebuild.read_bytes()==(dist/'cao-sdk-rebuild.exe').read_bytes(),(g,rr.returncode)
        b=d/(g+'.exe')
        r=sp.run([*runner,rebuild,'--emit-native',source,b],env=env,capture_output=True,timeout=120)
        assert r.returncode==0 and b.read_bytes()==link.read_bytes(),(g,r.returncode,r.stderr)
        old=rebuild
        rr=run(b,data=frame(app,helper,constant(13)));assert rr.returncode==0 and rr.stdout==run(link,data=frame(app,helper,constant(13))).stdout
    print('G1/G2 native rebuilder and linker outputs match distribution; each generation links the same image in empty PATH')
    print('Windows OS' if native else 'Linux Win64 ABI harness, not Windows OS')
