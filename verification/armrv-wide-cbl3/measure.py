#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare unchanged near-boundary record output and actual ELF static load size."""
import argparse, hashlib, json, resource, statistics, struct, subprocess as sp, time
from pathlib import Path
root=Path(__file__).resolve().parents[2];fix=root/'verification/armrv-trio/fixtures'
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('previous',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
def h(b):return hashlib.sha256(b).hexdigest()
def elf_sizes(path):
    b=path.read_bytes();ph=struct.unpack_from('<Q',b,32)[0];sz,num=struct.unpack_from('<HH',b,54)
    rows=[struct.unpack_from('<II6Q',b,ph+i*sz) for i in range(num)]
    return {'file_bytes':len(b),'rw_static_zero_bytes':sum(x[6]-x[5] for x in rows if x[0]==1 and x[1]&2),'load_bytes':sum(x[6] for x in rows if x[0]==1)}
def cpu():
    t=resource.getrusage(resource.RUSAGE_CHILDREN);return t.ru_utime+t.ru_stime
data={}
for t,isa,tag in [('arm64','aarch64','arm'),('riscv64','riscv64','rv')]:
    q=a.qemu.resolve()/('qemu-'+isa);dist=root/f'native-toolchain/experimental/linux-{t}'
    binaries={'previous':a.previous.resolve()/f'{t}-trio','current':dist/'cao-prel-link-trio'}
    obj=(fix/f'{tag}-app-direct.o').read_bytes();src=(bytes(range(256))*256)
    packet=struct.pack('<4sIII',b'CBI3',len(src),len(abi),len(obj))+src+abi+obj
    rows={k:[] for k in binaries};hashes=set()
    for i in range(7):
        for key in ('previous','current') if i%2==0 else ('current','previous'):
            a0=cpu();w0=time.monotonic();r=sp.run([q,binaries[key],'--author-app'],input=packet,capture_output=True,env={'PATH':'/nonexistent'})
            assert r.returncode==0;rows[key].append({'qemu_host_cpu_seconds':cpu()-a0,'wall_seconds':time.monotonic()-w0});hashes.add(h(r.stdout))
    assert len(hashes)==1
    data[t]={'same_record_sha256':hashes.pop(),'source_bytes':len(src),'trials':rows,'median_host_cpu_seconds':{k:statistics.median(x['qemu_host_cpu_seconds'] for x in v) for k,v in rows.items()},'native_workspace_builder_elf':{'previous':elf_sizes(a.previous.resolve()/f'{t}-build'),'current':elf_sizes(dist/'cao-workspace-build')}}
a.receipt.write_text(json.dumps({'runtime':'matching QEMU-user; host CPU time includes emulator, not target hardware benchmark','targets':data},indent=2)+'\n')
