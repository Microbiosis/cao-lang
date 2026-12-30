#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Measure identical fully locked archive inputs with old/new target linkers."""
import argparse, hashlib,json,os,statistics,struct,subprocess as sp,sys,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'verification/armrv-wide-object'))
from fixtures import archive,pack,members
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--clang',type=Path);a=p.parse_args();assert __debug__
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n';fix=root/'verification/armrv-trio/fixtures';h=lambda b:hashlib.sha256(b).hexdigest()
rows=[]
for t,isa,tag,m in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]:
    q=a.qemu.resolve()/('qemu-'+isa);old=a.baseline.resolve()/f'{t}-trio';new=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio'
    app=(fix/f'{tag}-app-direct.o').read_bytes();std=(fix/f'{tag}-stdlib.o').read_bytes();provider,helper,leaf=members((fix/f'{tag}-provider-bundle-3.cmr').read_bytes())
    dead=helper.replace(b'helper1\0',b'unused1\0').replace(b'helper2\0',b'missing\0')
    def frame(role,obj):
        parts=b'archive-benchmark',abi,obj
        return struct.pack('<4sIIIII',b'CBL3',m,role,*map(len,parts))+b''.join(h(x).encode() for x in parts)+b''.join(parts)
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        profiles=[('one-export',dead,16),('one-export',dead,64),('one-export',dead,257),('one-export',dead,1024)]
        if a.clang:
            asm=d/'many.S';obj=d/'many.o'
            lines=[] if t=='arm64' else ['.option norelax','.option norvc']
            lines+=['.text','.p2align 2']
            # Reverse order and varying key lengths stress the sorted name
            # cache with validated real function extents, no undefined imports.
            for i in reversed(range(128)):
                name=f'dead_{i}'
                lines += [f'.globl {name}',f'.type {name},%function',name+':','ret',f'.size {name},.-{name}']
            asm.write_text('\n'.join(lines)+'\n')
            flags=[] if t=='arm64' else ['-march=rv64im','-mabi=lp64']
            sp.run([a.clang,f'--target={isa}-linux-gnu',*flags,'-c',asm,'-o',obj],check=True)
            profiles.append(('128-exports',obj.read_bytes(),64))
        for profile,unused,n in profiles:
            raw=pack([provider,archive([leaf]+[unused]*(n-2)+[helper])]);data=frame(1,app)+frame(2,std)+frame(3,raw)
            inp=d/'input';inp.write_bytes(data);output=d/'image';samples={'old':[],'new':[]};images=set()
            for g in range(5):
                for label,exe in ((('old',old),('new',new)) if g%2==0 else (('new',new),('old',old))):
                    if label=='old' and n>64:continue
                    with inp.open('rb') as stream,output.open('wb') as dst:
                        child=sp.Popen([q,exe],stdin=stream,stdout=dst,stderr=sp.DEVNULL,env={'PATH':'/nonexistent'})
                        _,status,usage=os.wait4(child.pid,0);child.returncode=os.waitstatus_to_exitcode(status)
                    assert child.returncode==0,(t,n,label,child.returncode)
                    samples[label].append({'host_cpu_s':usage.ru_utime+usage.ru_stime,'peak_rss_kib':usage.ru_maxrss});images.add(h(output.read_bytes()))
            assert len(images)==1
            def med(k):return {field:statistics.median(x[field] for x in samples[k]) for field in ('host_cpu_s','peak_rss_kib')} if samples[k] else None
            row={'target':t,'archive_members':n,'profile':profile,'locked_input_bytes':len(data),'image_sha256':images.pop(),'samples':samples,'old_median':med('old'),'new_median':med('new')}
            rows.append(row);print(t,profile,n,row['old_median'],row['new_median'],flush=True)
a.receipt.write_text(json.dumps({'schema':'cao-armrv-archive-index-bench-v1','clock':'host QEMU process CPU time; peak RSS includes emulator; 5 alternating samples; wait4 rusage','rows':rows},indent=2)+'\n')
