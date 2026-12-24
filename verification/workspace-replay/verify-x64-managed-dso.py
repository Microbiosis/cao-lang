#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Declared object/DSO source workspaces: native lock, emit, link, run."""
import hashlib, pathlib, subprocess, sys, tempfile, os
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
    spark=assemble('spark',(R/'verification/two-object-ro/spark.S').read_bytes())
    bridge=assemble('bridge',(R/'verification/dynamic-auto/bridge.S').read_bytes())
    helper=assemble('helper',b'''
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
''')
    def dso(name,first,soname,version=False):
        p=w/(name+'.so');o=w/(name+'.o')
        if version:
            text=f'.text\n.globl old_impl\n.type old_impl,@function\nold_impl: mov ${first},%eax; ret\n.symver old_impl,choice_cao@CAO_1\n'
            ver=w/'version';ver.write_text('CAO_1 { global: choice_cao; local: *; };\n')
        else:
            text=f'.text\n.globl first_cao\n.type first_cao,@function\nfirst_cao: mov ${first},%eax; ret\n.data\n.globl external_data\n.type external_data,@object\nexternal_data: .long 3\n.size external_data,4\n'
        subprocess.run(['as','--64','-o',o],input=text.encode(),check=True)
        args=['ld','-shared','-s','-z','noseparate-code','--hash-style=sysv','-soname',soname,'-o',p,o]
        if version:args+=['--version-script',ver]
        subprocess.run(args,check=True)
        subprocess.run([sys.executable,R/'verification/dynamic-versioned/strip-sections.py',p],check=True)
        return p.read_bytes()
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
                subprocess.run([sys.executable,R/'verification/armrv-pair/emit.py',raw,src],check=True)
            else:src.write_bytes(data)
            manifest+=f'file\tfragment\t{entry}\t{h(src.read_bytes())}\n'
        (p/'fragments'/'dso-untracked.cao').write_bytes(b'ignored')
        (p/'cao.package').write_text(manifest)
        if deps:(p/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t^1.0.0\n' for x in deps))
        return f'package\t{name}\t{version}\t{folder}\n'
    app=(R/'examples/native/static-provider.cao').read_bytes()
    rows=[pack('app','1.0.0',[('app',app,False)],['obj-pack','shared-a']),
          pack('obj-pack','1.0.0',[('obj-spark',spark,True),('obj-helper',helper,True),('obj-bridge',bridge,True)]),
          pack('shared-a','1.0.0',[('dso-a',liba,True)],['shared-b']),
          pack('shared-b','1.0.0',[('dso-b',libb,True)]),
          pack('unused','1.0.0',[('dso-unused',liba,True)])]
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
    author(G1,L1,'first')
    replay(G2,L2,'second','first')
    assert tree(w/'first')==tree(w/'second')
    assert invoke('first')==bytes.fromhex('8f06ffff')
    assert (w/'first/lib/libcao_managed_a.so').read_bytes()==liba
    assert (w/'first/lib/libcao_managed_b.so').read_bytes()==libb
    cohort_text=(w/'first/cao.cohort').read_text()
    assert cohort_text.startswith('CAO-COHORT\t2\tx86-64\t3\t2\n')
    assert cohort_text.endswith('libcao_managed_a.so\n'+h(liba)+'\nlibcao_managed_b.so\n'+h(libb)+'\n')
    lock_text=(w/'first/cao.resolved').read_text()
    assert 'unused' not in lock_text
    assert [x.split('\t')[4] for x in lock_text.splitlines() if x.startswith('use\t')]==['app','obj-bridge','obj-helper','obj-spark','dso-a','dso-b']
    assert b'DSO1\n' in (w/'first/plan/build.csp').read_bytes()
    print('G1 author/G2 replay: three source objects, two source DSOs, 8f06ffff, exact bundle',flush=True)
    # Raw native equivalent; generated DSO pins must be identical.
    pair=[]
    for name,raw in [('bridge-raw',bridge),('helper-raw',helper),('spark-raw',spark)]:
        path=w/(name+'.o');path.write_bytes(raw);lock=w/(name+'.lock')
        lock.write_bytes(run(native/'cao-sha256',target,path,'--emit-object-lock',aid,digest));pair.extend([path,lock])
    run(native/'cao-bound-schedule','--native-bound-many',L1,w/'oracle',R/'examples/native/static-provider.cao',bind,abi,al,*pair,'cao_spark_provider',
        '--shared-pin',w/'first/lib/libcao_managed_a.so',h(liba),'--shared-pin',w/'first/lib/libcao_managed_b.so',h(libb))
    assert (w/'oracle').read_bytes()==(w/'first/app').read_bytes()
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
    dup=dso('duplicate',4,'libcao_managed_b.so')
    badrow=pack('shared-a','1.1.0',[('dso-a',dup,True)],['shared-b'])
    registry_rows([*base,badrow]);author(G2,L2,'duplicate',False)
    badrow=pack('shared-a','1.1.0',[(f'dso-{i}',liba,True) for i in range(8)],['shared-b'])
    registry_rows([*base,badrow]);author(G2,L2,'nine-dsos',False)
    print('Upgrade 8f06ffff -> 8e06ffff, old replay exact, raw parity; seven refusals',flush=True)
