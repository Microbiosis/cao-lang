#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""ARM64/RISC-V64 independently paired, interleaved high/low relocations."""
import argparse, hashlib, os, struct, subprocess, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parents[1]
parser=argparse.ArgumentParser()
parser.add_argument('--target',choices=('arm64','riscv64'),default='riscv64')
args=parser.parse_args();target=args.target;arm=target=='arm64'
tag,isa,machine=('arm','aarch64',183) if arm else ('rv','riscv64',243)
q=Path(os.environ['QEMU_BIN_DIR'])/('qemu-'+isa)
tool=Path(os.environ.get('PAGE_ADDRESS_TOOL',str(root/f'native-toolchain/experimental/linux-{target}/cao-prel-link-trio')))
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
roles=['app','stdlib','provider']
parts=[((here/'fixtures'/f'{tag}-{k}-interleaved-address-object.cao').read_bytes(),abi,(here/'fixtures'/f'{tag}-{k}-interleaved-address.o').read_bytes()) for k in roles]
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
# Genuine interleaving in the app, with two different base registers,
# and scheduled gaps before both I and S-type low instructions in std.
assert [struct.unpack_from('<Q',a,ra+24*i)[0] for i in range(4)]==[0,4,8,12]
assert [struct.unpack_from('<I',a,ra+24*i+8)[0] for i in range(4)]==([275,275,286,286] if arm else [23,23,24,24])
assert [struct.unpack_from('<I',s,rs+24*i+8)[0] for i in range(6)]==([275,286,275,286,275,285] if arm else [23,24,23,25,23,25])
rev=[author(0,parts[0][:2]+(reorder(a,'.rela.text.app_data',[3,2,5,1,4,0]),)),
     author(1,parts[1][:2]+(reorder(s,'.rela.text.std_extra',[5,3,1,4,2,0]),)),records[2]]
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
if arm:
    sym0=struct.unpack_from('<I',a,ra+12)[0];sym1=struct.unpack_from('<I',a,ra+24+12)[0]
    bad=[
        (0,[(ra+48+12,'I',sym1)]), # mismatched symbol
        (0,[(ra+24,'Q',0)]), # duplicate high site
        (0,[(ra+48,'Q',4)]), # low overlaps high
        (0,[(ra+72,'Q',8)]), # low overlaps another low
        (0,[(ra+48+8,'I',285)]), # wrong scale
        (0,[(ra+48+16,'q',4)]), # mismatched addend
        (0,[(ra+48+12,'I',0)]), # missing symbol
        (0,[(ca,'I',0x9000001f)]), # SP is not ADRP register
        (0,[(ca,'I',0xb0000009)]), # existing high immediate
        (0,[(ra,'Q',4)]), # missing high
        (0,[(ra+48+8,'I',275|(8<<16))]), # forged internal encoding
        (0,[(ca+8,'I',0xf9400169)]), # wrong base
        (0,[(ca+8,'I',0xf9400529)]), # nonzero low immediate
        (0,[(ra+48,'Q',sec(a,'.text.app_data')[5])]), # outside section
        (1,[(rs+72+8,'I',285)]), # store with wrong scale
        (1,[(cs+36,'I',0xf900052a)]), # pre-existing store immediate
        (0,[(ca+8,'I',0xf9000129)]), # local RO store
        (1,[(rs+24,'Q',36)]), # reuse same register after a nearer ADRP
    ]
else:
    lab0=struct.unpack_from('<I',a,ra+48+12)[0];lab1=struct.unpack_from('<I',a,ra+72+12)[0]
    sym=sec(a,'.symtab')[4]+24*lab0
    bad=[
        (0,[(ra+48+12,'I',lab1)]), # duplicate use of one high, missing other
        (0,[(ra+24,'Q',0)]), # duplicate high site
        (0,[(ra+48,'Q',4)]), # low overlaps high
        (0,[(ra+72,'Q',8)]), # low overlaps another low
        (0,[(ra+48+8,'I',25)]), # I/S mismatch
        (0,[(ra+48+16,'q',4)]), # low nonzero addend
        (0,[(ra+48+12,'I',0)]), # invalid label
        (0,[(sym+8,'Q',8)]), # label not on high
        (0,[(sym+4,'B',0x10)]), # nonlocal label
        (0,[(ra,'Q',4)]), # no high corresponding to first low
        (0,[(ra+48+8,'I',23|(8<<16))]), # reject internal type encoding
        (0,[(ca+8,'I',0x00033303)]), # wrong base
        (0,[(ca+8,'I',0x0012b303)]), # nonzero immediate
        (0,[(ra+48,'Q',sec(a,'.text.app_data')[5])]), # outside section
        (1,[(rs+72+8,'I',24)]), # store with I-type
        (1,[(cs+40,'I',0x0062b0a3)]), # pre-existing S immediate
    ]
for i,edits in bad:
    pp=parts[i][:2]+(mutate(parts[i][2],edits),)
    assert run(tool,request(pp),'--author-'+roles[i])==(1,b''),(i,edits)
    rec=list(records);rec[i]=lock(i,pp)
    assert run(tool,b''.join(rec))==(1,b'')
# The external third pair is a 32-bit RO load at addend 4.
at=ca+struct.unpack_from('<Q',a,ra+120)[0]
external_bad=([[(ra+96+16,'q',8),(ra+120+16,'q',8)],[(at,'I',0xb9000129)],[(ra+120+8,'I',286),(at,'I',0xf9400129)]]
              if arm else [[(ra+96+16,'q',8)],[(ra+120+8,'I',25),(at,'I',0x0062a023)],[(at,'I',0x0002b303)]])
for edits in external_bad:
    rec=author(0,parts[0][:2]+(mutate(a,edits),))
    assert run(tool,rec+b''.join(records[1:]))==(1,b'')
assert run(tool,b''.join(records[:2])+records[2][:-len(p)]+changed)==(1,b'')
print(f'{target} interleaved address: 28 runtime checks / {2*len(bad)+4} refusals, reversed relocation rows byte-identical, 78 -> 79 -> 78')
