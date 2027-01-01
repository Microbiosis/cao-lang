#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Use independent oracle and actual emitted objects on all four ABIs."""
import argparse, hashlib, json, os, struct, subprocess as sp, sys, tempfile
from pathlib import Path
from oracle import rows
here=Path(__file__).resolve().parent;repo=here.parents[1]
sys.path.insert(0,str(repo/'verification/fixtures/win64-coff-provider'))
from linalg_coff import frame,obj
p=argparse.ArgumentParser()
p.add_argument('objects',type=Path,help='directory containing x64-1.obj etc emitted by native compiler')
p.add_argument('qemu',type=Path)
p.add_argument('--clang',required=True);p.add_argument('--ld',required=True)
p.add_argument('--receipt',type=Path,required=True)
p.add_argument('--target',choices=('x64','arm64','riscv64','win64'),action='append',help='optional subset of targets')
a=p.parse_args();assert __debug__
records=list(rows());assert len(records)==2886
env={'PATH':'/nonexistent'}
result={}
def run(cmd,data=b''):
    r=sp.run(cmd,input=data,capture_output=True,env=env,timeout=300)
    assert r.returncode==0,(cmd,r.returncode,r.stderr[:500])
    return r.stdout
with tempfile.TemporaryDirectory(prefix='cao-wide-det-') as tmp:
    d=Path(tmp);harness=d/'pe'
    sp.run(['cc','-O2','-fPIE','-pie',repo/'verification/fixtures/win64-coff-provider/pe-abi-harness.c','-o',harness],check=True)
    for target,triple,runner,extra in (
        ('x64','x86_64-linux-gnu',[],['-mno-red-zone']),
        ('arm64','aarch64-linux-gnu',[a.qemu.resolve()/'qemu-aarch64'],[]),
        ('riscv64','riscv64-linux-gnu',[a.qemu.resolve()/'qemu-riscv64'],['-march=rv64im','-mabi=lp64','-mno-relax']),
        ('win64','x86_64-pc-windows-msvc',[harness],['-mno-sse','-mno-sse2'])):
        if a.target and target not in a.target:continue
        library=a.objects.resolve()/(target+'-1.obj')
        assert library.read_bytes()==(a.objects.resolve()/(target+'-2.obj')).read_bytes()
        check=d/(target+'-check.o')
        flags=['-Oz','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables','-fno-jump-tables','-fno-pic','-fno-addrsig']
        sp.run([a.clang,'--target='+triple,*flags,*extra,'-c',here/'check.c','-o',check],check=True)
        chunks=0
        for j in range(0,len(records),128):
            table=b''.join(struct.pack('<II',len(req),status)+req+out.ljust(9,b'\0') for _,_,req,status,out in records[j:j+128])+b'\xff'*4
            img=d/(target+'-app')
            if target=='win64':
                vectors=obj(b'.rdata',table,[(b'test_vectors',0,1,0)])
                img.write_bytes(run([harness,repo/'native-toolchain/experimental/win64/cao-coff-build.exe'],frame(check.read_bytes(),library.read_bytes(),vectors)))
            else:
                asm=d/'vectors.S';data=d/'vectors.bin';vec=d/'vectors.o';data.write_bytes(table)
                asm.write_text('.section .rodata\n.globl test_vectors\ntest_vectors:\n.incbin "'+str(data)+'"\n')
                sp.run([a.clang,'--target='+triple,*extra,'-c',asm,'-o',vec],check=True)
                sp.run([a.ld,'-static','-o',img,check,library,vec],check=True)
            run([*runner,img]);chunks+=1
        result[target]={'object_sha256':hashlib.sha256(library.read_bytes()).hexdigest(),'input_records':len(records),'comparison_count':9*len(records),'chunks':chunks,'atomic_and_alias':True,'i64_boundary':True}
        print(target,result[target],flush=True)
a.receipt.write_text(json.dumps({'method':38,'algorithm':'independent pivoted Bareiss','positive_records':sum(x[3]==0 for x in records),'overflow_records':sum(x[3]==6 for x in records),'targets':result,'comparisons':sum(x['comparison_count'] for x in result.values())},indent=2)+'\n')
