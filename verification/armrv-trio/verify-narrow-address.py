#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""ARM64/RISC-V64 narrow signed/unsigned data loads and byte/halfword stores."""
import argparse, hashlib, os, struct, subprocess, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--target',choices=('arm64','riscv64'),default='riscv64')
parser.add_argument('--byte-pointer',action='store_true')
args=parser.parse_args();target=args.target;arm=target=='arm64'
tag,isa,machine=('arm','aarch64',183) if arm else ('rv','riscv64',243)
q=Path(os.environ['QEMU_BIN_DIR'])/('qemu-'+isa)
tool=Path(os.environ.get('PAGE_ADDRESS_TOOL',str(root/f'native-toolchain/experimental/linux-{target}/cao-prel-link-trio')))
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
roles=['app','stdlib','provider']
kinds=['app-byte-pointer' if args.byte_pointer else 'app-narrow-address','stdlib-narrow-address','provider-narrow-address']
parts=[((here/'fixtures'/f'{tag}-{k}-object.cao').read_bytes(),abi,(here/'fixtures'/f'{tag}-{k}.o').read_bytes()) for k in kinds]
def run(exe,data,*args):
    r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
    return r.returncode,r.stdout
def lock(i,p):
    return struct.pack('<4sIIIII',b'CBL3',machine,i+1,*map(len,p))+b''.join(hashlib.sha256(x).hexdigest().encode() for x in p)+b''.join(p)
def request(p):
    return struct.pack('<4sIII',b'CBI3',*map(len,p))+b''.join(p)
def author(i,p):
    res=lock(i,p)
    assert run(tool,request(p),'--author-'+roles[i])==(0,res)
    return res
def sec(data,name):
    sh=struct.unpack_from('<Q',data,40)[0];n,st=struct.unpack_from('<HH',data,60)
    hs=[struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i) for i in range(n)]
    ns=data[hs[st][4]:hs[st][4]+hs[st][5]]
    return next(h for h in hs if ns[h[0]:].split(b'\0')[0].decode()==name)
def mutate(data,items):
    out=bytearray(data)
    for at,fmt,val in items:struct.pack_into('<'+fmt,out,at,val)
    return bytes(out)
def reorder(data,name,order):
    r=sec(data,name);offset=r[4];assert len(order)==r[5]//24
    out=bytearray(data)
    out[offset:offset+r[5]]=b''.join(data[offset+24*j:offset+24*(j+1)] for j in order)
    return bytes(out)
records=[author(i,p) for i,p in enumerate(parts)]
a,s,p=[x[2] for x in parts]
ra=sec(a,'.rela.text.app_data')[4];ca=sec(a,'.text.app_data')[4]
rs=sec(s,'.rela.text.std_extra')[4];cs=sec(s,'.text.std_extra')[4]
# Two interleaved high instructions each drive ADDI/ADD and load.
# The standard library uses a single high for both a load and a store.
assert [struct.unpack_from('<Q',a,ra+24*i)[0] for i in range(6)]==[0,4,8,12,16,20]
assert [struct.unpack_from('<I',a,ra+24*i+8)[0] for i in range(6)]==([275,275,278,284,278,284] if arm else [23,23,24,24,24,24])
assert [struct.unpack_from('<I',s,rs+24*i+8)[0] for i in range(5)]==([275,284,284,275,278] if arm else [23,24,25,23,25])
rev=[author(0,parts[0][:2]+(reorder(a,'.rela.text.app_data',[5,2,7,3,1,6,4,0]+(list(range(17,7,-1)) if args.byte_pointer else [])),)),
     author(1,parts[1][:2]+(reorder(s,'.rela.text.std_extra',[2,4,1,3,0]),)),records[2]]
changed=mutate(p,[(sec(p,'.rodata')[4],'I',24)])
up=author(2,parts[2][:2]+(changed,))
with tempfile.TemporaryDirectory() as d:
    exe=Path(d)/'app'
    baseline=run(tool,b''.join(records));assert baseline[0]==0
    for rec,bias,same in [(records,59,True),(rev,59,True),(records[:2]+[up],60,False),(records,59,True)]:
        rc,img=run(tool,b''.join(rec));assert rc==0 and (img==baseline[1])==same
        exe.write_bytes(img);exe.chmod(0o700)
        for x,y in [(0,0),(9,10),(255,1),(1000,1000),(65500,5)]:
            assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535))
        assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
        assert run(exe,b'')==(1,b'')
