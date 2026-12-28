#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""RV64C fixed-image object relocation; byte-level and matching-QEMU oracles."""
import argparse, hashlib, json, struct, subprocess, sys, tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1];FIX=HERE/'fixtures'
p=argparse.ArgumentParser();p.add_argument('qemu_dir',type=Path)
p.add_argument('--link',type=Path)
p.add_argument('--old-link',type=Path)
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();assert __debug__
q=a.qemu_dir.resolve()/'qemu-riscv64'
tool=a.link or ROOT/'native-toolchain/experimental/linux-riscv64/cao-prel-link-trio'
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
roles=('app','stdlib','provider')
def run(exe,data,*args):
    r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=120)
    return r.returncode,r.stdout
def sha(b):return hashlib.sha256(b).hexdigest()
def request(parts):return struct.pack('<4sIII',b'CBI3',*map(len,parts))+b''.join(parts)
def lock(i,parts):return struct.pack('<4sIIIII',b'CBL3',243,i+1,*map(len,parts))+b''.join(sha(b).encode() for b in parts)+b''.join(parts)
def author(i,parts):
    expected=lock(i,parts)
    assert run(tool,request(parts),'--author-'+roles[i])==(0,expected),(i,'author')
    return expected
def piece(role,suffix):
    name=FIX/f'rv-{role}-{suffix}'
    return (name.with_name(name.name+'-object.cao').read_bytes(),abi,name.with_suffix('.o').read_bytes())
new=[piece(r,'rvc') for r in roles]
old=[piece(r,'cross-symbol') for r in roles]
upgrade=(FIX/'rv-provider-rvc-upgrade-object.cao').read_bytes(),abi,(FIX/'rv-provider-rvc-upgrade.o').read_bytes()
def sections(raw):
    sh=struct.unpack_from('<Q',raw,40)[0];n,st=struct.unpack_from('<HH',raw,60)
    hs=[struct.unpack_from('<IIQQQQIIQQ',raw,sh+64*i) for i in range(n)]
    ns=raw[hs[st][4]:hs[st][4]+hs[st][5]]
    names=[ns[x[0]:].split(b'\0')[0].decode() for x in hs]
    return sh,hs,names
def mutate(raw,at,fmt,val):
    b=bytearray(raw);struct.pack_into('<'+fmt,b,at,val);return bytes(b)
def align(n,a):return (n+a-1)&~(a-1)
def sext(n,bits):return n-(1<<bits) if n&(1<<(bits-1)) else n
def decode(word,typ):
    if typ==44:
        return sext(((word>>12&1)<<8)|((word>>10&3)<<3)|((word>>5&3)<<6)|((word>>3&3)<<1)|((word>>2&1)<<5),9)
    return sext(((word>>12&1)<<11)|((word>>11&1)<<4)|((word>>9&3)<<8)|((word>>8&1)<<10)|((word>>7&1)<<6)|((word>>6&1)<<7)|((word>>3&7)<<1)|((word>>2&1)<<5),12)
