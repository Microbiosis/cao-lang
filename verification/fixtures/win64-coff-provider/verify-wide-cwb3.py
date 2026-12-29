#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Prove dynamic CWB3 snapshot capacities beyond former 1 MiB and 4 MiB quotas.
Linux maps Win64 PE/ABI fixtures; real Windows is tested only on Windows.
"""
import hashlib, json, os, struct, subprocess as sp, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent; repo=here.parents[2]
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve()
dist=sdk/'native-toolchain/experimental/win64'; native=os.name=='nt'
env={'PATH':''}; cap=1024*1024
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
sha=lambda b:hashlib.sha256(b).hexdigest()
base=(here/'stdlib-small.cao').read_bytes().replace(b'\r\n',b'\n'); obj=(here/'provider-multi-ro.obj').read_bytes()
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
with tempfile.TemporaryDirectory(prefix='wide CWB3 ') as tmp:
    d=Path(tmp).resolve(); runner=[]
    if not native:
        h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
    author=dist/'cao-coff-lock-author.exe'; linker=dist/'cao-coff-build-stdlib.exe'; filebuild=dist/'cao-coff-workspace.exe'; unified=dist/'cao-workspace-build.exe'
    caolib=repo/('win64/caolib.exe' if native else 'linux-x64/caolib'); extra=[] if native else ['--runner',h]
    def run(exe,*args,data=b'',code=0,win=True):
        cmd=[*(runner if win else []),exe,*args]
        if native and win:
            with tempfile.TemporaryFile() as f:
                f.write(data);f.seek(0);p=sp.run(cmd,stdin=f,capture_output=True,env=env,timeout=90)
        else:p=sp.run(cmd,input=data,capture_output=True,env=env,timeout=90)
        assert p.returncode==code if code is not None else p.returncode!=0,(exe,args,p.returncode,p.stderr[:500]);return p.stdout
    def request(src):return b'CWA1'+struct.pack('<II',len(src),len(abi))+src+abi+obj
    def frame(src):return run(author,data=request(src))
    short=frame(base); overhead=len(short)-len(base); expected=run(linker,data=short)
    abi_path=d/'provider.abi';abi_path.write_bytes(abi);obj_path=d/'provider.obj';obj_path.write_bytes(obj)
    reg=d/'registry';pkg=reg/'app';frags=pkg/'fragments';frags.mkdir(parents=True);lic=(repo/'LICENSE').read_bytes();(pkg/'LICENSE').write_bytes(lic)
    (reg/'cao.registry').write_bytes(b'CAO-REGISTRY\t1\npackage\tapplication\t1.0.0\tapp\n');workspace=d/'app.workspace';workspace.write_bytes(b'CAO-WORKSPACE\t1\nrequire\tapplication\t1.0.0\nuse\tapplication\tfragment\tsetup\nuse\tapplication\tfragment\tcall\n')
    def setup(src):
        parts=src.splitlines(keepends=True);items=(b''.join(parts[:-1]),parts[-1]);manifest=f'CAO-PACKAGE\t1\npackage\tapplication\t1.0.0\nlicense\t{sha(lic)}\n'
        for name,raw in zip(('setup','call'),items):
            (frags/(name+'.cao')).write_bytes(raw);manifest+=f'file\tfragment\t{name}\t{sha(raw)}\n'
        (pkg/'cao.package').write_bytes(manifest.encode())
    # Real additive instructions, neutral modulo 256, rather than padding-only.
    neutral=('草·草艹'*128).encode(); sizes=[4096,4097,100_000,cap-overhead,cap+1-overhead,5*1024*1024+1,16*1024*1024+1];receipt=[]
    for k,size in enumerate(sizes):
        n=size-len(base)-1;src=neutral*(n//len(neutral))+b' '*(n%len(neutral))+b'\n'+base;assert len(src)==size
        p=d/f'{k}.cao';p.write_bytes(src);lock=d/f'{k}.cwb3';exe=d/f'{k}.exe';raw=frame(src);assert len(raw)==size+overhead and raw[24:24+size]==src
        assert run(linker,data=raw)==expected
        run(filebuild,'--fresh',p,abi_path,obj_path,lock,exe);assert lock.read_bytes()==raw and exe.read_bytes()==expected;run(exe,code=32)
        for mode in ('reviewed','replay'):
            output=d/f'{k}-{mode}.exe';args=(p,abi_path,obj_path,lock,output) if mode=='reviewed' else (lock,output)
            run(filebuild,'--'+mode,*args);assert output.read_bytes()==expected;run(output,code=32)
        setup(src);dep=d/f'{k}.deps';prov=d/f'{k}-unified.cwb3';u=d/f'{k}-unified.exe';run(unified,'--fresh',reg,workspace,abi_path,obj_path,dep,prov,u);assert prov.read_bytes()==raw and u.read_bytes()==expected;run(u,code=32)
        rev=d/f'{k}-unified-reviewed.exe';run(unified,'--reviewed',reg,workspace,abi_path,obj_path,dep,prov,rev);assert rev.read_bytes()==expected
        oracle=d/f'{k}-oracle.deps';run(caolib,'deps-lock',reg,workspace,oracle,win=False);assert oracle.read_bytes()==dep.read_bytes()
        for mode in ('author','locked'):
            app=d/f'{k}-caolib-{mode}.exe';args=(abi_path,obj_path) if mode=='author' else (lock,)
            run(caolib,'deps-exe',reg,workspace,dep,sdk,app,'--win64-'+mode,*args,*extra,win=False);assert app.read_bytes()==expected;run(app,code=32)
        receipt.append({'source_bytes':size,'frame_bytes':len(raw),'source_sha256':sha(src),'frame_sha256':sha(raw),'application_sha256':sha(expected),'exit':32,'neutral_token_pairs':(n//len(neutral))*128,'paths':9});print(receipt[-1],flush=True)
    # Corrupt declarations, oversized COFF, truncation, stale source or lock.
    for bad in (raw[:-1],raw+b'\0',raw[:4]+struct.pack('<I',0xffffffff)+raw[8:],raw[:30]+bytes([raw[30]^1])+raw[31:]):
        assert not run(linker,data=bad,code=1)
    for bad in (b'CWA1'+struct.pack('<II',0xffffffff,len(abi))+base+abi+obj,
                b'CWA1'+struct.pack('<II',len(base),len(abi))+base+abi+obj+b' '*1048576):
        assert not run(author,data=bad,code=1)
    badsrc=d/'bad.cao';badsrc.write_bytes(b'x'+src[1:]);badlock=d/'bad.cwb3';badapp=d/'bad.exe';run(filebuild,'--fresh',badsrc,abi_path,obj_path,badlock,badapp,code=1);assert not badlock.exists() and not badapp.exists()
    badsrc.write_bytes(b' '+src);run(filebuild,'--reviewed',badsrc,abi_path,obj_path,lock,badapp,code=1);assert not badapp.exists()
    setup(b' '+src);large_dep=d/'large.deps';run(caolib,'deps-lock',reg,workspace,large_dep,win=False)
    run(unified,'--reviewed',reg,workspace,abi_path,obj_path,large_dep,lock,badapp,code=1);assert not badapp.exists()
    run(caolib,'deps-exe',reg,workspace,large_dep,sdk,badapp,'--win64-locked',lock,*extra,code=None,win=False);assert not badapp.exists()
    # A sparse file just beyond the U32 packet representation must fail
    # at fstat before reading or allocating the 4 GiB logical length.
    sparse_refused=False
    if not native:
        sparse=d/'u32-overflow.cwb3'
        with sparse.open('wb') as stream:stream.truncate(0x100000000)
        over=sp.run([caolib,'deps-exe',reg,workspace,large_dep,sdk,badapp,'--win64-locked',sparse,*extra],env=env,capture_output=True,timeout=30)
        assert over.returncode!=0 and b'PayloadSizeOverflow' in over.stderr and not badapp.exists(),over.stderr
        sparse_refused=True;sparse.unlink()
    # Simulate an actual VirtualAlloc refusal, not a fixed application quota.
    failures=0
    if not native:
        env_fail={**env,'CAO_PE_ALLOC_FAIL_ABOVE':str(2*1024*1024)}
        for exe,args,data in ((author,(),request(src)),(linker,(),raw),
                             (filebuild,('--fresh',p,abi_path,obj_path,badlock,badapp),b''),
                             (filebuild,('--replay',lock,badapp),b'')):
            proc=sp.run([*runner,exe,*args],input=data,env=env_fail,capture_output=True,timeout=90)
            assert proc.returncode==1 and not proc.stdout and not badlock.exists() and not badapp.exists(),(exe,proc.returncode)
            failures+=1
    # Managed multi-object path uses the exact CMX1 cohort as the direct author.
    managed_src=neutral*4096+b'\n'+base;setup(managed_src);objects=pkg/'objects';objects.mkdir()
    common=here/'common-objects';items=[];manifest=(pkg/'cao.package').read_bytes()
    for name in ('app','large','small'):
        co=(common/(name+'.obj')).read_bytes();items.append(co);(objects/(name+'.obj')).write_bytes(co)
        manifest+=f'file\tobject\t{name}\t{sha(co)}\n'.encode()
    (pkg/'cao.package').write_bytes(manifest)
    packet=b'CMX1'+struct.pack('<I',len(items))+b''.join(struct.pack('<I',len(x))+x for x in items)
    cwa=b'CWA1'+struct.pack('<II',len(managed_src),len(abi))+managed_src+abi+packet
    mg_frame=run(author,data=cwa);mg_expected=run(linker,data=mg_frame)
    mg_dep=d/'managed.dep';mg_lock=d/'managed.cwb3';mg_app=d/'managed.exe'
    run(unified,'--fresh-managed',reg,workspace,abi_path,mg_dep,mg_lock,mg_app);assert mg_lock.read_bytes()==mg_frame and mg_app.read_bytes()==mg_expected;run(mg_app,code=46)
    mg_review=d/'managed-reviewed.exe';run(unified,'--reviewed-managed',reg,workspace,abi_path,mg_dep,mg_lock,mg_review);assert mg_review.read_bytes()==mg_expected;run(mg_review,code=46)
    print(json.dumps({'native_windows_os_acceptance':native,'former_aggregate_frame_quota':cap,'packet_count_limit':0xffffffff,'overhead':overhead,'cases':receipt,'managed_cohort':{'source_bytes':len(managed_src),'frame_bytes':len(mg_frame),'objects':len(items),'exit':46,'reviewed_exact':True,'application_sha256':sha(mg_expected)},'negative_count':10,'allocation_failure_injections':failures,'sparse_u32_overflow_refused_before_read':sparse_refused},ensure_ascii=False),flush=True)
