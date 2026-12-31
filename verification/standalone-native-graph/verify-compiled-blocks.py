#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent Cao compiler reconstruction of changed tool source blocks."""
import argparse,hashlib,json,runpy,subprocess,tempfile,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('qemu',type=Path)
p.add_argument('suite',type=Path)
p.add_argument('receipt',type=Path)
p.add_argument('--jobs',type=int,default=6)
p.add_argument('--block-size',type=int,default=4096)
p.add_argument('--cross-compiler',type=Path,help='optional actual x64 Cao compiler, emitting matching target executables')
p.add_argument('--tool',action='append',choices=('workspace-replay','workspace-range','workspace-build','workspace-sdk','package-pack'),help='select changed tool(s); default replay, range and build')
p.add_argument('--prefix-only',action='store_true',help='compile only the first source block; do not claim a full image')
a=p.parse_args()
assert __debug__ and 1<=a.block_size<=8192
root=Path(__file__).resolve().parents[2]
split=runpy.run_path(str(root/'verification/armrv-prel-lock/replay-native.py'))['split']
env={'PATH':'/nonexistent'}
def h(b):return hashlib.sha256(b).hexdigest()
jobs=[];tools={}
for t,isa in (('arm64','aarch64'),('riscv64','riscv64')):
    q=a.qemu.resolve()/f'qemu-{isa}';sdk=a.suite.resolve()/t/'g2'
    for k in (a.tool or ('workspace-replay','workspace-range','workspace-build')):
        src=root/f'source/runtime/linux-{t}-{k}.cao'
        parts=list(split(src.read_text(),limit=a.block_size))
        if a.prefix_only:parts=parts[:1]
        compiler=a.cross_compiler.resolve() if a.cross_compiler else sdk/'compiler'
        tools[t,k]={'source_sha256':h(src.read_bytes()),'compiler_sha256':h(compiler.read_bytes()),'parts':len(parts)}
        for i,(code,expected) in enumerate(parts):
            jobs.append((t,k,i,q,compiler,code,expected))
def rebuild(job):
    t,k,i,q,c,code,expected=job
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='cao-compiler-block-') as tmp:
        d=Path(tmp);src=d/'emit.cao';out=d/'emit';src.write_text(code)
        subprocess.run([c,f"linux-{t}",src,out] if a.cross_compiler else [q,c,src,out],env=env,check=True,timeout=900)
        data=subprocess.check_output([q,out],env=env,timeout=60)
    assert data==expected,(t,k,i)
    print(t,k,i,len(data),round(time.monotonic()-start,2),flush=True)
    return t,k,i,data
with ThreadPoolExecutor(a.jobs) as pool:
    done=list(pool.map(rebuild,jobs))
results={}
for (t,k),record in tools.items():
    parts=[(i,data) for tt,kk,i,data in done if (tt,kk)==(t,k)]
    assert [i for i,_ in parts]==list(range(record['parts']))
    full=b''.join(v for _,v in parts)
    path=a.suite.resolve()/t/'g2'/f'cao-{k}'
    ref=root/f'native-toolchain/experimental/linux-{t}'/f'cao-{k}'
    assert path.read_bytes()==ref.read_bytes(),(t,k)
    assert (path.read_bytes().startswith(full) if a.prefix_only else full==path.read_bytes()),(t,k)
    record.update(bytes=len(full),sha256=h(full),block_sha256=[h(v) for _,v in parts])
    results[f'{t}-{k.removeprefix("workspace-") if not a.tool else k}']=record
a.receipt.write_text(json.dumps({'block_output_bytes':a.block_size,'compile_execution':'x64-cross' if a.cross_compiler else 'matching-qemu-user','output_execution':'qemu-user','complete_images':not a.prefix_only,'child_path':'/nonexistent','products':results},indent=2)+'\n')
print('Cao compiler comparison passed',len(jobs),'blocks; complete images:',not a.prefix_only,flush=True)