def relocation_oracle(parts,image):
    # Independently reconstruct section/symbol offsets and decode every
    # relocated compressed immediate; adjacent slots remain 16-bit fields.
    cursor=0;syms={};rels=[]
    for _,_,raw in parts:
        sh,hs,names=sections(raw);sectoff={};size=0;al=4
        for i,h in enumerate(hs):
            if h[1:3]==(1,6) and h[5]:
                size=align(size,h[8]);sectoff[i]=size;size+=h[5];al=max(al,h[8])
        cursor=align(cursor,al)
        sym=next(x for x in hs if x[1]==2);ns=hs[sym[6]]
        strings=raw[ns[4]:ns[4]+ns[5]]
        items=[]
        for j in range(sym[5]//24):
            key,info,other,n,at,ss=struct.unpack_from('<IBBHQQ',raw,sym[4]+24*j)
            name=strings[key:].split(b'\0')[0];items.append(name)
            if n in sectoff and info in (0x12,0x22):syms[name]=cursor+sectoff[n]+at
        for h in hs:
            if h[1]!=4 or h[7] not in sectoff:continue
            for j in range(h[5]//24):
                where,typ,idx,addend=struct.unpack_from('<QIIq',raw,h[4]+24*j)
                if typ not in (44,45):continue
                assert addend==0
                src=cursor+sectoff[h[7]]+where
                before=struct.unpack_from('<H',raw,hs[h[7]][4]+where)[0]
                rels.append((src,typ,items[idx],before))
        cursor+=size
    positive=negative=0
    for at,typ,symbol,orig in rels:
        word=struct.unpack_from('<H',image,4096+at)[0]
        mask=0x1c7c if typ==44 else 0x1ffc
        assert word & ~mask == orig
        delta=decode(word,typ)
        assert at+delta==syms[symbol],(at,typ,symbol,delta,syms[symbol])
        positive+=delta>0;negative+=delta<0
    return len(rels),positive,negative
def padded(raw,name,count):
    b=bytearray(raw);sh,hs,names=sections(raw);idx=names.index(name);h=hs[idx]
    code=raw[h[4]:h[4]+h[5]];assert len(code)<=count
    off=align(len(b),max(4,h[8]));b.extend(bytes(off-len(b)));b.extend(code);b.extend(bytes(count-len(code)))
    struct.pack_into('<QQ',b,sh+64*idx+24,off,count)
    return bytes(b)
def archive(elements):
    out=bytearray(b'!<arch>\n')
    for name,data in elements:
        row=f'{name+"/":<16}{0:<12}{0:<6}{0:<6}{644:<8}{len(data):<10}`\n'.encode()
        assert len(row)==60;out+=row+data+(b'\n' if len(data)&1 else b'')
    return bytes(out)
def bundle(*objects):return b'CMR1'+struct.pack('<I',len(objects))+b''.join(struct.pack('<I',len(x))+x for x in objects)
checks=negative=positive=relocs=0
with tempfile.TemporaryDirectory(prefix='cao-rvc-test-') as tmp:
    d=Path(tmp);exe=d/'app'
    def image(parts,want,flag,oracle=True):
        global checks,negative,positive,relocs
        rec=[author(i,x) for i,x in enumerate(parts)]
        rc,result=run(tool,b''.join(rec));assert rc==0
        assert struct.unpack_from('<I',result,48)[0]==flag
        if oracle:
            n,pv,nv=relocation_oracle(parts,result);relocs+=n;positive+=pv;negative+=nv
        exe.write_bytes(result);exe.chmod(0o700)
        for x,y in ((0,0),(9,10),(255,1),(1000,1000),(65500,5)):
            assert run(exe,struct.pack('<HH',x,y))==(0,struct.pack('<H',(x+y+want)&65535))
        assert run(exe,struct.pack('<HH',65535,1))==(6,b'')
        assert run(exe,b'')==(1,b'')
        checks+=7;return result
    first=image(new,33,1)
    assert image([new[0],new[1],upgrade],34,1)!=first
    assert image(new,33,1)==first
    image([new[0],old[1],old[2]],35,1)
    image([old[0],new[1],new[2]],33,1)
    image([new[0],new[1],old[2]],35,1)
    image(old,35,0)
    assert relocs and positive and negative
    # Archive flag selection: the unused RVC member must not mark a plain
    # executable as RVC, while the selected independent halfword export must.
    def carrier(base,arc,name):
        raw=bundle(base,arc);f=d/(name+'.cmr');s=d/(name+'.cao');f.write_bytes(raw)
        subprocess.run([sys.executable,ROOT/'verification/armrv-pair/emit.py','--bundle',f,s],check=True)
        return (s.read_bytes(),abi,raw)
    unused=(FIX/'rv-rvc-extra-unused.o').read_bytes()
    selected=(FIX/'rv-rvc-extra-selected.o').read_bytes()
    arc=archive([('unused.o',unused)])
    image([old[0],old[1],carrier(old[2][2],arc,'unused')],35,0,False)
    provider=(FIX/'rv-provider.o').read_bytes()
    arc=archive([('unused.o',unused),('selected.o',selected)])
    image([old[0],old[1],carrier(provider,arc,'selected')],33,1,False)
    locks=[author(i,x) for i,x in enumerate(new)]
    bad=[]
    for i,part in enumerate(new):
        raw=part[2];sh,hs,names=sections(raw)
        bad.extend([(i,mutate(raw,48,'I',0)),(i,mutate(raw,48,'I',3)),(i,mutate(raw,48,'I',5)),(i,mutate(raw,48,'I',0x11))])
        for h in hs:
            if h[1]!=4:continue
            for j in range(h[5]//24):
                row=h[4]+j*24;where,typ,idx,aa=struct.unpack_from('<QIIq',raw,row)
                if typ not in (44,45):continue
                at=hs[h[7]][4]+where
                word=struct.unpack_from('<H',raw,at)[0]
                bad.extend([(i,mutate(raw,row,'Q',where|1)),(i,mutate(raw,row,'Q',hs[h[7]][5]-1)),
                    (i,mutate(raw,row+16,'q',2)),(i,mutate(raw,row+12,'I',0)),
                    (i,mutate(raw,at,'H',word|(1<<2))),(i,mutate(raw,at,'H',1)),
                    (i,mutate(raw,row+8,'I',45 if typ==44 else 44))])
    for i,raw in bad:
        changed=new[i][:2]+(raw,)
        assert run(tool,request(changed),'--author-'+roles[i])==(1,b''),(i,'malformed author')
        rec=locks.copy();rec[i]=lock(i,changed)
        assert run(tool,b''.join(rec))==(1,b''),(i,'malformed replay')
    over=0
    for i,parts,section,size in ((0,new,'.text.calc',1024),(1,[old[0],new[1],old[2]],'.text.add_impl',3100)):
        change=parts.copy();raw=padded(parts[i][2],section,size);change[i]=parts[i][:2]+(raw,)
        rec=[author(j,x) for j,x in enumerate(change)]
        assert run(tool,b''.join(rec))==(1,b''),(i,'range overflow')
        over+=1
    old_refusals=0
    if a.old_link:
        for i,x in enumerate(new):
            assert run(a.old_link.resolve(),request(x),'--author-'+roles[i])==(1,b'')
            old_refusals+=1
        assert run(a.old_link.resolve(),b''.join(locks))==(1,b'');old_refusals+=1
result={'schema':'cao-riscv64-rvc-v1','runtime':'QEMU-user','path_empty':True,'native_runtime_checks':checks,
        'decoded_compressed_relocations':relocs,'positive_displacements':positive,'negative_displacements':negative,
        'malformed_author_replay_refusals':2*len(bad),'range_overflow_refusals':over,'prior_linker_refusals':old_refusals,
        'mixed_rvc_nonrvc':True,'selected_archive_flag_propagation':True,'unselected_archive_flag_ignored':True,
        'halfword_last_instruction':True,'provider_upgrade_and_old_replay':True}
a.receipt.write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
