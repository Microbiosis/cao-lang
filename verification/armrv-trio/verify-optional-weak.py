#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Undefined typed weak ABS32/64 pointers, optional libraries and lock replay."""
import argparse, hashlib, json, shutil, struct, subprocess, sys, tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[2]
fix=Path(__file__).resolve().parent/'fixtures'
p=argparse.ArgumentParser()
p.add_argument('qemu_dir',type=Path)
p.add_argument('--target',choices=('arm64','riscv64'),required=True)
p.add_argument('--link',type=Path)
p.add_argument('--sdk',type=Path)
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args(); assert __debug__
t=a.target; tag,isa,m=('arm','aarch64',183) if t=='arm64' else ('rv','riscv64',243)
q=a.qemu_dir.resolve()/('qemu-'+isa)
link=(a.link or root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio').resolve()
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
h=lambda x:hashlib.sha256(x).hexdigest()
def run(exe,*args,data=b'',rc=0):
    r=subprocess.run([q,exe,*args],input=data,capture_output=True,env={'PATH':'/nonexistent'},timeout=1200)
    assert r.returncode==rc,(exe,args,r.returncode,r.stderr[:200])
    if rc:assert not r.stdout
    return r.stdout
def split(raw):
    i=8;out=[]
    for _ in range(struct.unpack_from('<I',raw,4)[0]):
        n=struct.unpack_from('<I',raw,i)[0];i+=4;out.append(raw[i:i+n]);i+=n
    assert i==len(raw);return out
def bundle(*items):return b'CMR1'+struct.pack('<I',len(items))+b''.join(struct.pack('<I',len(x))+x for x in items)
def author(role,raw,ok=True):
    content=(b'optional-weak-test',abi,raw);verb=['app','stdlib','provider'][role-1]
    req=struct.pack('<4sIII',b'CBI3',*map(len,content))+b''.join(content)
    result=run(link,'--author-'+verb,data=req,rc=0 if ok else 1)
    if ok:assert result==struct.pack('<4sIIIII',b'CBL3',m,role,*map(len,content))+b''.join(h(x).encode() for x in content)+b''.join(content)
    return result
def image(locks,rc=0):return run(link,data=b''.join(locks),rc=rc)
def check(exe,data,want):
    exe.write_bytes(data);exe.chmod(0o700)
    assert run(exe,data=struct.pack('<HH',9,10))==struct.pack('<H',want),(exe,want,run(exe,data=struct.pack('<HH',9,10)))
    run(exe,data=struct.pack('<HH',65535,1),rc=6)
def sections(data):
    sh=struct.unpack_from('<Q',data,40)[0]; n=struct.unpack_from('<H',data,60)[0]
    return [struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i) for i in range(n)]
def symbol(data,name):
    rows=sections(data); sy=next(x for x in rows if x[1]==2); st=rows[sy[6]]
    for off in range(sy[4],sy[4]+sy[5],24):
        key=struct.unpack_from('<I',data,off)[0]
        if data[st[4]+key:].split(b'\0',1)[0]==name.encode():return off
    raise AssertionError(name)
def binding(data,name,binding):
    off=symbol(data,name); out=bytearray(data);out[off+4]=(binding<<4)|(out[off+4]&15);return bytes(out)
standard=(fix/f'{tag}-stdlib-absolute-data.o').read_bytes()
provider=(fix/f'{tag}-provider-function-pointer.o').read_bytes()
data=(fix/f'{tag}-optional-data.o').read_bytes()
func=(fix/f'{tag}-optional-func.o').read_bytes()
def mutate(raw,off,fmt,val):
    b=bytearray(raw);struct.pack_into('<'+fmt,b,off,val);return bytes(b)
def reloc(raw,name):
    rows=sections(raw);sy=next(x for x in rows if x[1]==2)
    idx=(symbol(raw,name)-sy[4])//24
    return next(off for row in rows if row[1]==4 for off in range(row[4],row[4]+row[5],24)
                if struct.unpack_from('<I',raw,off+12)[0]==idx)
