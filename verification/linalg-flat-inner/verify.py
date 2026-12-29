#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent all-shape Frobenius oracle on emitted Cao objects."""
import argparse, hashlib, json, subprocess as sp, sys, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent;repo=here.parents[1]
win=repo/'verification/fixtures/win64-coff-provider'
sys.path.insert(0,str(win))
from linalg_coff import frame
p=argparse.ArgumentParser()
p.add_argument('pair',type=Path);p.add_argument('qemu',type=Path)
p.add_argument('--clang',required=True);p.add_argument('--ld',required=True)
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();assert __debug__
count=3*8*8*16*9
env={'PATH':'/nonexistent'}
def run(cmd,data=b'',rc=0):
    r=sp.run(cmd,input=data,capture_output=True,env=env,timeout=300)
    assert r.returncode==rc,(cmd,r.returncode,r.stderr[:300],r.stdout[:100])
    return r.stdout
def sha(b):return hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory(prefix='cao-linalg-flat-inner-') as tmp:
    d=Path(tmp);harness=d/'pe-runner'
    sp.run(['cc','-O2','-fPIE','-pie',win/'pe-abi-harness.c','-o',harness],check=True)
    results={}
    for target,source,runner,triple,extra in (
        ('linux-x64','linux-x64/linalg/fragments/obj-linalg.cao',[],'x86_64-linux-gnu',['-mno-red-zone']),
        ('linux-arm64','armrv/linux-arm64-linalg/fragments/obj-linalg.cao',[a.qemu.resolve()/'qemu-aarch64'],'aarch64-linux-gnu',[]),
        ('linux-riscv64','armrv/linux-riscv64-linalg/fragments/obj-linalg.cao',[a.qemu.resolve()/'qemu-riscv64'],'riscv64-linux-gnu',['-march=rv64im','-mabi=lp64','-mno-relax']),
        ('win64','win64/linalg/objects/linalg.cao',[harness],'x86_64-w64-windows-gnu',['-mno-sse','-mno-sse2'])):
        objects=[]
        for gen in ('g1','g2'):
            dst=d/(target+gen)
            run([a.pair.resolve()/gen,target,repo/'stdlib/native'/source,dst])
            objects.append(run([*runner,dst]))
        assert objects[0]==objects[1]
        library=d/(target+'-lib.o');library.write_bytes(objects[0])
        check=d/(target+'-check.o')
        flags=['-Oz','-fno-unroll-loops','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables','-fno-jump-tables','-fno-pic','-fno-addrsig']
        sp.run([a.clang,'--target='+triple,*flags,*extra,'-c',here/'check.c','-o',check],check=True)
        image=d/(target+'-test')
        if target=='win64':
            app=check.read_bytes() # native COFF builder supports real local and repeated-call relocations
            image.write_bytes(run([harness,repo/'native-toolchain/experimental/win64/cao-coff-build.exe'],data=frame(app,objects[0])))
        else:
            sp.run([a.ld,'-static','-o',image,check,library],check=True)
        run([*runner,image])
        results[target]={'object_sha256':sha(objects[0]),'dual_generation_identical':True,'types':['u8','u16','i16'],'matrix_shapes':64,'patterns_per_shape':16,'modes':['exact capacity','insufficient capacity','input/output alias','partial alias','null output','truncated','wrong type','invalid shape','null input'],'method_comparisons':count,'atomic_error_and_capacity_canary':True,'path_empty':True,'link_test':'native COFF builder' if target=='win64' else 'independent ELF developer linker'}
        print(target,count,'comparisons passed',flush=True)
    a.receipt.write_text(json.dumps({'schema':'cao-linalg-flat-inner-exhaustive-v1','targets':results,'comparisons':sum(x['method_comparisons'] for x in results.values()),'runtime':'Linux x64 native; ARM64/RISC-V64 QEMU; Windows Linux Win64 ABI'},indent=2)+'\n')
