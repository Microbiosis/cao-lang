#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Static AArch64/RV64 relaxation of canonical same-register GOT load pairs."""
import argparse, hashlib, os, struct, subprocess, tempfile
from pathlib import Path
here = Path(__file__).resolve().parent
root = here.parents[1]
ap = argparse.ArgumentParser()
ap.add_argument('--target', choices=('arm64','riscv64'), required=True)
target = ap.parse_args().target
arm = target == 'arm64'
tag, isa, machine = ('arm','aarch64',183) if arm else ('rv','riscv64',243)
qemu = Path(os.environ['QEMU_BIN_DIR']) / ('qemu-'+isa)
tool = Path(os.environ.get('PAGE_ADDRESS_TOOL', str(root/f'native-toolchain/experimental/linux-{target}/cao-prel-link-trio')))
abi = b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
roles = ['app','stdlib','provider']
parts = [((here/'fixtures'/f'{tag}-{k}-got-address-object.cao').read_bytes(),
          abi, (here/'fixtures'/f'{tag}-{k}-got-address.o').read_bytes()) for k in roles]
def run(exe, inp, *args):
    p = subprocess.run([qemu, exe, *args], input=inp, capture_output=True,
                       env={'PATH':'/nonexistent'}, timeout=60)
    return p.returncode, p.stdout
def request(p):
    return struct.pack('<4sIII',b'CBI3',*map(len,p))+b''.join(p)
def lock(i,p):
    return struct.pack('<4sIIIII',b'CBL3',machine,i+1,*map(len,p))+b''.join(hashlib.sha256(x).hexdigest().encode() for x in p)+b''.join(p)
def author(i,p):
    r=lock(i,p)
    assert run(tool,request(p),'--author-'+roles[i])==(0,r),roles[i]
    return r
def sections(data):
    sh=struct.unpack_from('<Q',data,40)[0];n,st=struct.unpack_from('<HH',data,60)
    hs=[struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i) for i in range(n)]
    ns=data[hs[st][4]:hs[st][4]+hs[st][5]]
    return {ns[h[0]:].split(b'\0')[0].decode():h for h in hs}
def mutate(data, edits):
    b=bytearray(data)
    for off,fmt,value in edits:struct.pack_into('<'+fmt,b,off,value)
    return bytes(b)
def reorder(data):
    b=bytearray(data)
    for name,h in sections(data).items():
        if name.startswith('.rela.'):
            off,n=h[4:6]
            assert n%24==0
            b[off:off+n]=b''.join(data[x:x+24] for x in reversed(range(off,off+n,24)))
    return bytes(b)
records=[author(i,p) for i,p in enumerate(parts)]
a,s,p=[x[2] for x in parts]
rev=[author(i,part[:2]+(reorder(part[2]),)) for i,part in enumerate(parts)]
changed=mutate(p,[(sections(p)['.rodata'][4],'I',24)])
new=author(2,parts[2][:2]+(changed,))
base=run(tool,b''.join(records))
assert base[0]==0
with tempfile.TemporaryDirectory() as d:
    exe=Path(d)/'app'
    for rec,bias,same in [(records,59,True),(rev,59,True),(records[:2]+[new],60,False),(records,59,True)]:
        rc,img=run(tool,b''.join(rec))
        assert rc==0 and (img==base[1])==same
        exe.write_bytes(img);exe.chmod(0o700)
        for x,y in [(0,0),(9,10),(255,1),(1000,1000),(65500,5)]:
            assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535)),(x,y,run(exe,struct.pack('<HH',x,y)))
        assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
        assert run(exe,b'')==(1,b'')
# Every pair in app_data references real named local or imported data.
h=sections(a);r=h['.rela.text.app_data'][4];c=h['.text.app_data'][4]
hi,lo=(311,312) if arm else (20,24)
assert [struct.unpack_from('<I',a,r+24*i+8)[0] for i in range(6)]==[hi,lo]*3
word=struct.unpack_from('<I',a,c+4)[0]
wrong_dest=(word^1) if arm else (word^(1<<7))
bad=[
 [(r+32,'I',277 if arm else 25)], # incompatible low kind
 [(r+24,'Q',8)], # nonadjacent (and not a canonical load)
 [(r+36,'I',0)], # wrong symbol/label
 [(r+16,'q',1)], # nonzero high addend
 [(r+40,'q',1)], # nonzero low addend
 [(c+4,'I',wrong_dest)], # destination must equal base
 [(c+4,'I',word|(1<<10 if arm else 1<<20))], # nonzero initial immediate
 [(c+4,'I',0xf9000129 if arm else 0x0052b023)], # store not pointer load
 [(r+48,'Q',0)], # duplicate high
 [(r+8,'I',275 if arm else 23),(r+32,'I',312 if arm else 25)], # cross-kind
]
if not arm:
    label=struct.unpack_from('<I',a,r+36)[0];sym=h['.symtab'][4]+24*label
    bad += [[(sym+4,'B',0x10)],[(sym+8,'Q',4)]]
for edits in bad:
    pp=parts[0][:2]+(mutate(a,edits),)
    assert run(tool,request(pp),'--author-app')==(1,b''),edits
    assert run(tool,lock(0,pp)+b''.join(records[1:]))==(1,b'')
# A syntactically valid unresolved GOT function name and wrong type fail when
# the independently authenticated object set is actually linked.
entry=sections(a)['.rela.text.entry'][4]
idx=struct.unpack_from('<I',a,entry+72+12)[0]
sym=h['.symtab'][4]+24*idx
assert a[sym+4] in (0x10,0x12)
strbase=h['.strtab'][4];key=struct.unpack_from('<I',a,sym)[0]
missing=mutate(a,[(strbase+key,'B',ord('z'))])
rec=author(0,parts[0][:2]+(missing,))
assert run(tool,rec+b''.join(records[1:]))==(1,b'')
wrong=mutate(a,[(sym+4,'B',0x11)])
rec=author(0,parts[0][:2]+(wrong,))
assert run(tool,rec+b''.join(records[1:]))==(1,b'')
assert run(tool,b''.join(records[:2])+records[2][:-len(p)]+changed)==(1,b'')
print(f'{target} static GOT relaxation: 28 runtime checks, {2*len(bad)+3} refusals, role and local function pointers plus RO/RW/BSS addresses, reordered rows and upgrade/old lock')