with tempfile.TemporaryDirectory(prefix='cao-armrv-opt-') as tmp:
    d=Path(tmp); nrun=nreject=0
    (d/'data.o').write_bytes(data);(d/'func.o').write_bytes(func)
    subprocess.run(['ar','crs',d/'optional.a',d/'data.o',d/'func.o'],check=True)
    arc=(d/'optional.a').read_bytes()
    std=author(2,standard)
    for width in (32,64):
        app=(fix/f'{tag}-app-weak-ptr{width}.o').read_bytes()
        base=author(1,app),std
        def linked(raw,rc=0):return image((*base,author(3,raw)),rc)
        cases=[(provider,65),(bundle(provider,data),89),(bundle(provider,func),66),
               (bundle(provider,data,func),90),(bundle(provider,arc),65),
               (bundle(provider,binding(data,'optional_data',2),binding(func,'optional_func',2)),90)]
        for i,(raw,want) in enumerate(cases):
            out=linked(raw)
            check(d/f'run{width}-{i}',out,want);nrun+=2
            ro=struct.unpack_from('<II6Q',out,64+56*2)
            # The two optional pointer cells are in the first RO pool.
            ptr=struct.unpack_from('<I' if width==32 else '<Q',out,ro[2]+8)[0]
            assert bool(ptr)==(i in (1,3,5)),(t,width,i,ptr)
            fp=struct.unpack_from('<I' if width==32 else '<Q',out,ro[2]+24)[0]
            assert bool(fp)==(i in (2,3,5)),(t,width,i,fp)
        assert linked(bundle(provider,arc))==linked(provider)
        # Missing strong, wrong symbol kind, nonzero addend, unsupported PREL
        # and relocation from code all reject with no image.
        for name in ('optional_func','optional_data'):
            off=symbol(app,name);r=reloc(app,name)
            bad=binding(app,name,1)
            image((author(1,bad),std,author(3,provider)),1);nreject+=1
            bad=mutate(app,off+4,'B',0x21 if name=='optional_func' else 0x22)
            image((author(1,bad),std,author(3,bundle(provider,data,func))),1);nreject+=1
            for bad in (mutate(app,r+16,'Q',1),mutate(app,r+8,'I',261 if tag=='arm' else 57),
                        mutate(app,off+4,'B',0x20)):
                author(1,bad,False);nreject+=1
        # A direct typed weak call or direct access still requires an appropriate
        # instruction/GOT relocation implementation, not a jump to address 0.
        strong=(fix/f'{tag}-app-got-address.o').read_bytes()
        author(1,binding(strong,'cao_provider_bias',2),False);nreject+=1
    app=(fix/f'{tag}-app-weak-ptr64.o').read_bytes()
    ref=image((author(1,app),std,author(3,provider)))
    next_provider=bundle(provider,data,func)
    upgrade=image((author(1,app),std,author(3,next_provider)))
    result={'target':t,'runtime':'qemu-user','empty_path':True,'weak_abs32_64':True,
            'null_guarded_function_and_data':True,'archive_not_selected_by_weak':True,
            'runtime_cases':nrun,'rejections':nreject,'managed_workspace':False,
            'absent_sha256':h(ref),'present_sha256':h(upgrade)}
    if a.sdk:
        sdk=a.sdk.resolve();reg=d/'registry';reg.mkdir();lic=(root/'LICENSE').read_bytes()
        def pkg(name,ver,raw,folder,deps=()):
            loc=reg/folder;(loc/'fragments').mkdir(parents=True);(loc/'LICENSE').write_bytes(lic)
            entry='app' if name=='app' else 'obj-emit';src=loc/'fragments'/f'{entry}.cao'
            f=d/'raw';f.write_bytes(raw)
            subprocess.run([sys.executable,root/'verification/armrv-pair/emit.py','--compact',*(['--archive'] if raw[:8]==b'!<arch>\n' else []),f,src],check=True)
            assert src.stat().st_size<=65536,(name,src.stat().st_size)
            (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{ver}\nlicense\t{h(lic)}\nfile\tfragment\t{entry}\t{h(src.read_bytes())}\n')
            if deps:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t^1.0.0\n' for x in deps))
            return f'package\t{name}\t{ver}\t{folder}\n'
        registry='CAO-REGISTRY\t1\n'+pkg('app','1.0.0',app,'app',('stdlib','provider'))+pkg('stdlib','1.0.0',standard,'stdlib')+pkg('provider','1.0.0',provider,'provider')
        db=reg/'cao.registry';db.write_text(registry)
        ws=d/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tapp\n')
        contract=d/'abi';contract.write_bytes(abi);entry=sdk/'cao-workspace-sdk'
        def fresh(out,rc=0):run(entry,'--runner',q,'--fresh',sdk,reg,ws,contract,out,rc=rc)
        first=d/'first';fresh(first);assert (first/'app').read_bytes()==ref
        assert b'provider\t1.0.0' in (first/'cao.resolved').read_bytes()
        db.write_text(registry+pkg('provider','1.1.0',provider,'provider-next',('optional-data','optional-func'))+pkg('optional-data','1.0.0',data,'optional-data')+pkg('optional-func','1.0.0',func,'optional-func'))
        new=d/'next';fresh(new);assert (new/'app').read_bytes()==upgrade
        assert b'provider\t1.1.0' in (new/'cao.resolved').read_bytes()
        old=d/'old';run(entry,'--runner',q,'--replay',sdk,reg,ws,first,old);assert (old/'app').read_bytes()==ref
        # Mutated locked source rejects before publication.
        src=reg/'provider/fragments/obj-emit.cao';src.write_bytes(src.read_bytes()+b'\n')
        reject=d/'reject';run(entry,'--runner',q,'--replay',sdk,reg,ws,first,reject,rc=1);assert not reject.exists()
        check(first/'app',ref,65);check(new/'app',upgrade,90)
        result.update(managed_workspace=True,provider_upgrade_and_old_lock=True,managed_results=[65,90,65],managed_rejections=1)
    a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
