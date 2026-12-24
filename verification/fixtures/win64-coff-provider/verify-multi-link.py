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
