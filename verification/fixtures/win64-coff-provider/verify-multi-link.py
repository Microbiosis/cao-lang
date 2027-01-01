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
    def run(exe,*args,data=b'',extra=None):
        child_env={**env,**(extra or {})}
        if native:
            with tempfile.TemporaryFile() as stream:
                stream.write(data);stream.seek(0);return sp.run([*runner,exe,*args],stdin=stream,env=child_env,capture_output=True,timeout=60)
        return sp.run([*runner,exe,*args],input=data,env=child_env,capture_output=True,timeout=60)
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
    cases=[frame(app,helper),frame(app,helper,constant(13),constant(14)),frame(app,app,helper,constant(13)),payload+b'X',frame(app),frame(*([app]*17))]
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
    # effect outside approved policy.
    rawpath=mgr/'storage-1.1.0'/'objects'/'a-counter.obj'
    registry([e for e in entries if not e.startswith('package\tstorage\t')]+[upgraded])
    rawpath.write_bytes(counter(9));refuse_managed()
    rawpath.unlink();refuse_managed()
    for objects,effect in [
        ([('a-counter',b'\x7fELF'+counter(8)[4:]),('z-zero',bss)],'pure'),
        ([('a-counter',counter(8)),('dup',counter(9)),('z-zero',bss)],'pure'),
        ([('a-counter',counter(8)),('z-zero',bss)],'write'),
    ]:
        package('storage','1.1.0',objects,effect=effect)
        # Remove the old candidate so solver cannot legitimately backtrack.
        registry([e for e in entries if not e.startswith('package\tstorage\t')]+[upgraded])
        refuse_managed()
    # Reach eight members through separate manifest entries.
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
    print('Managed independent COFF objects: four/eight objects, transitive pins, deterministic order, 28->29, old approved lock and frozen replay; six negative cases',flush=True)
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
    # COFF section suffix contributions: lexical order across objects,
    # stable equal-name ordering, long name string-table offsets and
    # section auxiliary metadata for an actual named contribution.
    def groups(v=7):
        code=bytes.fromhex('8d0411030500000000030500000000ff0500000000030500000000c3')
        secs=[(b'.rdata$Z_long',struct.pack('<I',13)+b'RO-ZEND!',4,[]),
              (b'.text$Z_long',code,4,[(5,2,4),(11,3,4),(17,4,4),(23,4,4)]),
              (b'.data$Q',struct.pack('<I',v)+b'RW-QEND!',4,[]),
              (b'.text$A',bytes.fromhex('e900000000'),4,[(1,1,4)]),
              (b'.data$A',b'RW-AHEAD',4,[]),
              (b'.bss$Z',16,4,[]),(b'.rdata$A',b'RO-AHEAD',4,[]),
              (b'.bss$A',4,3,[]),(b'.text$middle',b'\xc3',1,[])]
        rows=[(b'cao_pfn',0,4,0x20,2),(b'local_helper',0,2,0x20,3),
              (b'local_value',0,1,0,3),(b'local_counter',0,3,0,3),
              (b'external_zero',0,0,0,2),(b'.text$Z_long',0,2,0,3),(b'aux',0,0,0,3)]
        raw=bytearray(obj(secs,rows));so=struct.unpack_from('<I',raw,8)[0]
        raw[so+5*18+17]=1
        raw[so+6*18:so+7*18]=struct.pack('<IHHIHBBH',len(code),4,0,0,2,0,0,0)
        return bytes(raw)
    tail=obj([(b'.rdata$M',b'RO-MID!!',3,[]),
              (b'.bss$B',8,4,[]),(b'.data$A',b'RW-AOTHER',4,[])],
             [(b'external_zero',0,2,0,2)])
    for n,ordered in enumerate(((groups(),tail),(tail,groups()))):
        packet_group=frame(*ordered);car=run(link,data=packet_group)
        assert car.returncode==0 and car.stdout[:4]==b'CWP2'
        rx=struct.unpack_from('<I',car.stdout,8)[0]
        assert car.stdout.index(b'RO-AHEAD')<car.stdout.index(b'RO-MID!!')<car.stdout.index(b'RO-ZEND!')<24+rx
        if n==0:
            assert car.stdout.index(b'RW-AHEAD')<car.stdout.index(b'RW-AOTHER')<car.stdout.index(b'RW-QEND!')
        else:
            assert car.stdout.index(b'RW-AOTHER')<car.stdout.index(b'RW-AHEAD')<car.stdout.index(b'RW-QEND!')
        pp=run(peel,data=car.stdout);dr=run(dist/'cao-coff-build.exe',data=packet_group)
        assert pp.returncode==dr.returncode==0 and pp.stdout==dr.stdout
        ex=d/f'grouped-{n}.exe';ex.write_bytes(dr.stdout);assert run(ex).returncode==63
    # Both sides of the former 16-section limit must execute.
    def limit_group(count):
        return obj([(('.rdata$%02d'%i).encode(),bytes([i]),1,[]) for i in range(count)],
                   [(b'extra_value',0,1,0,2)])
    check((weak_call(),limit_group(16)),49,'16-sections')
    check((weak_call(),limit_group(17)),49,'17-sections')
    # Source-backed grouped objects through the actual native workspace.
    group_entries=[package('app','1.0.0',deps=[('native-provider','^1.0.0')],source=stdlib,effect='pure'),
        package('native-provider','1.0.0',deps=[('group-data','1.0.0')],effect='pure',source_objects=[('start',emitter(groups()))]),
        package('group-data','1.0.0',effect='pure',source_objects=[('tail',emitter(tail))])]
    registry(group_entries)
    gd,gl,ge=d/'group-dep',d/'group-lock',d/'group-app.exe'
    command('--fresh-managed',mgr,spec,aa,gd,gl,ge);assert run(ge).returncode==40
    assert gl.read_bytes().endswith(frame(tail,groups()))
    gu=package('native-provider','1.1.0',deps=[('group-data','1.0.0')],effect='pure',source_objects=[('start',emitter(groups(8)))])
    registry([*group_entries,gu])
    gd2,gl2,ge2=d/'group-dep2',d/'group-lock2',d/'group-app2.exe'
    command('--fresh-managed',mgr,spec,aa,gd2,gl2,ge2);assert run(ge2).returncode==41
    go=d/'group-old.exe';command('--reviewed-managed',mgr,spec,aa,gd,gl,go)
    assert go.read_bytes()==ge.read_bytes() and run(go).returncode==40
    gf=d/'group-frozen.exe';command('--replay',gl,gf);assert gf.read_bytes()==ge.read_bytes()
    def malformed_group(offset,field):
        b=bytearray(groups());b[offset:offset+len(field)]=field;return bytes(b)
    gs=struct.unpack_from('<I',groups(),8)[0]
    badgroups=[frame(malformed_group(20,b'/9999999'),tail),
       frame(malformed_group(20,b'/04\0\0\0\0\0'),tail),
       frame(malformed_group(20,b'/5\0\0\0\0\0\0'),tail),
       frame(malformed_group(20,b'.rdata$\0'),tail),
       frame(malformed_group(20,b'.data$A\0'),tail), # flag mismatch
       frame(malformed_group(gs+5*18+12,struct.pack('<H',1)),tail),
       frame(malformed_group(gs+6*18+4,struct.pack('<H',3)),tail),
       frame(malformed_group(gs+6*18+14,b'\x02'),tail)] # COMDAT selection
    for j,packet_group in enumerate(badgroups):
        for tool_group in (link,dist/'cao-coff-provider.exe',dist/'cao-coff-build.exe'):
            result=run(tool_group,data=packet_group)
            assert result.returncode==1 and not result.stdout,(j,tool_group,result.returncode)
    print('COFF grouped sections: 16 and 17 per object, long names and aux, lexical layout, source packages 40->41 old40; 8 invalid packets in 3 entries',flush=True)
    # Non-associative COMDAT selection, including a reference from a
    # retained section of the same object as a discarded definition.
    def comdat(name,raw,selection=2,kind=b'.text$C',wrap=False,relocs=(),keyoff=0,align=4,local=False):
        typ=0x20 if kind.startswith(b'.text') else 0
        secs=[(kind,raw,align,relocs)]
        rows=[(name,keyoff,1,typ,2),(kind,0,1,0,3),(b'aux',0,0,0,3)]
        if wrap:
            secs.append((b'.text$W',bytes.fromhex('e900000000'),4,[(1,4 if local else 0,4)]))
            rows.append((b'combine_arguments',0,2,0x20,2))
            if local:rows.append((b'local_discarded',0,1,0x20,3))
        b=bytearray(obj(secs,rows));so=struct.unpack_from('<I',b,8)[0]
        flags=struct.unpack_from('<I',b,56)[0];struct.pack_into('<I',b,56,flags|0x1000)
        b[so+18+17]=1
        b[so+36:so+54]=struct.pack('<IHHIHBBH',len(raw),len(relocs),0,0,1,selection,0,0)
        return bytes(b)
    def fn(value,selection=2,**kw):
        return comdat(b'combine_arguments',bytes((0x8d,0x44,0x11,value,0xc3)),selection,**kw)
    a,b=fn(7),fn(13)
    for j,(copies,want) in enumerate((((a,b),49),((b,a),55))):
        carrier=check((app,*copies),want,f'comdat-any-{j}')
        assert bytes.fromhex('8d441107c3' if j==0 else '8d44110dc3') in carrier
        assert bytes.fromhex('8d44110dc3' if j==0 else '8d441107c3') not in carrier
    check((app,fn(7,1)),49,'comdat-nodup-one')
    check((app,fn(7,3),fn(13,3)),49,'comdat-same-size')
    check((app,fn(7,4),fn(7,4)),49,'comdat-exact')
    check((app,comdat(b'next_helper',bytes.fromhex('8d441107c3')),
               comdat(b'next_helper',bytes.fromhex('8d44110dc3'),wrap=True)),49,'comdat-remap')
    # Data COMDAT reference through existing independently compiled helper.
    cdata=lambda v:comdat(b'external_constant',struct.pack('<I',v),kind=b'.rdata$C')
    check((app,helper,cdata(13),cdata(21)),55,'comdat-data-first')
    check((app,helper,cdata(21),cdata(13)),63,'comdat-data-other')
    # A valid kept COMDAT itself can contain a relocation to its own key
    # (data pointer). Relocation-free restriction applies to exact-match only.
    ptrcomdat=comdat(b'optional_data',bytes(8),kind=b'.rdata$C',relocs=[(0,0,1)])
    # Unused but selected ABS64 slot must encode its own fixed image address.
    pair=frame(weak_call(),ptrcomdat,ptrcomdat)
    rs=run(link,data=pair);assert rs.returncode==0 and rs.stdout[:4]==b'CWP1'
    assert struct.unpack_from('<Q',rs.stdout,len(rs.stdout)-8)[0]>=0x402080
    # Independent source packages, canonical order decides ANY selection.
    cd_entries=[package('app','1.0.0',deps=[('native-provider','1.0.0')],source=stdlib,effect='pure'),
      package('native-provider','1.0.0',deps=[('choice-a','^1.0.0'),('choice-b','1.0.0')],effect='pure',source_objects=[('start',emitter(app))]),
      package('choice-a','1.0.0',effect='pure',source_objects=[('choice',emitter(a))]),
      package('choice-b','1.0.0',effect='pure',source_objects=[('choice',emitter(b))])]
    registry(cd_entries)
    cd,cl,ce=d/'cd-dep',d/'cd-lock',d/'cd-app.exe'
    command('--fresh-managed',mgr,spec,aa,cd,cl,ce);assert run(ce).returncode==26
    assert cl.read_bytes().endswith(frame(a,b,app))
    cu=package('choice-a','1.1.0',effect='pure',source_objects=[('choice',emitter(fn(8)))])
    registry([*cd_entries,cu])
    cd2,cl2,ce2=d/'cd-dep2',d/'cd-lock2',d/'cd-app2.exe'
    command('--fresh-managed',mgr,spec,aa,cd2,cl2,ce2);assert run(ce2).returncode==27
    co=d/'cd-old.exe';command('--reviewed-managed',mgr,spec,aa,cd,cl,co)
    assert co.read_bytes()==ce.read_bytes() and run(co).returncode==26
    cf=d/'cd-frozen.exe';command('--replay',cl,cf);assert cf.read_bytes()==ce.read_bytes()
    def mangled_comdat(off,value):
        objcopy=bytearray(a);objcopy[off:off+len(value)]=value;return bytes(objcopy)
    cs=struct.unpack_from('<I',a,8)[0]
    # Ordinary non-COMDAT definition with the same external key is a conflict.
    strong_fn=obj([(b'.text',bytes.fromhex('8d441115c3'),4,[])],[(b'combine_arguments',0,1,0x20,2)])
    badcd=[frame(app,fn(7,1),fn(7,1)),frame(app,fn(7,2),fn(7,3)),
           frame(app,fn(7,3),comdat(b'combine_arguments',bytes.fromhex('8d44110790c3'),3)),
           frame(app,fn(7,4),fn(8,4)),frame(app,fn(7,5)),
           frame(app,fn(7,0)),frame(app,fn(7,2,keyoff=1)),frame(app,a,strong_fn),
           frame(app,a,fn(7,2,align=3)),
           frame(app,mangled_comdat(cs+18+17,b'\0')),
           frame(app,mangled_comdat(cs+36+15,b'\1')),
           frame(app,comdat(b'combine_arguments',bytes.fromhex('e900000000'),4,relocs=[(1,99,4)])),
           frame(app,comdat(b'next_helper',bytes.fromhex('8d441107c3')),
                 comdat(b'next_helper',bytes.fromhex('8d44110dc3'),wrap=True,local=True)),
           frame(app,a,comdat(b'combine_arguments',bytes.fromhex('e9ffffff7f'),relocs=[(1,0,4)]))]
    for j,packet_cd in enumerate(badcd):
        for tool_cd in (link,dist/'cao-coff-provider.exe',dist/'cao-coff-build.exe'):
            result=run(tool_cd,data=packet_cd)
            assert result.returncode==1 and not result.stdout,(j,tool_cd,result.returncode)
    broken_cd=bytearray(cl2.read_bytes());broken_cd[-1]^=1
    cbad=d/'cd-bad-lock';cbad.write_bytes(broken_cd)
    cbadexe=d/'cd-bad.exe';command('--replay',cbad,cbadexe,want=1);assert not cbadexe.exists()
    print('COFF COMDAT non-associative selection 1/2/3/4 (raw exact), retained reference remap, data selection, source packages 26->27 old26, 14 invalid packets in 3 entries',flush=True)
    # Associative COMDAT contributions can precede the root and
    # associate transitively. The root picks a matching data/pointer
    # cohort rather than letting each child independently select.
    def assoc(value,root_name=b'combine_arguments',wrap=False,parent=(3,2),
              local_ptr=False,unique_ptr=None,plain_root=False,missing_aux=False,root_selection=2,padding=0):
        code=bytes.fromhex('8d04114c8b1500000000410302c3')+b'\x90'*padding
        data=struct.pack('<I',value)+(b'ASSOC-'+str(value).encode()+b'!')
        pname=unique_ptr or b'assoc_pointer'
        secs=[(b'.data$Assoc',data,4,[]),
              (b'.text$AC',code,4,[(6,2,4)]),
              (b'.rdata$Ptr',bytes(8),4,[(0,1,1)])]
        rows=[(root_name,0,2,0x20,2),(b'assoc_data',0,1,0,3),
              (pname,0,3,0,3 if local_ptr else 2)]
        for kind,raw,align,rel in secs:rows.extend([(kind,0,len(rows[3:])//2+1,0,3),(b'aux',0,0,0,3)])
        if wrap:
            secs.append((b'.text$Wrap',code,4,[(6,2,4)]))
            rows.append((b'combine_arguments',0,4,0x20,2))
        b=bytearray(obj(secs,rows));so=struct.unpack_from('<I',b,8)[0]
        for j,(sel,par) in enumerate(((5,parent[0]),(0 if plain_root else root_selection,2),(5,parent[1]))):
            if sel:
                flags=struct.unpack_from('<I',b,56+40*j)[0];struct.pack_into('<I',b,56+40*j,flags|0x1000)
            k=3+2*j
            if missing_aux and j==2:continue
            b[so+18*k+17]=1
            b[so+18*(k+1):so+18*(k+2)]=struct.pack('<IHHIHBBH',len(secs[j][1]),len(secs[j][3]),0,0,par,sel,0,0)
        return bytes(b)
    ac1,ac2=assoc(7),assoc(13)
    for j,(copies,want) in enumerate((((ac1,ac2),49),((ac2,ac1),55))):
        packet_ac=frame(app,*copies);acr=run(link,data=packet_ac)
        assert acr.returncode==0 and acr.stdout[:4]==b'CWP2'
        assert (b'ASSOC-7!' if j==0 else b'ASSOC-13!') in acr.stdout
        assert (b'ASSOC-13!' if j==0 else b'ASSOC-7!') not in acr.stdout
        ppe=run(peel,data=acr.stdout);pde=run(dist/'cao-coff-build.exe',data=packet_ac)
        assert ppe.returncode==pde.returncode==0 and ppe.stdout==pde.stdout
        e=d/f'assoc-{j}.exe';e.write_bytes(pde.stdout);assert run(e).returncode==want
    # A retained ordinary wrapper in the losing object refers to the
    # discarded associated global. It must rebind to the selected cohort.
    acpacket=frame(app,assoc(7,b'next_helper'),assoc(13,b'next_helper',wrap=True))
    arun=run(dist/'cao-coff-build.exe',data=acpacket);assert arun.returncode==0
    ax=d/'assoc-remap.exe';ax.write_bytes(arun.stdout);assert run(ax).returncode==49
    # Same semantics when the linker sees association children before
    # their root; local pointer symbols in the surviving cohort work.
    arun=run(dist/'cao-coff-build.exe',data=frame(app,assoc(7,local_ptr=True),assoc(13,local_ptr=True)))
    assert arun.returncode==0;ax=d/'assoc-local.exe';ax.write_bytes(arun.stdout);assert run(ax).returncode==49
    # An unreferenced global exclusively in a discarded child is dead.
    arun=run(dist/'cao-coff-build.exe',data=frame(app,ac1,assoc(13,unique_ptr=b'losing_pointer')))
    assert arun.returncode==0;ax=d/'assoc-dead.exe';ax.write_bytes(arun.stdout);assert run(ax).returncode==49
    ac_entries=[package('app','1.0.0',deps=[('native-provider','1.0.0')],source=stdlib,effect='pure'),
      package('native-provider','1.0.0',deps=[('choice-a','^1.0.0'),('choice-b','1.0.0')],effect='pure',source_objects=[('start',emitter(app))]),
      package('choice-a','1.0.0',effect='pure',source_objects=[('choice',emitter(ac1))]),
      package('choice-b','1.0.0',effect='pure',source_objects=[('choice',emitter(ac2))])]
    registry(ac_entries)
    ad,al,ae=d/'ac-dep',d/'ac-lock',d/'ac-app.exe'
    command('--fresh-managed',mgr,spec,aa,ad,al,ae);assert run(ae).returncode==26
    assert al.read_bytes().endswith(frame(ac1,ac2,app))
    acu=package('choice-a','1.1.0',effect='pure',source_objects=[('choice',emitter(assoc(8)))])
    registry([*ac_entries,acu])
    ad2,al2,ae2=d/'ac-dep2',d/'ac-lock2',d/'ac-app2.exe'
    command('--fresh-managed',mgr,spec,aa,ad2,al2,ae2);assert run(ae2).returncode==27
    ao=d/'ac-old.exe';command('--reviewed-managed',mgr,spec,aa,ad,al,ao)
    assert ao.read_bytes()==ae.read_bytes() and run(ao).returncode==26
    af=d/'ac-frozen.exe';command('--replay',al,af);assert af.read_bytes()==ae.read_bytes()
    badac=[frame(app,assoc(7,parent=(0,2))),frame(app,assoc(7,parent=(1,2))),
      frame(app,assoc(7,parent=(9,2))),frame(app,assoc(7,parent=(3,1))),
      frame(app,assoc(7,plain_root=True)),frame(app,assoc(7,missing_aux=True)),
      frame(app,assoc(7,b'next_helper'),assoc(13,b'next_helper',wrap=True,local_ptr=True)),
      frame(app,assoc(7,b'next_helper'),assoc(13,b'next_helper',wrap=True,unique_ptr=b'losing_pointer'))]
    for j,p in enumerate(badac):
        for ac_tool in (link,dist/'cao-coff-provider.exe',dist/'cao-coff-build.exe'):
            result=run(ac_tool,data=p);assert result.returncode==1 and not result.stdout,(j,ac_tool,result.returncode)
    damaged=bytearray(al2.read_bytes());damaged[-1]^=1
    bad=d/'ac-bad-lock';bad.write_bytes(damaged)
    ex=d/'ac-bad.exe';command('--replay',bad,ex,want=1);assert not ex.exists()
    print('COFF associative COMDAT (5): transitive parent graph, selected pointer/data cohort, retained references, source packages 26->27 old26, 8 invalid packets in 3 entries',flush=True)
    # EXACT_MATCH compares the relocation's position, kind, addend
    # and target identity rather than object-local symbol row numbers.
    def exactco(target=b'external_constant',reorder=False,local=False,local_off=10,local_name=b'local_const',reltyp=4):
        code=bytes.fromhex('8d0411030500000000c3')+(struct.pack('<II',13,13) if local else b'')
        sym=(local_name,local_off,1,0,3) if local else (target,0,0,0,2)
        key=(b'combine_arguments',0,1,0x20,2)
        aux=(b'.text$E',0,1,0,3);placeholder=(b'aux',0,0,0,3)
        if reorder:rows=[sym,key,aux,placeholder];si=0;arow=2
        else:rows=[key,aux,placeholder,sym];si=3;arow=1
        raw=bytearray(obj([(b'.text$E',code,4,[(5,si,reltyp)])],rows))
        so=struct.unpack_from('<I',raw,8)[0]
        flags=struct.unpack_from('<I',raw,56)[0];struct.pack_into('<I',raw,56,flags|0x1000)
        raw[so+18*arow+17]=1
        raw[so+18*(arow+1):so+18*(arow+2)]=struct.pack('<IHHIHBBH',len(code),1,0,0,1,4,0,0)
        return bytes(raw)
    ec1,ec2=exactco(),exactco(reorder=True)
    first=check((app,ec1,ec2,constant(13)),55,'exact-reloc')
    second=check((app,ec2,ec1,constant(13)),55,'exact-reloc-reorder')
    assert first==second
    check((app,exactco(local=True),exactco(local=True,reorder=True,local_name=b'different_name')),55,'exact-local')
    # LARGEST must be independent of candidate order; equal size ties
    # preserve input order. Test association cohort follows replacement.
    lg1=fn(7,6);lg2=comdat(b'combine_arguments',bytes.fromhex('8d44110dc390'),6)
    for j,order in enumerate(((lg1,lg2),(lg2,lg1))):
        image=check((app,*order),55,f'largest-{j}')
        assert bytes.fromhex('8d44110dc390') in image and bytes.fromhex('8d441107c3') not in image
    check((app,lg1,fn(13,6)),49,'largest-tie')
    check((app,fn(13,6),lg1),55,'largest-tie-reverse')
    acsmall=assoc(7,root_selection=6);acbig=assoc(13,root_selection=6,padding=1)
    for j,order in enumerate(((acsmall,acbig),(acbig,acsmall))):
        packet_lg=frame(app,*order);carrier=run(link,data=packet_lg)
        assert carrier.returncode==0 and b'ASSOC-13!' in carrier.stdout and b'ASSOC-7!' not in carrier.stdout
        result=run(dist/'cao-coff-build.exe',data=packet_lg);assert result.returncode==0
        e=d/f'largest-cohort-{j}.exe';e.write_bytes(result.stdout);assert run(e).returncode==55
    le=[package('app','1.0.0',deps=[('native-provider','1.0.0')],source=stdlib,effect='pure'),
       package('native-provider','1.0.0',deps=[('choice-a','^1.0.0'),('choice-b','1.0.0')],effect='pure',source_objects=[('start',emitter(app))]),
       package('choice-a','1.0.0',effect='pure',source_objects=[('choice',emitter(acsmall))]),
       package('choice-b','1.0.0',effect='pure',source_objects=[('choice',emitter(acbig))])]
    registry(le)
    ld,ll,lx=d/'lg-dep',d/'lg-lock',d/'lg-app.exe'
    packet=frame(acsmall,acbig,app)
    order_check=run(link,data=packet);assert order_check.returncode==0,('managed order link',order_check.returncode)
    order_check=run(dist/'cao-coff-build.exe',data=packet);assert order_check.returncode==0,('managed order build',order_check.returncode)
    oo.write_bytes(packet)
    command('--fresh',reg,ws,aa,oo,d/'lg-raw-dep',d/'lg-raw-lock',d/'lg-raw.exe')
    assert run(d/'lg-raw.exe').returncode==32
    command('--fresh-managed',mgr,spec,aa,ld,ll,lx);assert run(lx).returncode==32
    assert ll.read_bytes().endswith(frame(acsmall,acbig,app))
    assert ll.read_bytes()==(d/'lg-raw-lock').read_bytes() and lx.read_bytes()==(d/'lg-raw.exe').read_bytes()
    lu=package('choice-a','1.1.0',effect='pure',source_objects=[('choice',emitter(assoc(8,root_selection=6,padding=2)))])
    registry([*le,lu])
    ld2,ll2,lx2=d/'lg-dep2',d/'lg-lock2',d/'lg-app2.exe'
    command('--fresh-managed',mgr,spec,aa,ld2,ll2,lx2);assert run(lx2).returncode==27
    lo=d/'lg-old.exe';command('--reviewed-managed',mgr,spec,aa,ld,ll,lo)
    assert lo.read_bytes()==lx.read_bytes() and run(lo).returncode==32
    lf=d/'lg-frozen.exe';command('--replay',ll,lf);assert lf.read_bytes()==lx.read_bytes()
    alt=obj([(b'.rdata',struct.pack('<I',13),4,[])],[(b'alternate_constant',0,1,0,2)])
    badexact=[frame(app,ec1,exactco(target=b'alternate_constant'),constant(13),alt),
        frame(app,ec1,exactco(reltyp=5),constant(13)),
        frame(app,exactco(local=True),exactco(local=True,local_off=14)),
        frame(app,lg1,fn(7,2)),frame(app,lg1,fn(7,6,align=3)),
        frame(app,fn(7,8))]
    for j,p in enumerate(badexact):
        for tl in (link,dist/'cao-coff-provider.exe',dist/'cao-coff-build.exe'):
            r=run(tl,data=p);assert r.returncode==1 and not r.stdout,(j,tl,r.returncode)
    corrupted=bytearray(ll2.read_bytes());corrupted[-1]^=1
    wronglock=d/'lg-bad-lock';wronglock.write_bytes(corrupted)
    badexe=d/'lg-bad.exe';command('--replay',wronglock,badexe,want=1);assert not badexe.exists()
    print('COFF semantic EXACT_MATCH with global/local relocation, LARGEST and associated cohort replacement, source packages 32->27 old32, 6 invalid packets in 3 entries',flush=True)
    # NEWEST uses only unsigned timestamps in the locked COFF inputs.
    # A tie is stable, with no consultation of the system clock.
    def stamped(raw,ts):
        b=bytearray(raw);struct.pack_into('<I',b,4,ts);return bytes(b)
    na=stamped(fn(7,7),1);nb=stamped(fn(13,7),0xffffffff)
    check((app,na,nb),55,'newest-forward')
    check((app,nb,na),55,'newest-reverse')
    check((app,stamped(fn(7,7),3),stamped(fn(13,7),3)),49,'newest-tie')
    check((app,stamped(fn(13,7),0),stamped(fn(7,7),0)),55,'newest-zero')
    newer=stamped(assoc(13,root_selection=7),5);older=stamped(assoc(7,root_selection=7),3)
    for j,order in enumerate(((older,newer),(newer,older))):
        packet=frame(app,*order);ca=run(link,data=packet)
        assert ca.returncode==0 and b'ASSOC-13!' in ca.stdout and b'ASSOC-7!' not in ca.stdout
        rr=run(dist/'cao-coff-build.exe',data=packet);assert rr.returncode==0
        e=d/f'newest-cohort-{j}.exe';e.write_bytes(rr.stdout);assert run(e).returncode==55
    # SECTION and SECREL are output-section positions. RX includes the
    # 128-byte provider-call prefix; RW follows its own PE section base.
    def section_reader():
        code=bytearray.fromhex('8d0411');rel=[]
        for j,prefix in enumerate(('440fb715','448b15','440fb715','448b15')):
            code.extend(bytes.fromhex(prefix));rel.append((len(code),j+1,4))
            code.extend(bytes(4));code.extend(bytes.fromhex('4401d0'))
        code.append(0xc3)
        return obj([(b'.text',bytes(code),4,rel)],
                   [(b'cao_pfn',0,1,0x20,2),(b'rw_sec',0,0,0,2),(b'rw_off',0,0,0,2),
                    (b'bss_sec',0,0,0,2),(b'bss_off',0,0,0,2)])
    def meta(rw_add=0,ro_add=4,sect_add=0,align=4,overlap=False):
        data=bytearray(32)
        for pad in (2,10,18,26):struct.pack_into('<H',data,pad,0x5a5a)
        struct.pack_into('<H',data,0,sect_add);struct.pack_into('<i',data,4,rw_add);struct.pack_into('<i',data,28,ro_add)
        rel=[(0,8,10),(4,8,11),(8,9,10),(12,9,11),(16,10,10),(20,10,11),(24,11,10),(28,11,11)]
        if overlap:rel.insert(1,(0,8,10))
        rows=[(name,i*4,1,0,2 if i<4 else 3) for i,name in enumerate((b'rw_sec',b'rw_off',b'bss_sec',b'bss_off',b'code_sec',b'code_off',b'ro_sec',b'ro_off'))]
        rows.extend([(b'storage_rw',0,0,0,2),(b'storage_bss',0,0,0,2),(b'cao_pfn',0,0,0x20,2),(b'ro_value',0,0,0,2)])
        return obj([(b'.rdata$A',bytes(data)+b'SECRELTABLE!',align,rel)],rows)
    storage=obj([(b'.data$X',bytes(8),4,[]),(b'.bss$X',16,4,[]),(b'.rdata$Z',b'ROVALUE!',4,[])],
       [(b'storage_rw',4,1,0,2),(b'storage_bss',0,2,0,2),(b'ro_value',0,3,0,2)])
    sr=section_reader()
    for j,offset in enumerate((0,-4)):
        packet=frame(sr,meta(rw_add=offset),storage)
        car=run(link,data=packet);assert car.returncode==0 and car.stdout[:4]==b'CWP2'
        t=car.stdout.index(b'SECRELTABLE!')-32
        values=struct.unpack_from('<8I',car.stdout,t)
        ro_off=car.stdout.index(b'ROVALUE!')-24+128+4
        assert values==(0x5a5a0003,4+offset,0x5a5a0003,8,0x5a5a0002,128+struct.unpack_from('<I',car.stdout,4)[0],0x5a5a0002,ro_off),values
        pe=run(peel,data=car.stdout);di=run(dist/'cao-coff-build.exe',data=packet)
        assert pe.returncode==di.returncode==0 and pe.stdout==di.stdout
        # independently check actual section table and indexed relative RO address
        assert pe.stdout[0x188:0x18e]==b'.idata' and pe.stdout[0x1b0:0x1b5]==b'.text' and pe.stdout[0x1d8:0x1dd]==b'.data'
        rx_file=struct.unpack_from('<I',pe.stdout,0x1b0+20)[0]
        assert pe.stdout[rx_file+ro_off:rx_file+ro_off+4]==b'LUE!'
        e=d/f'section-relative-{j}.exe';e.write_bytes(di.stdout);assert run(e).returncode==60+offset
    # Native manager automatically builds newest associative objects
    # from locked independent source packages. A later timestamp, not
    # package/object order, changes the selected contribution.
    ne=[package('app','1.0.0',deps=[('native-provider','1.0.0')],source=stdlib,effect='pure'),
       package('native-provider','1.0.0',deps=[('choice-a','^1.0.0'),('choice-b','1.0.0')],effect='pure',source_objects=[('start',emitter(app))]),
       package('choice-a','1.0.0',effect='pure',source_objects=[('choice',emitter(older))]),
       package('choice-b','1.0.0',effect='pure',source_objects=[('choice',emitter(newer))])]
    registry(ne)
    nd,nl,nx=d/'newest-dep',d/'newest-lock',d/'newest-app.exe'
    command('--fresh-managed',mgr,spec,aa,nd,nl,nx);assert run(nx).returncode==32
    nu=package('choice-a','1.1.0',effect='pure',source_objects=[('choice',emitter(stamped(assoc(8,root_selection=7),6)))])
    registry([*ne,nu])
    nd2,nl2,nx2=d/'newest-dep2',d/'newest-lock2',d/'newest-app2.exe'
    command('--fresh-managed',mgr,spec,aa,nd2,nl2,nx2);assert run(nx2).returncode==27
    no=d/'newest-old.exe';command('--reviewed-managed',mgr,spec,aa,nd,nl,no)
    assert no.read_bytes()==nx.read_bytes() and run(no).returncode==32
    nf=d/'newest-frozen.exe';command('--replay',nl,nf);assert nf.read_bytes()==nx.read_bytes()
    # Section-relative data source packages also use the official entry.
    me=[package('app','1.0.0',deps=[('native-provider','1.0.0')],source=stdlib,effect='pure'),
        package('native-provider','1.0.0',deps=[('meta','^1.0.0'),('section-storage','1.0.0')],effect='pure',source_objects=[('start',emitter(sr))]),
        package('meta','1.0.0',effect='pure',source_objects=[('table',emitter(meta()))]),
        package('section-storage','1.0.0',effect='pure',source_objects=[('storage',emitter(storage))])]
    registry(me)
    md,ml,mx=d/'meta-dep',d/'meta-lock',d/'meta-app.exe'
    command('--fresh-managed',mgr,spec,aa,md,ml,mx);assert run(mx).returncode==37
    assert ml.read_bytes().endswith(frame(meta(),sr,storage))
    mu=package('meta','1.1.0',effect='pure',source_objects=[('table',emitter(meta(rw_add=-4)))])
    registry([*me,mu])
    md2,ml2,mx2=d/'meta-dep2',d/'meta-lock2',d/'meta-app2.exe'
    command('--fresh-managed',mgr,spec,aa,md2,ml2,mx2);assert run(mx2).returncode==33
    mo=d/'meta-old.exe';command('--reviewed-managed',mgr,spec,aa,md,ml,mo)
    assert mo.read_bytes()==mx.read_bytes() and run(mo).returncode==37
    mf=d/'meta-frozen.exe';command('--replay',ml,mf);assert mf.read_bytes()==mx.read_bytes()
    # Invalid section index addends, section-relative out-of-range
    # addends, improper slot alignment, overlapping and mixed strategies.
    badmeta=[frame(sr,meta(sect_add=1),storage),frame(sr,meta(rw_add=-5),storage),
      frame(sr,meta(ro_add=8),storage),frame(sr,meta(align=2),storage),frame(sr,meta(overlap=True),storage),
      frame(sr,meta()),frame(app,na,fn(7,6)),frame(app,na,fn(7,7,align=3))]
    for j,p in enumerate(badmeta):
        for st_tool in (link,dist/'cao-coff-provider.exe',dist/'cao-coff-build.exe'):
            r=run(st_tool,data=p);assert r.returncode==1 and not r.stdout,(j,st_tool,r.returncode)
    for label,locked in (('newest',nl2),('meta',ml2)):
        corrupt=bytearray(locked.read_bytes());corrupt[-1]^=1
        bad=d/(label+'-bad-lock');bad.write_bytes(corrupt)
        ex=d/(label+'-bad.exe');command('--replay',bad,ex,want=1);assert not ex.exists()
    print('COFF NEWEST (7) locked timestamp and cohort; SECTION/SECREL output section indices/offsets, native packages 32->27 old32 and 37->33 old37; 8 invalid packets in 3 entries',flush=True)
    # Fixed-base instruction-encoded absolute relocations and decorated names.
    decorated=b'?combine@@YAHHH@Z'
    imm_app=obj([(b'.text',bytes.fromhex('4883ec2848b80000000000000000ffd04883c428c3'),5,[(6,1,1)])],
        [(b'cao_pfn',0,1,0x20,2),(decorated,0,0,0x20,2)])
    def imm_helper(*, scalar_type=2, scalar_add=1, local_value=3, local_add=-1, opcode=b'\x41\xba'):
        code=bytearray.fromhex('8d0411');rels=[]
        def load(prefix,idx,typ,val,width):
            code.extend(prefix);rels.append((len(code),idx,typ));code.extend(int(val).to_bytes(width,'little',signed=val<0))
        load(bytes.fromhex('41ba'),1,2,0,4)
        code.extend(bytes.fromhex('410302'))
        load(bytes.fromhex('41bb'),2,3,0,4)
        code.extend(bytes.fromhex('4981c300004000410303'))
        load(opcode,3,scalar_type,scalar_add,4)
        code.extend(bytes.fromhex('4401d0'))
        load(bytes.fromhex('49bb'),4,1,local_add,8)
        code.extend(bytes.fromhex('4401d8'))
        load(bytes.fromhex('0305'),5,4,0,4)
        code.extend(b'\xc3')
        return obj([(b'.text',bytes(code),7,rels),
                    (b'.rdata',struct.pack('<Q',2),4,[(0,3,1)])],
                    [(decorated,0,1,0x20,2),(b'external_counter',0,0,0,2),
                     (b'external_constant',0,0,0,2),(b'$scalar.value@1',0,0,0,2),
                     (b'local.absolute',local_value,-1,0,3),(b'local.scalar.slot',0,2,0,3)])
    def imm_scalar(v=5,typ=0,name=b'$scalar.value@1'):
        return obj([(b'.rdata',b'\0',1,[])],[(name,v,-1,typ,2)])
    ih=imm_helper()
    def imm_packet(v=5,helper_obj=ih):
        return frame(imm_app,helper_obj,counter(7),constant(13),imm_scalar(v))
    # 42+7+13+6+2+7 = 77. Both code and RO scalar cells are
    # relocated, with an independent absolute symbol for a true constant.
    for i,v in enumerate((5,6)):
        packet=imm_packet(v)
        st=run(link,data=packet);assert st.returncode==0 and st.stdout[:4]==b'CWP2'
        assert run(dist/'cao-coff-provider.exe',data=packet).stdout==st.stdout
        out=run(peel,data=st.stdout);direct=run(dist/'cao-coff-build.exe',data=packet)
        assert out.returncode==direct.returncode==0 and out.stdout==direct.stdout
        ex=d/f'imm-{i}.exe';ex.write_bytes(out.stdout);assert (actual:=run(ex).returncode)==77+2*i,actual
        assert struct.pack('<Q',v+2) in st.stdout
    # Source packages contain decorated references and ABS constants.
    ie=[package('app','1.0.0',deps=[('native-provider','1.0.0')],source=stdlib,effect='pure'),
        package('native-provider','1.0.0',deps=[('imm-helper','1.0.0')],effect='pure',source_objects=[('start',emitter(imm_app))]),
        package('imm-helper','1.0.0',deps=[('imm-values','^1.0.0')],effect='pure',source_objects=[('work',emitter(ih))]),
        package('imm-values','1.0.0',effect='pure',source_objects=[('a-counter',emitter(counter(7))),('b-ro',emitter(constant(13))),('c-absolute',emitter(imm_scalar(5)))])]
    registry(ie)
    idep,il,ix=d/'imm-dep',d/'imm-lock',d/'imm-app.exe'
    command('--fresh-managed',mgr,spec,aa,idep,il,ix)
    assert run(ix).returncode==54
    oo.write_bytes(frame(ih,counter(7),constant(13),imm_scalar(5),imm_app))
    id0,il0,ix0=d/'imm-raw-dep',d/'imm-raw-lock',d/'imm-raw.exe'
    command('--fresh',reg,ws,aa,oo,id0,il0,ix0)
    assert il0.read_bytes()==il.read_bytes() and ix0.read_bytes()==ix.read_bytes()
    iu=package('imm-values','1.1.0',effect='pure',source_objects=[('a-counter',emitter(counter(7))),('b-ro',emitter(constant(13))),('c-absolute',emitter(imm_scalar(6)))])
    registry([*ie,iu]);id2,il2,ix2=d/'imm-dep2',d/'imm-lock2',d/'imm-app2.exe'
    command('--fresh-managed',mgr,spec,aa,id2,il2,ix2);assert run(ix2).returncode==56
    io=d/'imm-old.exe';command('--reviewed-managed',mgr,spec,aa,idep,il,io)
    assert io.read_bytes()==ix.read_bytes() and run(io).returncode==54
    fr=d/'imm-frozen.exe';command('--replay',il,fr);assert fr.read_bytes()==ix.read_bytes()
    # Fail closed: code opcode/type mismatch, scalar RVA/PC-relative,
    # under/overflow, bad symbol type, duplicate and absent definition.
    bad_opcode=bytearray(imm_app);bad_opcode[64]=0x90
    bad_imm=[imm_packet(helper_obj=imm_helper(opcode=b'\x49\xba')),
       imm_packet(helper_obj=imm_helper(opcode=b'\x41\x90')),
       imm_packet(helper_obj=imm_helper(scalar_type=3)),
       imm_packet(helper_obj=imm_helper(scalar_type=4)),
       imm_packet(v=0xffffffff),imm_packet(v=0,helper_obj=imm_helper(scalar_add=-1)),
       imm_packet(helper_obj=imm_helper(local_value=0,local_add=-1)),
       frame(imm_app,ih,counter(7),constant(13),imm_scalar(5,typ=0x20)),
       frame(imm_app,ih,counter(7),constant(13),imm_scalar(5),imm_scalar(6)),
       frame(imm_app,ih,counter(7),constant(13),imm_scalar(5,name=b'$SCALAR.value@1')),
       frame(bad_opcode,ih,counter(7),constant(13),imm_scalar(5))]
    for j,p in enumerate(bad_imm):
        for t in (link,dist/'cao-coff-provider.exe',dist/'cao-coff-build.exe'):
            r=run(t,data=p);assert r.returncode==1 and not r.stdout,(j,t,r.returncode)
    bad=bytearray(il.read_bytes());bad[-1]^=1
    bp=d/'imm-bad-lock';bp.write_bytes(bad)
    be=d/'imm-bad.exe';command('--replay',bp,be,want=1);assert not be.exists()
    print('COFF MOV immediate ADDR64/ADDR32/RVA and ABS scalar symbols, decorated names; five independent objects; managed 54->56 old54; 11 invalid packets in 3 entries',flush=True)
    # Archive extraction must also coalesce selected COMDAT groups.
    # Each selected member has an independently demanded ordinary symbol.
    # An unselected duplicate is not part of COMDAT selection.
    def ar(*members):
        result=bytearray(b'!<arch>\n')
        for i,m in enumerate(members):
            head=(f'm{i}.obj/'.ljust(16)+'0'.ljust(12)+'0'.ljust(6)+'0'.ljust(6)+'644'.ljust(8)+str(len(m)).ljust(10)+'`\n').encode()
            assert len(head)==60
            result.extend(head+m+(b'\n' if len(m)&1 else b''))
        return bytes(result)
    def archive_exec(objects,want,label):
        packet=frame(*objects)
        r=run(link,data=packet);assert r.returncode==0,(label,'link',r.returncode)
        p=run(peel,data=r.stdout);v=run(dist/'cao-coff-build.exe',data=packet)
        assert p.returncode==v.returncode==0 and p.stdout==v.stdout,(label,'direct')
        assert run(dist/'cao-coff-provider.exe',data=packet).stdout==r.stdout
        exe=d/(label+'.exe');exe.write_bytes(v.stdout)
        assert run(exe).returncode==want,(label,run(exe).returncode,want)
        return r.stdout,v.stdout
    # First ordinary demand chooses one COMDAT member only, even NODUP.
    for sel in (1,2,3,4,6,7):
        one=fn(7,sel);other=fn(13,sel)
        assert archive_exec((app,ar(one,other)),49,f'archive-only-{sel}')==archive_exec((app,one),49,f'explicit-only-{sel}')
    # Explicit root, archive wrapper demands its member; loser wrapper
    # rebounds to the winner. LARGEST must replace the previous winner.
    for sel in (2,3,4,6,7):
        first=assoc(7,b'next_helper',root_selection=sel)
        # Exact match includes relocation targets: use identical value for exact,
        # and distinct data with a longer root for largest.
        second=assoc(7 if sel==4 else 13,b'next_helper',wrap=True,root_selection=sel,padding=int(sel==6))
        # EXACT_MATCH local relocated association is not supported in root
        # (already bounded by explicit-object rules); test ordinary EXACT root.
        if sel==4:
            first=comdat(b'next_helper',bytes.fromhex('8d441107c3'),4)
            second=comdat(b'next_helper',bytes.fromhex('8d441107c3'),4,wrap=True)
        if sel==7:
            second=bytearray(second);struct.pack_into('<I',second,4,1);second=bytes(second)
        want=55 if sel in (6,7) else 49
        got=archive_exec((app,first,ar(second)),want,f'archive-assoc-{sel}')
        assert got==archive_exec((app,first,second),want,f'explicit-assoc-{sel}')
        if sel!=4:
            assert (b'ASSOC-13!' if want==55 else b'ASSOC-7!') in got[0]
            assert (b'ASSOC-7!' if want==55 else b'ASSOC-13!') not in got[0]
    # Two archive members independently demanded by distinct ordinary
    # symbols, in a single archive or across two archives.
    alt=b'combine_alternate'; assert len(alt)==len(b'combine_arguments')
    first=assoc(7,b'next_helper',wrap=True,root_selection=6)
    second=assoc(13,b'next_helper',wrap=True,root_selection=6,padding=1).replace(b'combine_arguments\0',alt+b'\0')
    assert second!=assoc(13,b'next_helper',wrap=True,root_selection=6,padding=1)
    # Entry calls first and then second; second sees same original args
    # (callee leaves ecx,edx unchanged) and returns selected winner.
    dual=obj([(b'.text',bytes.fromhex('4883ec28e800000000e8000000004883c428c3'),5,[(5,1,4),(10,2,4)])],
             [(b'cao_pfn',0,1,0x20,2),(b'combine_arguments',0,0,0x20,2),(alt,0,0,0x20,2)])
    expected=archive_exec((dual,first,second),55,'archive-explicit-cohort')
    assert archive_exec((dual,ar(first,second)),55,'archive-two-cohorts')==expected
    assert archive_exec((dual,ar(first),ar(second)),55,'archive-two-archives')==expected
    assert archive_exec((dual,ar(second,first)),55,'archive-reversed-cohorts')[0].find(b'ASSOC-7!')<0
    # Reject selected incompatible duplicate groups and malformed
    # association graphs, including members which would never be selected.
    bad_archive=[frame(app,assoc(7,b'next_helper',root_selection=1),ar(assoc(13,b'next_helper',wrap=True,root_selection=1))),
        frame(app,assoc(7,b'next_helper',root_selection=2),ar(assoc(13,b'next_helper',wrap=True,root_selection=3))),
        frame(app,comdat(b'next_helper',bytes.fromhex('8d441107c3'),4),ar(comdat(b'next_helper',bytes.fromhex('8d44110dc3'),4,wrap=True))),
        frame(app,ar(fn(7),assoc(7,parent=(1,2)))),
        frame(app,ar(fn(7),assoc(7,parent=(3,1)))),
        frame(app,ar(fn(7),assoc(7,missing_aux=True)))]
    for j,packet in enumerate(bad_archive):
        for archive_tool in (link,dist/'cao-coff-provider.exe',dist/'cao-coff-build.exe'):
            bad=run(archive_tool,data=packet);assert bad.returncode==1 and not bad.stdout,(j,archive_tool,bad.returncode)
    # Public managed source package retains complete archive and replays
    # previous lock after a newer winning associative group is published.
    creg=[package('app','1.0.0',deps=[('native-provider','1.0.0')],source=stdlib,effect='pure'),
          package('native-provider','1.0.0',deps=[('choice-archive','^1.0.0')],effect='pure',source_objects=[('entry',emitter(dual))]),
          package('choice-archive','1.0.0',effect='pure',source_objects=[('cohort',emitter(ar(first,second)))])]
    registry(creg)
    dd,lk,ex=d/'ca-dep',d/'ca-lock',d/'ca-app.exe'
    oo.write_bytes(frame(ar(first,second),dual))
    command('--fresh',reg,ws,aa,oo,d/'ca-raw-dep',d/'ca-raw-lock',d/'ca-raw.exe')
    command('--fresh-managed',mgr,spec,aa,dd,lk,ex);assert run(ex).returncode==32
    assert lk.read_bytes().endswith(frame(ar(first,second),dual))
    assert lk.read_bytes()==(d/'ca-raw-lock').read_bytes() and ex.read_bytes()==(d/'ca-raw.exe').read_bytes()
    second_new=assoc(14,b'next_helper',wrap=True,root_selection=6,padding=1).replace(b'combine_arguments\0',alt+b'\0')
    registry([*creg,package('choice-archive','1.1.0',effect='pure',source_objects=[('cohort',emitter(ar(first,second_new)))])])
    dd2,lk2,ex2=d/'ca-dep2',d/'ca-lock2',d/'ca-app2.exe'
    command('--fresh-managed',mgr,spec,aa,dd2,lk2,ex2);assert run(ex2).returncode==33
    oldex=d/'ca-old.exe';command('--reviewed-managed',mgr,spec,aa,dd,lk,oldex);assert oldex.read_bytes()==ex.read_bytes() and run(oldex).returncode==32
    frozen=d/'ca-frozen.exe';command('--replay',lk,frozen);assert frozen.read_bytes()==ex.read_bytes()
    print('COFF archive COMDAT selected members: canonical selection 1/2/3/4/6/7 and transitive association 5, two archives, 18 invalid entry checks, managed 32->33 old32',flush=True)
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

    # A live 16-object cohort: every member lies on a real call/tail chain.
    # The final member provides the numerical result. Reversed archive order
    # forces multiple demand passes rather than one linear append.
    def make_chain(n, bias):
        names=[b'combine_arguments']+[f'cohort_{i:02}'.encode() for i in range(1,n)]
        out=[]
        for i,name in enumerate(names):
            if i==n-1:
                out.append(obj([(b'.text',bytes.fromhex('8d041183c0')+bytes([bias])+b'\xc3',3,[])],[(name,0,1,0x20,2)]))
            else:
                out.append(obj([(b'.text',bytes.fromhex('83c101e900000000'),3,[(4,1,4)])],[(name,0,1,0x20,2),(names[i+1],0,0,0x20,2)]))
        return out
    live=make_chain(15,7)
    exact=archive_exec((app,*live),63,'sixteen-direct-live')
    assert archive_exec((app,ar(*reversed(live))),63,'sixteen-archive-live')==exact
    # A second independently packed archive can provide the rest of the chain.
    assert archive_exec((app,ar(*reversed(live[:7])),ar(*reversed(live[7:]))),63,'sixteen-two-archives')==exact
    extra=make_chain(16,7)
    sevent=archive_exec((app,*extra),64,'seventeen-direct-live')
    assert archive_exec((app,ar(*reversed(extra))),64,'seventeen-archive-live')==sevent
    wide=make_chain(64,7)
    wide_exact=archive_exec((app,*wide),112,'sixty-five-direct-live')
    assert archive_exec((app,ar(*reversed(wide))),112,'sixty-five-archive-live')==wide_exact
    assert archive_exec((app,ar(*reversed(wide[:32])),ar(*reversed(wide[32:]))),112,'sixty-five-two-archives')==wide_exact
    larger=make_chain(128,7)
    larger_exact=archive_exec((app,*larger),176,'129-direct-live')
    assert archive_exec((app,ar(*reversed(larger))),176,'129-archive-live')==larger_exact
    if os.environ.get('CAO_WIN64_PRIOR_MULTI'):
        prior=Path(os.environ['CAO_WIN64_PRIOR_MULTI']).resolve()
        baseline=run(prior,data=frame(app,*live));assert baseline.returncode==0 and baseline.stdout==run(link,data=frame(app,*live)).stdout
        assert run(prior,data=frame(app,*extra)).returncode==1
        assert run(prior,data=frame(app,ar(*reversed(extra)))).returncode==1
    if not native:
        fault={'CAO_PE_ALLOC_FAIL_ABOVE':'1048576'}
        assert run(link,data=frame(app,*live),extra=fault).returncode==0
        # Dynamic section and symbol storage shrink each object descriptor.
        # Both cohorts now fit the injected 1 MiB allocation ceiling.
        # Fail the actual geometric vector growth to 512 descriptors.
        assert run(link,data=frame(app,*wide),extra=fault).returncode==0
        fault_chain=make_chain(256,7)
        for pkt in (frame(app,*fault_chain),frame(app,ar(*reversed(fault_chain)))):
            assert run(link,data=pkt,extra=fault).returncode==0
            denied=run(link,data=pkt,extra={'CAO_PE_ALLOC_FAIL_EXACT':str(512*56)})
            assert denied.returncode==1 and not denied.stdout
    for packet in (frame(app,*wide[:-1]),frame(app,*wide[:-1],wide[-2]),
                   b'CMX1'+struct.pack('<I',0xffffffff)+frame(app,*extra)[8:]):
        for wide_tool in (link,dist/'cao-coff-provider.exe',dist/'cao-coff-build.exe'):
            r=run(wide_tool,data=packet);assert r.returncode==1 and not r.stdout
    # Exercise the formal native registry-to-build path at the former boundary,
    # mixing object-source and prebuilt entries and transitive package edges.
    # Sources and entries sort lexically in deterministic canonical order.
    graph=[
        package('wide-root','1.0.0',source=stdlib,deps=[('wide-entry','1.0.0')],effect='pure'),
        package('wide-entry','1.0.0',source_objects=[('entry',emitter(app))],deps=[('wide-middle','1.0.0')],effect='pure'),
        package('wide-middle','1.0.0',source_objects=[(f'part-{i:02}',emitter(x)) for i,x in enumerate(live[:7])],deps=[('wide-leaf','^1.0.0')],effect='pure'),
        package('wide-leaf','1.0.0',[(f'part-{i:02}',x) for i,x in enumerate(live[7:])],effect='pure'),
    ]
    wide_ws=d/'wide-workspace';wide_ws.write_bytes(b'CAO-WORKSPACE\t2\nallow\tpure\nrequire\twide-root\t1.0.0\nuse\twide-root\tfragment\tmain\n')
    registry(graph)
    wd,wl,we=d/'wide.dep',d/'wide.lock',d/'wide.exe'
    command('--fresh-managed',mgr,wide_ws,aa,wd,wl,we)
    assert run(we).returncode==40
    assert wl.read_bytes().endswith(frame(app,*live[7:],*live[:7]))
    upgraded_live=make_chain(15,8)
    higher=package('wide-leaf','1.1.0',source_objects=[(f'part-{i:02}',emitter(x)) for i,x in enumerate(upgraded_live[7:])],effect='pure')
    registry(graph+[higher])
    nd,nl,ne=d/'wide-next.dep',d/'wide-next.lock',d/'wide-next.exe'
    command('--fresh-managed',mgr,wide_ws,aa,nd,nl,ne)
    assert run(ne).returncode==41 and b'wide-leaf\t1.1.0' in nd.read_bytes()
    old=d/'wide-old.exe';command('--replay',wl,old);assert old.read_bytes()==we.read_bytes() and run(old).returncode==40
    previous=d/'wide-review.exe';command('--reviewed-managed',mgr,wide_ws,aa,wd,wl,previous)
    assert previous.read_bytes()==we.read_bytes()
    # One package may itself contribute fifteen independent entries.
    one_graph=[graph[0],
        package('wide-entry','1.0.0',source_objects=[('entry',emitter(app))],deps=[('wide-single','1.0.0')],effect='pure'),
        package('wide-single','1.0.0',source_objects=[(f'part-{i:02}',emitter(x)) for i,x in enumerate(live)],effect='pure')]
    registry(one_graph)
    od,ol,oe=d/'wide-single.dep',d/'wide-single.lock',d/'wide-single.exe'
    command('--fresh-managed',mgr,wide_ws,aa,od,ol,oe)
    assert run(oe).returncode==40 and ol.read_bytes().endswith(frame(app,*live))
    # The same chain packaged as one reverse-ordered static archive, pinned
    # in full in the workspace object lock, recursively extracts 15 members.
    ar_graph=[graph[0],
        package('wide-entry','1.0.0',source_objects=[('entry',emitter(app))],deps=[('wide-archive','^1.0.0')],effect='pure'),
        package('wide-archive','1.0.0',source_objects=[('graph',emitter(ar(*reversed(live))))],effect='pure')]
    registry(ar_graph)
    ad,al,ae=d/'wide-ar.dep',d/'wide-ar.lock',d/'wide-ar.exe'
    command('--fresh-managed',mgr,wide_ws,aa,ad,al,ae)
    assert run(ae).returncode==40
    ar_graph.append(package('wide-archive','1.1.0',source_objects=[('graph',emitter(ar(*reversed(upgraded_live))))],effect='pure'))
    registry(ar_graph)
    bd,bl,be=d/'wide-ar-next.dep',d/'wide-ar-next.lock',d/'wide-ar-next.exe'
    command('--fresh-managed',mgr,wide_ws,aa,bd,bl,be)
    assert run(be).returncode==41
    ar_old=d/'wide-ar-old.exe';command('--replay',al,ar_old);assert ar_old.read_bytes()==ae.read_bytes() and run(ar_old).returncode==40
    # Restore the original entry dependency before exercising wide managed input.
    package('wide-entry','1.0.0',source_objects=[('entry',emitter(app))],deps=[('wide-middle','1.0.0')],effect='pure')
    # The 65-object chain exercises one package's dynamic entry vector,
    # mixed raw and Cao source input, lexical sorting, and private lock replay.
    wide_graph=[graph[0],
        package('wide-entry','1.0.0',source_objects=[('entry',emitter(app))],deps=[('wide-all','1.0.0')],effect='pure'),
        package('wide-all','1.0.0',[(f'part-{i:03}',wide[i]) for i in reversed(range(32))],
                source_objects=[(f'part-{i:03}',emitter(wide[i])) for i in reversed(range(32,64))],effect='pure')]
    registry(wide_graph)
    xd,xl,xe=d/'wide65.dep',d/'wide65.lock',d/'wide65.exe'
    command('--fresh-managed',mgr,wide_ws,aa,xd,xl,xe)
    assert run(xe).returncode==89 and xl.read_bytes().endswith(frame(wide[0],*wide[1:],app))
    registry(wide_graph[::-1])
    xreview=d/'wide65-reviewed.exe';command('--reviewed-managed',mgr,wide_ws,aa,xd,xl,xreview)
    xreplay=d/'wide65-replay.exe';command('--replay',xl,xreplay)
    assert xe.read_bytes()==xreview.read_bytes()==xreplay.read_bytes() and run(xreplay).returncode==89
    if os.environ.get('CAO_WIN64_PRIOR_BUILD'):
        rejected=[d/'old65-dep',d/'old65-lock',d/'old65.exe']
        assert run(Path(os.environ['CAO_WIN64_PRIOR_BUILD']).resolve(),'--fresh-managed',mgr,wide_ws,aa,*rejected).returncode==1
        assert not any(p.exists() for p in rejected)
    # A late dependency object is tampered after approval: no output.
    late=mgr/'wide-all-1.0.0'/'objects'/'part-063.cao'
    saved=late.read_bytes();late.write_bytes(saved+b'X')
    denied=[d/'wide-denied.dep',d/'wide-denied.lock',d/'wide-denied.exe']
    command('--fresh-managed',mgr,wide_ws,aa,*denied,want=1)
    assert not any(p.exists() for p in denied)
    late.write_bytes(saved)
    if not native:
        fault={'CAO_PE_ALLOC_FAIL_EXACT':str(512*56)}
        # Force allocation failure on the actual 512-descriptor growth
        # of a 257-object managed cohort, without publishing.
        large_all=package('wide-all','2.0.0',[(f'part-{i:03}',x) for i,x in enumerate(fault_chain)],effect='pure')
        large_entry=package('wide-entry','2.0.0',source_objects=[('entry',emitter(app))],deps=[('wide-all','2.0.0')],effect='pure')
        large_root=package('wide-root','2.0.0',source=stdlib,deps=[('wide-entry','2.0.0')],effect='pure')
        registry([large_root,large_entry,large_all])
        fault_ws=d/'fault.workspace';fault_ws.write_text(wide_ws.read_text().replace('1.0.0','2.0.0'),newline='\n')
        denied=run(tool,'--fresh-managed',mgr,fault_ws,aa,*denied,extra=fault)
        assert denied.returncode==1 and not denied.stdout
        assert not any((d/name).exists() for name in ('wide-denied.dep','wide-denied.lock','wide-denied.exe'))
    # Managed source archive expands the 65-object cohort in the linker.
    wide_ar=[wide_graph[0],wide_graph[1],
        package('wide-all','1.0.0',effect='pure',source_objects=[('archive',emitter(ar(*reversed(wide))))])]
    registry(wide_ar)
    ard,arl,are=d/'wide65-archive.dep',d/'wide65-archive.lock',d/'wide65-archive.exe'
    command('--fresh-managed',mgr,wide_ws,aa,ard,arl,are)
    assert run(are).returncode==89 and arl.read_bytes().endswith(frame(ar(*reversed(wide)),app))
    arrev=d/'wide65-archive-review.exe';command('--reviewed-managed',mgr,wide_ws,aa,ard,arl,arrev)
    arr=d/'wide65-archive-replay.exe';command('--replay',arl,arr)
    assert are.read_bytes()==arrev.read_bytes()==arr.read_bytes() and run(arr).returncode==89
    bad=d/'wide-tampered.lock';raw=bytearray(wl.read_bytes());raw[-1]^=1;bad.write_bytes(raw)
    failed=d/'wide-tampered.exe';command('--replay',bad,failed,want=1);assert not failed.exists()
    print('16/17/65/129 live COFF objects: actual direct/archive 63/64/112/176; 65-object mixed single-package and archive managed fresh/reviewed/replay 89; old 16-object lock upgrade 40->41; 9 invalid entry checks and 2 managed refusals',flush=True)
