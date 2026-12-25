#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native AArch64 adjacent ADRP/ADD local and external named data references."""
import argparse, hashlib, os, struct, subprocess, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--target',choices=('arm64','riscv64'),default='arm64')
parser.add_argument('--memory-address',action='store_true')
args=parser.parse_args();target=args.target
arm=target=='arm64'
tag,isa,machine=('arm','aarch64',183) if arm else ('rv','riscv64',243)
q=Path(os.environ['QEMU_BIN_DIR'])/('qemu-'+isa)
tool=Path(os.environ.get('PAGE_ADDRESS_TOOL',str(root/f'native-toolchain/experimental/linux-{target}/cao-prel-link-trio')))
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
roles=['app','stdlib','provider']
fixture='memory-address' if args.memory_address else 'page-address'
parts=[((here/'fixtures'/f'{tag}-{k}-{fixture}-object.cao').read_bytes(),abi,(here/'fixtures'/f'{tag}-{k}-{fixture}.o').read_bytes()) for k in roles]
def run(exe, data, *args):
    r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
    return r.returncode,r.stdout
def lock(i,p):return struct.pack('<4sIIIII',b'CBL3',machine,i+1,*map(len,p))+b''.join(hashlib.sha256(x).hexdigest().encode() for x in p)+b''.join(p)
def author(i,p):
    result=lock(i,p)
    assert run(tool,struct.pack('<4sIII',b'CBI3',*map(len,p))+b''.join(p),'--author-'+roles[i])==(0,result)
    return result
def sec(data,name):
    sh=struct.unpack_from('<Q',data,40)[0];n,st=struct.unpack_from('<HH',data,60)
    hs=[struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i) for i in range(n)]
    ns=data[hs[st][4]:hs[st][4]+hs[st][5]]
    return next(h for h in hs if ns[h[0]:].split(b'\0')[0].decode()==name)
def mutate(data,items):
    out=bytearray(data)
    for at,fmt,val in items:struct.pack_into('<'+fmt,out,at,val)
    return bytes(out)
records=[author(i,p) for i,p in enumerate(parts)]
a,s,p=[x[2] for x in parts]
changed=mutate(p,[(sec(p,'.rodata')[4],'I',24)])
next_record=author(2,parts[2][:2]+(changed,))
with tempfile.TemporaryDirectory() as d:
    exe=Path(d)/'app'
    for rec,bias in [(b''.join(records),59),(b''.join(records[:2])+next_record,60),(b''.join(records),59)]:
        rc,img=run(tool,rec);assert rc==0
        assert run(tool,rec)==(0,img)
        exe.write_bytes(img);exe.chmod(0o700)
        for x,y in [(0,0),(9,10),(255,1),(1000,1000),(65500,5)]:
            assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535))
        assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
        assert run(exe,b'')==(1,b'')
r=sec(a,'.rela.text.app_data')[4];code=sec(a,'.text.app_data')[4]
bad=[
    [(r+32,'I',261)], # low relocation kind
    [(r+24,'Q',8 if arm else sec(a,'.text.app_data')[5])], # ARM adjacency / RV section bound
    [(r+36,'I',0)], # different symbol
    [(r+40,'q',4)], # invalid low addend
    [(code+4,'I',0x9100014a if arm else 0x00030313)], # wrong base register
    [(code,'I',0xb0000009 if arm else 0x00001297)], # nonzero initial immediate
    [(r+16,'q',4), *(([(r+40,'q',4)]) if arm else [])], # local bound
    [(r+48,'Q',0),(r+72,'Q',4)], # overlapping pair
]
if not arm:
    label=struct.unpack_from('<I',a,r+36)[0]
    sym=sec(a,'.symtab')[4]+24*label
    bad += [
        [(sym+4,'B',0x10)], # global label
        [(sym+6,'H',3)], # wrong section
        [(sym+8,'Q',4)], # label not on AUIPC
        [(sym+16,'Q',4)], # nonzero symbol size
    ]
if args.memory_address and arm:
    bad += [
        [(r+32,'I',285)], # wrong scale
        [(code+4,'I',0xf940012a | (1<<10))], # existing nonzero immediate
        [(code+4,'I',0xf9000129)], # store to read-only local data
    ]
if args.memory_address and not arm:
    bad += [
        [(r+32,'I',25)], # load with S relocation
        [(code+4,'I',0x0012b303)], # nonzero immediate
        [(r+32,'I',25),(code+4,'I',0x0062b023)], # local RO store
        [(code+4,'I',0x00033303)], # different base register
    ]
for edits in bad:
    obj=mutate(a,edits);pp=parts[0][:2]+(obj,)
    assert run(tool,struct.pack('<4sIII',b'CBI3',*map(len,pp))+b''.join(pp),'--author-app')==(1,b''),edits
    assert run(tool,lock(0,pp)+b''.join(records[1:]))==(1,b'')
# Fully valid local pair referring beyond the external symbol's end.
obj=mutate(a,[(r+96+16,'q',8), *([(r+96+40,'q',8)] if arm else [])])
rec=author(0,parts[0][:2]+(obj,))
assert run(tool,rec+b''.join(records[1:]))==(1,b'')
assert run(tool,b''.join(records[:2])+records[2][:-len(p)]+changed)==(1,b'')
if args.memory_address:
    # An independently valid cross-obj 32-bit store into provider RO
    # is rejected at link time. The existing third pair names a RO array.
    at=code+struct.unpack_from('<Q',a,r+96+24)[0]
    store=mutate(a,[(at,'I',0xb9000129)] if arm else [(r+96+32,'I',25),(at,'I',0x0062a023)])
    rec=author(0,parts[0][:2]+(store,))
    assert run(tool,rec+b''.join(records[1:]))==(1,b'')
    # Cross-object 64-bit load at a 4-byte addend must not be accepted
    # even though the target eight-byte array exists.
    wide=mutate(a,[(r+96+32,'I',286),(at,'I',0xf9400129)] if arm else [(at,'I',0x0002b303)])
    rec=author(0,parts[0][:2]+(wide,))
    assert run(tool,rec+b''.join(records[1:]))==(1,b'')
print(f'{target} paired page address: 21 runtime cases / {2*len(bad)+2+(2 if args.memory_address else 0)} refusals; upgrade and old lock 78 -> 79 -> 78')