# Mutate canonical high/low pairs without invalidating their lock hashes.
def row(i,field):return ra+24*i+field
def addend(index,low,val):
    return [(row(index,16),'q',val)]+([(row(low,16),'q',val)] if arm else [])
def loca(index):return ca+struct.unpack_from('<Q',a,row(index,0))[0]
def word(index):return struct.unpack_from('<I',a,loca(index))[0]
direct=[
    [(row(2,8),'I',284 if arm else 25)], # wrong low scale/kind
    [(row(2,16),'q',1)], # mismatched low addend
    [(row(4,0),'Q',8)], # duplicate low slot
    [(loca(2),'I',(word(2)&~31)|9 if arm else (word(2)&~0xf80)|(5<<7))], # signed load overwrites shared base
    [(loca(2),'I',word(2)|(1<<10 if arm else 1<<20))], # nonzero immediate
    addend(0,2,1)+([(row(4,16),'q',1)] if arm else []), # byte out of bounds
    addend(1,3,1)+([(row(5,16),'q',1)] if arm else []), # odd halfword offset
]
if arm:
    direct.append([(loca(2),'I',0x3900012a)]) # STRB to RO
else:
    direct.append([(row(2,8),'I',25),(loca(2),'I',0x00628023)]) # SB to RO
for edits in direct:
    pp=parts[0][:2]+(mutate(a,edits),)
    assert run(tool,request(pp),'--author-app')==(1,b''),(target,edits)
    assert run(tool,lock(0,pp)+b''.join(records[1:]))==(1,b'')
# Cross-object byte access past a real 8-byte symbol, and a store into RO.
for edits in [addend(6,7,8),([(loca(7),'I',0x3900012a)] if arm else [(row(7,8),'I',25),(loca(7),'I',0x00628023)])]:
    rec=author(0,parts[0][:2]+(mutate(a,edits),))
    assert run(tool,rec+b''.join(records[1:]))==(1,b'')
# Ensure 1-byte symbols cannot underflow the existing 4-byte PREL bounds.
# A local byte symbol accessed using a wide load must fail, even with valid row shape.
edits=[(loca(2),'I',0xb940012a),(row(2,8),'I',285)] if arm else [(loca(2),'I',0x0002a303)]
pp=parts[0][:2]+(mutate(a,edits),)
assert run(tool,request(pp),'--author-app')==(1,b'')
assert run(tool,lock(0,pp)+b''.join(records[1:]))==(1,b'')
assert run(tool,b''.join(records[:2])+records[2][:-len(p)]+changed)==(1,b'')
if args.byte_pointer:
    # Local and imported ADD/ADDI byte addresses must remain strictly inside the symbol.
    for val in (1,-1,4096):
        pp=parts[0][:2]+(mutate(a,addend(8,9,val)),)
        assert run(tool,request(pp),'--author-app')==(1,b'')
        assert run(tool,lock(0,pp)+b''.join(records[1:]))==(1,b'')
    rec=author(0,parts[0][:2]+(mutate(a,addend(10,11,8)),))
    assert run(tool,rec+b''.join(records[1:]))==(1,b'')
    # ABS64 addresses permit unaligned byte targets, not unaligned origins,
    # one-past pointers, negative offsets or nonzero placeholders.
    pr=sec(a,'.rela.rodata.ptrs')[4];pc=sec(a,'.rodata.ptrs')[4]
    for ed in [[(pr+24+16,'q',1)],[(pr+24+16,'q',-1)],[(pr,'Q',1)],[(pc,'B',1)]]:
        pp=parts[0][:2]+(mutate(a,ed),)
        assert run(tool,request(pp),'--author-app')==(1,b'')
        assert run(tool,lock(0,pp)+b''.join(records[1:]))==(1,b'')
    for idx,val in ((0,8),(2,2)):
        rec=author(0,parts[0][:2]+(mutate(a,[(pr+24*idx+16,'q',val)]),))
        assert run(tool,rec+b''.join(records[1:]))==(1,b'')
    print(f'{target} byte pointer: 28 runtime checks / {2*len(direct)+22} refusals; local ADD, odd cross-object address, initialized ABS64 local/cross and last byte of 2-byte data; reorder/upgrade/replay')
else:
    print(f'{target} narrow data: 28 runtime checks / {2*len(direct)+5} refusals; signed and unsigned loads, byte/halfword stores, odd byte addend, interleaved shared high, upgrade 78 -> 79 -> 78')
