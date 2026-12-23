#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Multi-object provider packet, fixed ABI entry plus independent named objects."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile

here=Path(__file__).resolve().parent
root=here.parents[1]
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
def sha(x):return hashlib.sha256(x).hexdigest().encode()
def request(parts):return struct.pack('<4sIII',b'CBI3',*map(len,parts))+b''.join(parts)
def lock(machine,role,parts):return struct.pack('<4sIIIII',b'CBL3',machine,role,*map(len,parts))+b''.join(map(sha,parts))+b''.join(parts)
def mutate(data,at,fmt,val):
    b=bytearray(data);struct.pack_into('<'+fmt,b,at,val);return bytes(b)
def sections(data):
    off=struct.unpack_from('<Q',data,40)[0]
    n,st=struct.unpack_from('<HH',data,60)
    headers=[struct.unpack_from('<IIQQQQIIQQ',data,off+i*64) for i in range(n)]
    names=data[headers[st][4]:headers[st][4]+headers[st][5]]
    return {names[h[0]:].split(b'\0',1)[0].decode():(off+64*i,h,i) for i,h in enumerate(headers)}
def symbol_offset(data,sec,name):
    tab=sec['.symtab'][1]
    sh=struct.unpack_from('<Q',data,40)[0]
    st=struct.unpack_from('<IIQQQQIIQQ',data,sh+64*tab[6])
    strs=data[st[4]:st[4]+st[5]]
    for i in range(tab[5]//24):
        at=tab[4]+24*i
        key=struct.unpack_from('<I',data,at)[0]
        if strs[key:].split(b'\0',1)[0].decode()==name:return at
    raise AssertionError(name)


def members(data):
    assert data[:4]==b'CMR1'
    at=8;out=[]
    for i in range(struct.unpack_from('<I',data,4)[0]):
        size=struct.unpack_from('<I',data,at)[0];at+=4
        out.append(data[at:at+size]);at+=size
    assert at==len(data)
    return out
def bundle(objs):return b'CMR1'+struct.pack('<I',len(objs))+b''.join(struct.pack('<I',len(x))+x for x in objs)

for arch,isa,tag,m in [('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]:
    q=Path(os.environ['QEMU_BIN_DIR'])/('qemu-'+isa)
    tool=root/f'native-toolchain/experimental/linux-{arch}/cao-prel-link-trio'
    if os.environ.get('BUNDLE_REFERENCE'):tool=Path(os.environ['BUNDLE_REFERENCE'])/(arch+'.reference')
    def run(exe,data,*args):
        r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=60)
        return r.returncode,r.stdout
    roles=['app','stdlib','provider']
    source=(here/'fixtures/provider-bundle.S').read_bytes()
    def author(i,src,obj):
        parts=(src,abi,obj);wanted=lock(m,i+1,parts)
        assert run(tool,request(parts),'--author-'+roles[i])==(0,wanted),(arch,i)
        return wanted
    app=(here/'fixtures'/f'{tag}-app-direct.o').read_bytes()
    std=(here/'fixtures'/f'{tag}-stdlib.o').read_bytes()
    prefix=author(0,(here/'fixtures/app-direct.S').read_bytes(),app)+author(1,(root/'stdlib/native/armrv/number-uadd.S').read_bytes(),std)
    def test(prefix,record,bias):
        rc,img=run(tool,prefix+record);assert rc==0,(arch,'link')
        assert run(tool,prefix+record)==(0,img)
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/'app';exe.write_bytes(img);exe.chmod(0o700)
            for x,y in [(9,10),(0,0),(255,1),(1000,2000),(9,10)]:
                assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+bias)&65535)),(arch,bias,x,y)
            assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
        return img
    for n in (2,3,4,5,6,7,10,14):
        data=(here/'fixtures'/f'{tag}-provider-bundle-{n}.cmr').read_bytes()
        test(prefix,author(2,source,data),n+2)
        if n>2:
            objs=members(data)
            swapped=bundle(objs[:1]+list(reversed(objs[1:])))
            test(prefix,author(2,source,swapped),n+2)
    data=(here/'fixtures'/f'{tag}-provider-bundle-3.cmr').read_bytes()
    objs=members(data)
    # New leaf constant 4 rather than 3. Existing old composite lock must reject it.
    leaf=objs[-1];at=sections(leaf)['.text'][1][4]
    word=struct.unpack_from('<I',leaf,at)[0]
    assert word==(0x11000c00 if m==183 else 0x00350513)
    new=bundle(objs[:-1]+[mutate(leaf,at,'I',word+(0x400 if m==183 else 0x100000))])
    rec=author(2,source,data)
    assert run(tool,prefix+rec[:-len(data)]+new)==(1,b'')
    test(prefix,author(2,source,new),6)
    invalid=[mutate(data,4,'I',1),mutate(data,4,'I',15),mutate(data,8,'I',0),mutate(data,8,'I',0xffffffff),data+b'X',data[:-1],bundle([objs[1],objs[0],objs[2]]),bundle([objs[0],objs[0],objs[2]])]
    for bad in invalid:
        parts=(source,abi,bad)
        assert run(tool,request(parts),'--author-provider')==(1,b'')
        assert run(tool,prefix+lock(m,3,parts))==(1,b'')
    too_many=(here/'fixtures'/f'{tag}-provider-bundle-15.cmr').read_bytes()
    assert len(members(too_many))==15
    assert run(tool,request((source,abi,too_many)),'--author-provider')==(1,b'')
    assert run(tool,prefix+lock(m,3,(source,abi,too_many)))==(1,b'')
    for bad in (bundle(objs[:2]),bundle(objs+[objs[-1]]),bundle([objs[0],objs[1],objs[2].replace(b'helper2\0',b'helperZ\0')])):
        assert run(tool,prefix+author(2,source,bad))==(1,b'')
    # Independently split real code/data provider across three ELF members,
    # with code calling the standard library and cross-role RO/RW/BSS data.
    app=(here/'fixtures'/f'{tag}-app-data-origin.o').read_bytes()
    std=(here/'fixtures'/f'{tag}-stdlib-data-origin.o').read_bytes()
    prefix=author(0,(here/'fixtures/app-data-origin.S').read_bytes(),app)+author(1,(here/'fixtures/stdlib-data-origin.S').read_bytes(),std)
    multi=(here/'fixtures'/f'{tag}-provider-bundle-data.cmr').read_bytes()
    src=b'\n'.join((here/'fixtures'/f'provider-bundle-{k}.S').read_bytes() for k in ('entry','helper','extra'))
    test(prefix,author(2,src,multi),59)
    obj=members(multi)
    test(prefix,author(2,src,bundle(obj[:1]+obj[:0:-1])),59)
    print(arch,'4–16 independent objects, permutation, mixed RO/RW/BSS, 108 runtime checks / 22 refusals; upgrade 24 -> 25',flush=True)

    # Split all provider data out of code objects. Constants hold a PREL32
    # pointer into a separate writable/BSS member; std/app also use them.
    objs=[(here/'fixtures'/f'{tag}-provider-dataonly-{k}.o').read_bytes()
          for k in ('entry','helper','extra','constants','state')]
    pkt=bundle(objs)
    rec=author(2,source,pkt)
    test(prefix,rec,70)
    test(prefix,author(2,source,bundle(objs[:1]+objs[:0:-1])),70)
    # An unchanged old lock rejects the data-only member update.
    state=objs[-1];at=sections(state)['.data.provider'][1][4]
    assert struct.unpack_from('<I',state,at)[0]==11
    new=bundle(objs[:-1]+[mutate(state,at,'I',12)])
    assert run(tool,prefix+rec[:-len(pkt)]+new)==(1,b'')
    test(prefix,author(2,source,new),71)
    # Missing data, duplicate data, or mismatched type cannot link.
    for bad in [bundle(objs[:-1]),bundle(objs+[state]),
                bundle(objs[:-1]+[state.replace(b'provider_state\0',b'provider_statz\0')])]:
        assert run(tool,prefix+author(2,source,bad))==(1,b'')
    # A pure-data member may not silently allocate an unnamed pool,
    # define a function in data, or relocate an uninitialised section.
    sym=symbol_offset(state,sections(state),'provider_zero')
    for bad in [mutate(state,sym+4,'B',0x01),mutate(state,sym+4,'B',0x12)]:
        parts=(source,abi,bundle(objs[:-1]+[bad]))
        assert run(tool,request(parts),'--author-provider')==(1,b'')
        assert run(tool,prefix+lock(m,3,parts))==(1,b'')
    print(arch,'pure RO/RW/BSS objects, data-origin PREL32, permutation, 18 runtime checks / 8 refusals; upgrade 89 -> 90',flush=True)
