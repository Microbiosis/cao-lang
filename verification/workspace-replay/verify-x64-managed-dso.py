#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Declared object/DSO source workspaces: native lock, emit, link, run."""
import hashlib, pathlib, subprocess, sys, tempfile, os, struct, time
P=pathlib.Path
R=P(__file__).resolve().parents[2]
G1,G2,L1,L2=map(lambda x:P(x).resolve(),sys.argv[1:])
def h(b):return hashlib.sha256(b).hexdigest()
def run(*args,ok=True,inp=b'',lib=None):
    env={'PATH':'/nonexistent'}
    if lib is not None:env['LD_LIBRARY_PATH']=str(lib)
    r=subprocess.run(args,input=inp,capture_output=True,env=env,timeout=1200)
    if (r.returncode==0)!=ok:raise RuntimeError((args,r.returncode,r.stdout,r.stderr))
    return r.stdout
def tree(p):return {str(x.relative_to(p)):x.read_bytes() for x in p.rglob('*') if x.is_file()}
with tempfile.TemporaryDirectory(prefix='cao-managed-dso-') as temp:
    w=P(temp);reg=w/'registry';reg.mkdir()
    def assemble(name,text):
        p=w/(name+'.o');subprocess.run(['as','--64','-o',p],input=text,check=True);return p.read_bytes()
    archive_only=os.environ.get('CAO_TEST_ARCHIVE_DSO_ONLY')=='1'
    mixed=archive_only or os.environ.get('CAO_TEST_MIXED_ARCHIVE')=='1'
    large_dso=os.environ.get('CAO_TEST_DSO_SOURCE_BYTES')=='1'
    wide_object=os.environ.get('CAO_TEST_OBJECT_BYTES')=='1'
    wide_payload=os.environ.get('CAO_TEST_LOADED_PAYLOAD')=='1'
    assert not(wide_object and wide_payload)
    old_workspace=os.environ.get('CAO_TEST_OLD_WORKSPACE')
    spark=assemble('spark',(R/'verification/two-object-ro/spark.S').read_bytes())
    bridge=assemble('bridge',(R/'verification/dynamic-auto/bridge.S').read_bytes())
    helper_src=b'''
.text
.globl cao_external_bias
.type cao_external_bias,@function
cao_external_bias:
 push %rbx
 call first_cao
 mov %eax,%ebx
 mov external_data@GOTPCREL(%rip),%rax
 add (%rax),%ebx
 mov choice@GOTPCREL(%rip),%rax
 call *%rax
 add %ebx,%eax
 pop %rbx
 ret
.symver choice,choice_cao@CAO_1
'''
    narrow_copy=os.environ.get('CAO_TEST_COPY_NARROW')=='1'
    copy_imports=narrow_copy or os.environ.get('CAO_TEST_COPY_IMPORTS')=='1'
    weak_call=os.environ.get('CAO_TEST_WEAK_CALLS')=='1'
    weak_initialized=os.environ.get('CAO_TEST_WEAK_INITIALIZED')=='1'
    version_weak=weak_call or weak_initialized or os.environ.get('CAO_TEST_VERSIONED_WEAK')=='1'
    tls=os.environ.get('CAO_TEST_TLS_IMPORTS')=='1'
    interior=os.environ.get('CAO_TEST_INTERIOR_POINTERS')=='1'
    initialized=weak_initialized or interior or os.environ.get('CAO_TEST_INITIALIZED_POINTERS')=='1'
    if initialized:
        helper_src=helper_src.replace(b'mov external_data@GOTPCREL(%rip),%rax',b'mov data_ptr(%rip),%rax').replace(b'mov choice@GOTPCREL(%rip),%rax',b'mov choice_ptr(%rip),%rax')
        helper_src+=b'.data\n.p2align 3\ndata_ptr: .quad external_data\nchoice_ptr: .quad choice\n'
    if interior:helper_src=helper_src.replace(b'.quad external_data\n',b'.quad external_data+4\n')
    if tls:
        assert not initialized
        helper_src=helper_src.replace(b'mov external_data@GOTPCREL(%rip),%rax\n add (%rax),%ebx',b'mov external_data@gottpoff(%rip),%rax\n add %fs:(%rax),%ebx\n mov zero_tls@gottpoff(%rip),%rax\n add %fs:(%rax),%ebx').replace(b'mov choice@GOTPCREL(%rip),%rax\n call *%rax\n add %ebx,%eax',b'mov choice@gottpoff(%rip),%rax\n mov %fs:(%rax),%eax\n add %ebx,%eax')
    if version_weak:
        assert not tls and (not initialized or weak_initialized)
        helper_src=helper_src.replace(b' add (%rax),%ebx',b' test %rax,%rax\n jz 1f\n add (%rax),%ebx\n1:').replace(b' call *%rax\n add %ebx,%eax',b' test %rax,%rax\n jz 2f\n call *%rax\n add %eax,%ebx\n2: mov %ebx,%eax')
        helper_src+=b'.weak choice,external_data\n.type choice,@function\n.type external_data,@object\n.symver external_data,external_data@CAO_DATA_1\n'
        if weak_call:helper_src=helper_src.replace(b'call *%rax',b'call choice')
    if copy_imports:
        assert not tls and not initialized and not version_weak
        helper_src=helper_src.replace(b'mov external_data@GOTPCREL(%rip),%rax\n add (%rax),%ebx',b'mov external_data(%rip),%eax\n add %eax,%ebx').replace(b'mov choice@GOTPCREL(%rip),%rax\n call *%rax',b'mov choice(%rip),%eax')
        helper_src=helper_src.replace(b' add %eax,%ebx\n mov choice(%rip),%eax',b' add %eax,%ebx\n mov external_data@GOTPCREL(%rip),%rax\n cmp data_ptr(%rip),%rax\n jne 9f\n mov choice@GOTPCREL(%rip),%rax\n cmp choice_ptr(%rip),%rax\n jne 9f\n mov choice(%rip),%eax')
        helper_src+=b'9: mov $1000,%eax; pop %rbx; ret\n.type external_data,@object\n.type choice,@object\n.data\n.p2align 3\ndata_ptr: .quad external_data\nchoice_ptr: .quad choice\n'
    if narrow_copy:
        helper_src=helper_src.replace(b'mov external_data(%rip),%eax',b'movzbl external_data(%rip),%eax').replace(b'mov choice(%rip),%eax',b'movzwl choice(%rip),%eax')
    if wide_payload:
        # A high live code address and high GOT relocation, not a debug section.
        helper_src=helper_src.replace(b'cao_external_bias:',b'.space 2097152,0\ncao_external_bias:')
    if wide_object:helper_src+=b'\n.section .debug_cao,"" ,@progbits\n.zero 1048576\n.byte 0x5a\n'
    helper=assemble('helper',helper_src)
    if wide_object:
        assert len(helper)>1048576 and struct.unpack_from('<Q',helper,40)[0]>32768
        print(f'Large ET_REL helper {len(helper)} bytes; section headers {struct.unpack_from("<Q",helper,40)[0]}',flush=True)
    def dso(name,first,soname,version=False,wide=None,data_value=3):
        if wide is None:wide=large_dso and not version
        p=w/(name+'.so');o=w/(name+'.o')
        if version:
            text=f'.text\n.globl old_impl\n.type old_impl,@function\nold_impl: mov ${first},%eax; ret\n.symver old_impl,choice_cao@CAO_1\n'
            ver=w/'version';ver.write_text('CAO_1 { global: choice_cao; local: *; };\n')
        else:
            text=f'.text\n.globl first_cao\n.type first_cao,@function\nfirst_cao: mov ${first},%eax; ret\n.data\n.globl external_data\n.type external_data,@object\nexternal_data: .long {data_value}\n.size external_data,4\n'
        if tls:
            if version:text=f'.section .tdata,"awT",@progbits\n.globl old_impl\n.type old_impl,@tls_object\nold_impl: .long {first}\n.size old_impl,4\n.symver old_impl,choice_cao@CAO_1\n'
            else:text=text.replace('.data\n.globl external_data','.section .tdata,"awT",@progbits\n.globl external_data').replace('.type external_data,@object','.type external_data,@tls_object')+'.section .tbss,"awT",@nobits\n.globl zero_tls\n.type zero_tls,@tls_object\nzero_tls: .zero 4\n.size zero_tls,4\n'
        if interior and not version:text=text.replace('external_data: .long 3\n.size external_data,4','external_data: .long 99,3\n.size external_data,8')
        if copy_imports and version:
            text=f'.data\n.p2align 2\n.globl old_impl\n.type old_impl,@object\nold_impl: .long {first}\n.size old_impl,4\n.symver old_impl,choice_cao@CAO_1\n'
        if narrow_copy:
            if version:text=text.replace('.long ','.word ').replace('.size old_impl,4','.size old_impl,2')
            else:text=text.replace('external_data: .long 3','external_data: .byte 3').replace('.size external_data,4','.size external_data,1')
        if version_weak and not version:
            text=text.replace('external_data','old_data')+'.symver old_data,external_data@CAO_DATA_1\n'
            ver=w/'data-version'
            # Keep first_cao globally visible and unversioned (no local: * rule).
            ver.write_text('CAO_DATA_1 {};\n')
        if wide:
            assert not (version or tls or copy_imports or version_weak or initialized)
            text=text.replace('.data\n','.section .rodata,"a"\n.zero 16777216\n.byte 0x5a\n.data\n',1)
        subprocess.run(['as','--64','-o',o],input=text.encode(),check=True)
        args=['ld','-shared','-s','-z','noseparate-code','--hash-style=sysv','-soname',soname,'-o',p,o]
        if version or version_weak:args+=['--version-script',ver]
        subprocess.run(args,check=True)
        if wide:
            b=p.read_bytes()
            # Independent loader view: actual referenced storage past the old
            # size boundary, with a real file-backed dynamic metadata segment.
            symbols=[line.split() for line in subprocess.check_output(['readelf','-sDW',p],text=True).splitlines() if line.split()[-1:]==['external_data']]
            assert symbols
            va=int(symbols[0][1],16);phoff=struct.unpack_from('<Q',b,32)[0];phnum=struct.unpack_from('<H',b,56)[0]
            ph=[struct.unpack_from('<II6Q',b,phoff+56*i) for i in range(phnum)]
            offsets=[off+va-v for t,f,off,v,_,filesz,memsz,a in ph if t==1 and v<=va and va+4<=v+filesz]
            assert len(offsets)==1 and offsets[0]>0xffffff and b[offsets[0]:offsets[0]+4]==struct.pack('<I',data_value)
            assert any(t==2 and off>0xffffff for t,f,off,v,_,filesz,memsz,a in ph)
            print(f'{name}: {len(b)} DSO bytes, actual external_data file offset {offsets[0]} (value {data_value})',flush=True)
        subprocess.run([sys.executable,R/'verification/dynamic-versioned/strip-sections.py',p],check=True)
        return p.read_bytes()
    def archive(name,*objs):
        dest=w/(name+'.a');paths=[]
        for i,obj in enumerate(objs):
            path=w/(name+str(i)+'.o');path.write_bytes(obj);paths.append(path)
        subprocess.run(['ar','rcs',dest,*paths],check=True)
        return dest.read_bytes()
    unused=assemble('unused',b'.text\n.globl unused_archive_symbol\nunused_archive_symbol: mov $1,%eax; ret\n')
    arc=archive('mixed',unused,helper,bridge,*([spark] if archive_only else [])) if mixed else None
    def arc_items(data):
        return ([] if archive_only else [('obj-spark',spark,True)])+[('arc-helpers',data,True)]
    liba=dso('a',4,'libcao_managed_a.so')
    libb=dso('b',5,'libcao_managed_b.so',True)
    lic=(R/'LICENSE').read_bytes()
    def pack(name,version,items,deps=()):
        folder=name+'-'+version;p=reg/folder;(p/'fragments').mkdir(parents=True,exist_ok=True)
        (p/'LICENSE').write_bytes(lic)
        manifest=f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\n'
        for entry,data,emit in items:
            src=p/'fragments'/(entry+'.cao')
            if emit:
                raw=w/'encode';raw.write_bytes(data)
                if len(data)>=65536:
                    subprocess.run([sys.executable,R/'verification/workspace-replay/emit-zero-runs.py',raw,src],check=True)
                else:
                    subprocess.run([sys.executable,R/'verification/armrv-pair/emit.py',*(['--archive'] if entry.startswith('arc-') else []),raw,src],check=True)
            else:src.write_bytes(data)
            manifest+=f'file\tfragment\t{entry}\t{h(src.read_bytes())}\n'
        (p/'fragments'/'dso-untracked.cao').write_bytes(b'ignored')
        (p/'cao.package').write_text(manifest)
        if deps:(p/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t^1.0.0\n' for x in deps))
        return f'package\t{name}\t{version}\t{folder}\n'
    app=(R/'examples/native/static-provider.cao').read_bytes()
    rows=[pack('app','1.0.0',[('app',app,False)],['obj-pack','shared-a']),
          pack('obj-pack','1.0.0',arc_items(arc) if mixed else [('obj-spark',spark,True),('obj-helper',helper,True),('obj-bridge',bridge,True)]),
          pack('shared-a','1.0.0',[('dso-a',liba,True)],['shared-b']),
          pack('shared-b','1.0.0',[('dso-b',libb,True)]),
          pack('unused','1.0.0',[('dso-unused',libb if large_dso else liba,True)])]
    registry=reg/'cao.registry'
    def registry_rows(rows):registry.write_text('CAO-REGISTRY\t1\n'+''.join(rows))
    registry_rows(rows[::-1])
    ws=w/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t^1.0.0\nuse\tapp\tfragment\tapp\n')
    bind=R/'examples/native/static-provider.caobind';abi=R/'examples/native/provider/spark.tsv'
    native=L1/'native-toolchain/experimental/linux-x64';target=L1/'native-toolchain/linux-x64'
    aid=w/'id';digest=w/'digest';al=w/'abi.lock';digest.write_bytes(run(native/'cao-sha256',target,abi))
    run(native/'cao-abi-envelope',target,abi,aid)
    al.write_bytes(run(native/'cao-sha256',target,abi,'--emit-lock',aid))
    def author(g,l,out,ok=True):
        run(g/'cao-workspace-build','--sdk-managed-author',g,l,reg,ws,w/out,bind,abi,al,'cao_spark_provider',ok=ok)
        if not ok:assert not (w/out).exists()
    def replay(g,l,out,approved,ok=True,lock=None,cohort=None):
        run(g/'cao-workspace-build','--sdk-managed-replay',g,l,reg,ws,w/out,bind,abi,al,'cao_spark_provider',lock or w/approved/'cao.resolved',cohort or w/approved/'cao.cohort',ok=ok)
        if not ok:assert not (w/out).exists()
    def invoke(out):return run(w/out/'app',inp=b'\x01',lib=w/out/'lib')
    start=time.perf_counter()
    author(G1,L1,'first')
    if large_dso:
        print(f'Large author {time.perf_counter()-start:.3f}s; Cao source {(reg/"shared-a-1.0.0/fragments/dso-a.cao").stat().st_size} bytes',flush=True)
        if old_workspace:
            author(P(old_workspace).resolve(),L1,'old-large-refused',False)
    if old_workspace and not large_dso:
        # Same normal source fixture, alternating prior and new workspace
        # drivers; each complete output is compared rather than timing a stub.
        profiler='import resource,subprocess,sys,time; t=time.perf_counter(); subprocess.run(sys.argv[1:],env={"PATH":"/nonexistent"},check=True); print(time.perf_counter()-t,resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)'
        for iteration in range(3):
            for label,g in [('old',P(old_workspace).resolve()),('new',G1)]:
                out=w/f'profile-{label}-{iteration}'
                cmd=[g/'cao-workspace-build','--sdk-managed-author',g,L1,reg,ws,out,bind,abi,al,'cao_spark_provider']
                elapsed,rss=subprocess.check_output([sys.executable,'-c',profiler,*map(str,cmd)],text=True).split()
                assert tree(out)==tree(w/'first')
                print(f'Small {label}: {float(elapsed):.3f}s, {rss} KiB',flush=True)
    replay(G2,L2,'second','first')
    assert tree(w/'first')==tree(w/'second')
    assert invoke('first')==bytes.fromhex('8f06ffff')
    if copy_imports:
        rels=subprocess.check_output(['readelf','-rWD',w/'first/app'],text=True)
        copy=[row for row in rels.splitlines() if 'R_X86_64_COPY' in row]
        assert len(copy)==2 and any('external_data' in row for row in copy) and any('choice_cao@CAO_1' in row for row in copy)
        if narrow_copy:
            symbols=subprocess.check_output(['readelf','-sDW',w/'first/app'],text=True)
            assert any(' 1 OBJECT' in row and 'external_data' in row for row in symbols.splitlines())
            assert any(' 2 OBJECT' in row and 'choice_cao@CAO_1' in row for row in symbols.splitlines())
        print('Explicit ordinary and GNU-version COPY objects: native managed workspace',flush=True)
    if version_weak:
        symbols=subprocess.check_output(['readelf','-sDW',w/'first/app'],text=True)
        assert all(any('WEAK' in row and name in row for row in symbols.splitlines()) for name in ('external_data@CAO_DATA_1','choice_cao@CAO_1'))
        print('Explicit version weak direct call and data imports: native managed workspace' if weak_call else 'Explicit version weak function and data imports: native managed workspace',flush=True)
    if tls:
        rels=subprocess.check_output(['readelf','-rWD',w/'first/app'],text=True)
        rows_tls=[x for x in rels.splitlines() if 'R_X86_64_TPOFF64' in x]
        assert len(rows_tls)==3 and all(any(name in row for row in rows_tls) for name in ['external_data','zero_tls','choice_cao@CAO_1'])
        print('Initial-exec TLS imports: initialized, zero-fill and versioned data; native managed workspace',flush=True)
    if initialized:
        rels=subprocess.check_output(['readelf','-rWD',w/'first/app'],text=True)
        absolute=[line for line in rels.splitlines() if 'R_X86_64_64 ' in line]
        assert len(absolute)==2 and any('external_data' in x for x in absolute) and any('choice_cao@CAO_1' in x for x in absolute)
        if interior:assert any('external_data' in x and x.endswith('+ 4') for x in absolute)
        if weak_initialized:assert all(x.endswith('+ 0') for x in absolute)
        print('Initialized RW DSO pointers: data and versioned function, native managed workspace',flush=True)
    assert (w/'first/lib/libcao_managed_a.so').read_bytes()==liba
    assert (w/'first/lib/libcao_managed_b.so').read_bytes()==libb
    cohort_text=(w/'first/cao.cohort').read_text()
    assert cohort_text.startswith('CAO-COHORT\t4\tx86-64\t3\t1\t2\n' if mixed else 'CAO-COHORT\t2\tx86-64\t3\t2\n')
    assert cohort_text.endswith('libcao_managed_a.so\n'+h(liba)+'\nlibcao_managed_b.so\n'+h(libb)+'\n'+(h(arc)+'\n' if mixed else ''))
    lock_text=(w/'first/cao.resolved').read_text()
    assert 'unused' not in lock_text
    assert [x.split('\t')[4] for x in lock_text.splitlines() if x.startswith('use\t')]==((['app']+([] if archive_only else ['obj-spark'])+['arc-helpers','dso-a','dso-b']) if mixed else ['app','obj-bridge','obj-helper','obj-spark','dso-a','dso-b'])
    assert b'DSO1\n' in (w/'first/plan/build.csp').read_bytes()
    if mixed:assert b'ARC1\n' in (w/'first/plan/build.csp').read_bytes()
    print('G1 author/G2 replay: '+('archive members' if archive_only else 'explicit + archive members' if mixed else 'three source objects')+', two DSOs, exact bundle',flush=True)
    # Raw native equivalent; generated DSO pins must be identical.
    pair=[]
    for name,raw in ([('spark-raw',spark),('bridge-raw',bridge),('helper-raw',helper)] if mixed else [('bridge-raw',bridge),('helper-raw',helper),('spark-raw',spark)]):
        path=w/(name+'.o');path.write_bytes(raw);lock=w/(name+'.lock')
        lock.write_bytes(run(native/'cao-sha256',target,path,'--emit-object-lock',aid,digest));pair.extend([path,lock])
    run(native/'cao-bound-schedule','--native-bound-many',L1,w/'oracle',R/'examples/native/static-provider.cao',bind,abi,al,*pair,'cao_spark_provider',
        '--shared-pin',w/'first/lib/libcao_managed_a.so',h(liba),'--shared-pin',w/'first/lib/libcao_managed_b.so',h(libb))
    assert (w/'oracle').read_bytes()==(w/'first/app').read_bytes()
    if wide_object or wide_payload:
        run(native/'cao-bound-schedule','--native-bound-many',L1,w/'unpin-oracle',R/'examples/native/static-provider.cao',bind,abi,al,*pair,'cao_spark_provider',
            '--shared',w/'first/lib/libcao_managed_a.so','--shared',w/'first/lib/libcao_managed_b.so')
        assert (w/'unpin-oracle').read_bytes()==(w/'first/app').read_bytes()
        print('Large ET_REL with pinned and raw DSO imports: exact executable'+(' (loaded code and high GOT fixups)' if wide_payload else ''),flush=True)
    if large_dso:
        # Compare the exact old header boundary with the first rejected byte,
        # using a valid sectionless small DSO plus trailing file padding.
        # The genuine large file above separately exercises late live data.
        small=dso('boundary',4,'libcao_managed_a.so',wide=False)
        base_rows=[x for x in rows if not x.startswith('package\tshared-a\t')]
        for size in (0xffffff,0x1000000):
            raw=small+bytes(size-len(small))
            row=pack('shared-a','1.2.0',[('dso-a',raw,True)],['shared-b'])
            registry_rows([*base_rows,row])
            out='boundary-'+str(size);author(G1,L1,out)
            assert invoke(out)==bytes.fromhex('8f06ffff') and (w/out/'lib/libcao_managed_a.so').read_bytes()==raw
            assert (w/out/'app').read_bytes()==(w/'first/app').read_bytes()
            if old_workspace:
                old=P(old_workspace).resolve()
                author(old,L1,out+'-old',ok=size==0xffffff)
                if size==0xffffff:assert tree(w/out)==tree(w/(out+'-old'))
            print(f'Legacy declared DSO boundary {size} bytes: native author exact',flush=True)
        registry_rows(rows[::-1])
        # Change only a real late imported data value in the next DSO. It
        # must change runtime output and cohort digest; old replay stays exact.
        liba2=dso('a2',4,'libcao_managed_a.so',data_value=4)
        assert len(liba2)==len(liba) and liba2[:0xffffff]==liba[:0xffffff] and liba2!=liba
    else:
        liba2=dso('a2',5,'libcao_managed_a.so')
    up=pack('shared-a','1.1.0',[('dso-a',liba2,True)],['shared-b'])
    registry_rows([*rows,up])
    author(G2,L2,'new');assert invoke('new')==bytes.fromhex('8e06ffff')
    replay(G1,L1,'old','first');assert tree(w/'old')==tree(w/'first') and invoke('old')==bytes.fromhex('8f06ffff')
    replay(G1,L1,'new-replay','new');assert tree(w/'new')==tree(w/'new-replay')
    replay(G2,L2,'stale','first',False,lock=w/'new/cao.resolved')
    # Source and dependency lock tampering, wrong type and duplicate SONAME.
    src=reg/'shared-a-1.0.0/fragments/dso-a.cao';original=src.read_bytes();src.write_bytes(original+b' ')
    replay(G2,L2,'hash','first',False);src.write_bytes(original)
    bad=w/'bad';bad.write_text('\n'.join((w/'first/cao.resolved').read_text().splitlines()[:-1])+'\n')
    replay(G2,L2,'omit','first',False,lock=bad)
    cohort=w/'badcohort';cohort.write_bytes((w/'first/cao.cohort').read_bytes()[:-1])
    replay(G2,L2,'cohort','first',False,cohort=cohort)
    base=[x for x in rows if not x.startswith('package\tshared-a\t')]
    badrow=pack('shared-a','1.1.0',[('dso-a',spark,True)],['shared-b'])
    registry_rows([*base,badrow]);author(G2,L2,'wrong-type',False)
    dup=dso('duplicate',4,'libcao_managed_b.so',wide=False)
    badrow=pack('shared-a','1.1.0',[('dso-a',dup,True)],['shared-b'])
    registry_rows([*base,badrow]);author(G2,L2,'duplicate',False)
    badrow=pack('shared-a','1.1.0',[(f'dso-{i}',libb if large_dso else liba,True) for i in range(8)],['shared-b'])
    registry_rows([*base,badrow]);author(G2,L2,'nine-dsos',False)
    if large_dso:
        # A valid emitter of a >16 MiB but truncated load segment must fail
        # even though the new header check no longer imposes a small cap.
        badrow=pack('shared-a','1.1.0',[('dso-a',liba[:0x1000001],True)],['shared-b'])
        registry_rows([*base,badrow]);author(G2,L2,'large-truncated',False)
        registry_rows(rows[::-1])
        before=tree(w/'first')
        run(G2/'cao-workspace-build','--sdk-managed-author',G2,L2,reg,ws,w/'first',bind,abi,al,'cao_spark_provider',ok=False)
        assert tree(w/'first')==before
        assert (w/'new/lib/libcao_managed_a.so').read_bytes()==liba2
        record={'dso_bytes':len(liba),'dso_sha256':h(liba),'upgraded_dso_sha256':h(liba2),'app_sha256':h((w/'first/app').read_bytes()),'lock_bytes':len((w/'first/cao.resolved').read_bytes()),'cohort_bytes':len((w/'first/cao.cohort').read_bytes()),'cohort_sha256':h((w/'first/cao.cohort').read_bytes()),'original_stdout':'8f06ffff','upgrade_stdout':'8e06ffff','mixed_archive':mixed,'source_bytes':len(original),'refusals':9,'prior_boundary_checked':bool(old_workspace)}
        import json
        print(json.dumps(record),flush=True)
    print('Upgrade 8f06ffff -> 8e06ffff, old replay exact, raw parity; seven refusals'+(' plus truncated large DSO and collision' if large_dso else ''),flush=True)
    if mixed:
        # Archive definitions remain authoritative; absent strong references are
        # resolved only by the pinned DSO linker. Mutate only an unused member.
        unused2=assemble('unused2',b'.text\n.globl unused_archive_symbol\nunused_archive_symbol: mov $2,%eax; ret\n')
        arc2=archive('unused-changed',unused2,helper,bridge,*([spark] if archive_only else []))
        row=pack('obj-pack','1.1.0',arc_items(arc2))
        registry_rows([*rows,row])
        author(G2,L2,'archive-new')
        assert (w/'archive-new/app').read_bytes()==(w/'first/app').read_bytes()
        assert (w/'archive-new/cao.cohort').read_text().endswith(h(arc2)+'\n')
        replay(G2,L2,'arc-stale','first',False,lock=w/'archive-new/cao.resolved')
        replay(G1,L1,'arc-old','first');assert tree(w/'arc-old')==tree(w/'first')
        missing=assemble('missing-dso',helper_src.replace(b'call first_cao',b'call non_existent_cao'))
        row=pack('obj-pack','1.2.0',arc_items(archive('missing',missing,bridge,*([spark] if archive_only else []))))
        registry_rows([*rows,row]);author(G2,L2,'missing-dynamic',False)
        row=pack('obj-pack','1.3.0',arc_items(archive('ambiguous',helper,bridge,bridge,*([spark] if archive_only else []))))
        registry_rows([*rows,row]);author(G2,L2,'ambiguous-static',False)
        print('Mixed: unused-member hash pin, unchanged image, old replay, unresolved DSO and duplicate archive rejection',flush=True)
