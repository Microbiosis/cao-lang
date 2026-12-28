#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Supplemental all-u16/eight comparison-boundary oracle against the exact two-generation Cao objects.

ELF test-only executables use independent developer assembler/linker; PE uses
the actual native COFF builder and Linux Win64 ABI runner. The normal managed
SDK tests separately verify the production native link and workspace paths.
"""
import argparse, hashlib, json, os, subprocess as sp, sys, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent;repo=here.parents[1]
win=repo/'verification/fixtures/win64-coff-provider'
sys.path.insert(0,str(win))
from linalg_coff import frame,normalize
p=argparse.ArgumentParser()
p.add_argument('pair',type=Path);p.add_argument('qemu',type=Path)
p.add_argument('--llvm-mc',required=True)
p.add_argument('--arm-ld',required=True);p.add_argument('--rv-ld',required=True)
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();assert __debug__
env={'PATH':'/nonexistent'}
def run(cmd,data=b'',rc=0):
    r=sp.run(cmd,input=data,capture_output=True,env=env,timeout=300)
    assert r.returncode==rc,(cmd,r.returncode,r.stderr[:300],r.stdout[:100])
    return r.stdout
def sha(b):return hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory(prefix='cao-minmax-all-') as tmp:
    d=Path(tmp);harness=d/'pe-runner'
    sp.run(['cc','-O2','-fPIE','-pie',win/'pe-abi-harness.c','-o',harness],check=True)
    targets={}
    for target,source,runner,triple,ld in (
        ('linux-x64','linux-x64/number/fragments/obj-number.cao',[],'x86_64-linux-gnu','ld'),
        ('linux-arm64','armrv/linux-arm64/fragments/obj-number.cao',[a.qemu.resolve()/'qemu-aarch64'],'aarch64-linux-gnu',a.arm_ld),
        ('linux-riscv64','armrv/linux-riscv64/fragments/obj-number.cao',[a.qemu.resolve()/'qemu-riscv64'],'riscv64-linux-gnu',a.rv_ld),
        ('win64','win64/number/objects/number.cao',[harness],'x86_64-pc-windows-msvc',None)):
        products=[]
        for gen in ('g1','g2'):
            dst=d/(target+gen)
            run([a.pair.resolve()/gen,target,repo/'stdlib/native'/source,dst])
            products.append(run([*runner,dst]))
        assert products[0]==products[1]
        library=d/(target+'-number.o');library.write_bytes(products[0])
        source_file=here/('check-'+target.removeprefix('linux-')+'.S' if target.startswith('linux-') else 'check-x64.S')
        preprocessed=sp.check_output(['cc','-E','-P','-x','assembler-with-cpp',*(['-DWIN64'] if target=='win64' else []),source_file])
        app=d/(target+'-check.o')
        extra=['-mattr=+m,-c,-relax'] if target=='linux-riscv64' else []
        sp.run([a.llvm_mc,'-triple='+triple,*extra,'-filetype=obj','-o',app],input=preprocessed,check=True)
        image=d/(target+'-check')
        if target=='win64':
            fixture=normalize(app.read_bytes(),b'cao_pfn',(b'cao_number_umin',b'cao_number_umax',b'cao_number_smin',b'cao_number_smax'))
            image.write_bytes(run([harness,repo/'native-toolchain/experimental/win64/cao-coff-build.exe'],data=frame(fixture,products[0])))
        else:
            sp.run([ld,'-static','-o',image,app,library],check=True)
        run([*runner,image])
        targets[target]={'object_sha256':sha(products[0]),'dual_generation_identical':True,'u16_inputs':65536,'rhs_boundary_classes':8,'method_comparisons':2097152,'high_input_bits_ignored':True,'signed_rank_xor_0x8000':True,'path_empty':True,'link_test':'native COFF builder' if target=='win64' else 'independent ELF developer linker'}
        print(target,'2097152 comparisons passed',flush=True)
    result={'schema':'cao-number-minmax-exhaustive-v1','targets':targets,'comparisons':sum(x['method_comparisons'] for x in targets.values()),'runtime':'Linux x64 native; ARM64/RISC-V64 QEMU; Windows Linux Win64 ABI'}
    a.receipt.write_text(json.dumps(result,indent=2)+'\n')
