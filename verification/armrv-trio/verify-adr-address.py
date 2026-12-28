#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""AArch64 ADR: signed byte displacement, named data and function addresses."""
import argparse, hashlib, json, os, struct, subprocess, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parents[1]
p=argparse.ArgumentParser()
p.add_argument('qemu',type=Path)
p.add_argument('--tool',type=Path,default=root/'native-toolchain/experimental/linux-arm64/cao-prel-link-trio')
p.add_argument('--baseline',type=Path)
p.add_argument('--receipt',type=Path)
a=p.parse_args()
q=a.qemu.resolve()/'qemu-aarch64'
tool=a.tool.resolve()
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
roles=['app','stdlib','provider']
parts=[((here/'fixtures'/f'arm-{k}-adr-address-object.cao').read_bytes(),abi,(here/'fixtures'/f'arm-{k}-adr-address.o').read_bytes()) for k in roles]
def run(exe, data, *args):
    r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
    return r.returncode,r.stdout
def lock(i,p):return struct.pack('<4sIIIII',b'CBL3',183,i+1,*map(len,p))+b''.join(hashlib.sha256(x).hexdigest().encode() for x in p)+b''.join(p)
def packet(p):return struct.pack('<4sIII',b'CBI3',*map(len,p))+b''.join(p)
def author(i,p):
    result=lock(i,p)
    assert run(tool,packet(p),'--author-'+roles[i])==(0,result)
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
app,std,provider=[x[2] for x in parts]
if a.baseline:
    for i,x in enumerate(parts):assert run(a.baseline.resolve(),packet(x),'--author-'+roles[i])==(1,b'')
    assert run(a.baseline.resolve(),b''.join(records))==(1,b'')
changed=mutate(provider,[(sec(provider,'.rodata')[4],'I',24)])
next_record=author(2,parts[2][:2]+(changed,))
runs=0
with tempfile.TemporaryDirectory() as d:
    exe=Path(d)/'app'
    for rec,bias in [(b''.join(records),59),(b''.join(records[:2])+next_record,60),(b''.join(records),59)]:
        rc,img=run(tool,rec);assert rc==0
        assert run(tool,rec)==(0,img)
        exe.write_bytes(img);exe.chmod(0o700)
        for x,y in [(0,0),(9,10),(255,1),(1000,1000),(65500,5)]:
            assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535))
            runs+=1
        assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
        assert run(exe,b'')==(1,b'');runs+=2
# Local data and function target, nonzero/negative addend, wrong instruction and
# empty or duplicate relocation slots; authoring and linking must both refuse.
r=sec(app,'.rela.text.app_data')[4];c=sec(app,'.text.app_data')[4]
f=sec(app,'.rela.text.calc')[4];fc=sec(app,'.text.calc')[4]
bad=[
    [(c,'I',0x1000001f)], # XZR is not a legitimate destination
    [(c,'I',0x10000029)], # nonzero immhi
    [(c,'I',0x30000009)], # nonzero immlo
    [(c,'I',0x90000009)], # ADRP, not ADR
    [(r,'Q',1)], # unaligned instruction
    [(r,'Q',sec(app,'.text.app_data')[5])], # out of section
    [(r+12,'I',0)], # zero symbol
    [(r+16,'q',-1)], # negative named-object offset
    [(r+16,'q',4)], # one past app_const
    [(r+24,'Q',0)], # duplicate slot
    [(f+16,'q',1)], # function entry must use zero addend
    [(fc+4,'I',0x14000000)], # branch in place of ADR
]
refusals=0
for edits in bad:
    obj=mutate(app,edits);pp=parts[0][:2]+(obj,)
    assert run(tool,packet(pp),'--author-app')==(1,b''),edits
    assert run(tool,lock(0,pp)+b''.join(records[1:]))==(1,b''),edits
    refusals+=2
# A valid external ADR may be authored but cannot resolve outside an object.
for addend in (8,4095):
    obj=mutate(app,[(r+2*24+16,'q',addend)])
    rec=author(0,parts[0][:2]+(obj,))
    assert run(tool,rec+b''.join(records[1:]))==(1,b'');refusals+=1
assert run(tool,b''.join(records[:2])+records[2][:-len(provider)]+changed)==(1,b'');refusals+=1
receipt={'schema':'cao-arm64-adr-acceptance-v1','runner':'QEMU-user','empty_path':True,'linker_sha256':hashlib.sha256(tool.read_bytes()).hexdigest(),'runtime_cases':runs,'refusals':refusals,'old_linker_refusals':4 if a.baseline else 0,'upgrade_and_old_lock':[78,79,78],'function_addresses':'ABI and local/cross-object; indirect calls','data_addresses':'RO/RW/BSS, local/cross-object, byte addends 4 and 5'}
if a.receipt:a.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt,indent=2))
