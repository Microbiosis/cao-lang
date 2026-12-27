#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Strong global SHN_ABS constants in initialized ABS32/64 cells and locked archives."""
import argparse, hashlib, json, struct, subprocess, sys, tempfile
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
def bundle(*items):return b'CMR1'+struct.pack('<I',len(items))+b''.join(struct.pack('<I',len(x))+x for x in items)
def author(role,raw,ok=True):
    content=(b'absolute-constant-test',abi,raw);verb=['app','stdlib','provider'][role-1]
    req=struct.pack('<4sIII',b'CBI3',*map(len,content))+b''.join(content)
    result=run(link,'--author-'+verb,data=req,rc=0 if ok else 1)
    if ok:assert result==struct.pack('<4sIIIII',b'CBL3',m,role,*map(len,content))+b''.join(h(x).encode() for x in content)+b''.join(content)
    return result
def image(locks,rc=0):return run(link,data=b''.join(locks),rc=rc)
def sections(data):
    sh=struct.unpack_from('<Q',data,40)[0]; n=struct.unpack_from('<H',data,60)[0]
    return [struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i) for i in range(n)]
def symbol(data,name):
    rows=sections(data); sy=next(x for x in rows if x[1]==2); st=rows[sy[6]]
    for off in range(sy[4],sy[4]+sy[5],24):
        key=struct.unpack_from('<I',data,off)[0]
        if data[st[4]+key:].split(b'\0',1)[0]==name.encode():return off
    raise AssertionError(name)
def mutate(raw,off,fmt,val):
    b=bytearray(raw);struct.pack_into('<'+fmt,b,off,val);return bytes(b)
def reloc(raw,name):
    rows=sections(raw);sy=next(x for x in rows if x[1]==2)
    idx=(symbol(raw,name)-sy[4])//24
    return next(off for row in rows if row[1]==4 for off in range(row[4],row[4]+row[5],24)
                if struct.unpack_from('<I',raw,off+12)[0]==idx)
standard=(fix/f'{tag}-stdlib-absolute-data.o').read_bytes()
provider=(fix/f'{tag}-provider-function-pointer.o').read_bytes()
constant=(fix/f'{tag}-abs-constant.o').read_bytes()
def abs_value(raw,val):
    return mutate(raw,symbol(raw,'cao_constant')+8,'Q',val)
def check(exe,data,want,width,constant_value):
    exe.write_bytes(data);exe.chmod(0o700)
    assert run(exe,data=struct.pack('<HH',9,10))==struct.pack('<H',want)
    run(exe,data=struct.pack('<HH',65535,1),rc=6)
    ph=struct.unpack_from('<II6Q',data,64+56*(3 if width==32 else 2))
    assert ph[1]==(6 if width==32 else 4)
    assert struct.unpack_from('<I' if width==32 else '<Q',data,ph[2]+(0 if width==32 else 8))[0]==constant_value
with tempfile.TemporaryDirectory(prefix='cao-armrv-abs-') as tmp:
    d=Path(tmp); nrun=nreject=0
    (d/'constant.o').write_bytes(constant)
    subprocess.run(['ar','crs',d/'constant.a',d/'constant.o'],check=True)
    arc=(d/'constant.a').read_bytes()
    assert run(link,'--classify',data=constant)==b'\x04'
    assert run(link,'--classify',data=arc)==b'\x04'
    std=author(2,standard)
    for width in (32,64):
        app=(fix/f'{tag}-app-abs-constant{width}.o').read_bytes()
        base=author(1,app),std
        def linked(raw,rc=0):return image((*base,author(3,raw)),rc)
        def runval(raw,val,label):
            out=linked(raw);check(d/f'run{width}-{label}',out,(75+val+3)&65535,width,val+3)
            return out
        maxv=0xffffffff-3 if width==32 else 0xffffffffffffffff-3
        for i,val in enumerate((0,31,0x12345678 if width==32 else 0x123456789abcdef0,maxv)):
            runval(bundle(provider,abs_value(constant,val)),val,i);nrun+=2
        assert runval(bundle(provider,arc),31,'archive')==runval(bundle(provider,constant),31,'object');nrun+=4
        # A defined global absolute symbol may be referenced inside its own object.
        off=symbol(app,'cao_constant');local=mutate(mutate(app,off+6,'H',0xfff1),off+8,'Q',31)
        local_img=image((author(1,local),std,author(3,provider)))
        check(d/f'local{width}',local_img,109,width,34);nrun+=2
        # Missing, duplicate, width overflow, type mismatch, code use, PREL,
        # negative addend, and malformed absolute symbols reject without an image.
        linked(provider,1);nreject+=1
        linked(bundle(provider,constant,constant),1);nreject+=1
        linked(bundle(provider,abs_value(constant,maxv+1)),1);nreject+=1
        for kind in (0x11,0x12,0x20):
            bad=mutate(app,off+4,'B',kind)
            if kind==0x20:author(1,bad,False)
            elif kind==0x12:author(1,bad,False)
            else:image((author(1,bad),std,author(3,bundle(provider,constant))),1)
            nreject+=1
        for bad in (mutate(app,reloc(app,'cao_constant')+8,'I',261 if tag=='arm' else 57),
                    mutate(app,reloc(app,'cao_constant')+16,'q',-1)):
            author(1,bad,False);nreject+=1
        co=symbol(constant,'cao_constant')
        for bad in (mutate(constant,co+4,'B',0x11),mutate(constant,co+4,'B',0x20),
                    mutate(constant,co+5,'B',2),mutate(constant,co+16,'Q',4)):
            author(3,bundle(provider,bad),False);nreject+=1
        # Even a NOTYPE import used in a branch cannot resolve to an absolute value.
        call=symbol(app,'provider_extra')
        bad=bytearray(app)
        key=struct.unpack_from('<I',app,off)[0]
        struct.pack_into('<I',bad,call,key)
        # The now duplicate import name must be rejected.
        author(1,bytes(bad),False);nreject+=1
        # Repoint the real provider_extra import to an absolute symbol of that
        # name (longer string requires rebuilding the string table; take the
        # symbol name from the existing ordinary provider object instead).
        bad=mutate(provider,symbol(provider,'provider_extra')+6,'H',0xfff1)
        bad=mutate(bad,symbol(provider,'provider_extra')+4,'B',0x10)
        bad=mutate(bad,symbol(provider,'provider_extra')+16,'Q',0)
        # This changes a live code export into a non-callable absolute value.
        image((*base,author(3,bundle(bad,constant))),1);nreject+=1
    app=(fix/f'{tag}-app-abs-constant64.o').read_bytes()
    ref=image((author(1,app),std,author(3,bundle(provider,constant))))
    upgraded=abs_value(constant,32)
    upgrade=image((author(1,app),std,author(3,bundle(provider,upgraded))))
    result={'target':t,'runtime':'qemu-user','empty_path':True,'strong_global_shn_abs_notype':True,
            'abs32_rw_abs64_ro':True,'nonnegative_bounded_addend':True,'archive_selection':True,
            'runtime_cases':nrun,'rejections':nreject,'managed_workspace':False,
            'baseline_sha256':h(ref),'upgrade_sha256':h(upgrade)}
    if a.sdk:
        sdk=a.sdk.resolve();reg=d/'registry';reg.mkdir();lic=(root/'LICENSE').read_bytes()
        def pkg(name,ver,raw,folder,deps=()):
            loc=reg/folder;(loc/'fragments').mkdir(parents=True);(loc/'LICENSE').write_bytes(lic)
            entry='app' if name=='app' else 'obj-emit';src=loc/'fragments'/f'{entry}.cao'
            f=d/'raw';f.write_bytes(raw)
            subprocess.run([sys.executable,root/'verification/armrv-pair/emit.py','--compact',f,src],check=True)
            assert src.stat().st_size<=65536,(name,src.stat().st_size)
            (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{ver}\nlicense\t{h(lic)}\nfile\tfragment\t{entry}\t{h(src.read_bytes())}\n')
            if deps:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t^1.0.0\n' for x in deps))
            return f'package\t{name}\t{ver}\t{folder}\n'
        registry='CAO-REGISTRY\t1\n'+pkg('app','1.0.0',app,'app',('stdlib','provider'))+pkg('stdlib','1.0.0',standard,'stdlib')+pkg('provider','1.0.0',provider,'provider',('const',))+pkg('const','1.0.0',constant,'const')
        db=reg/'cao.registry';db.write_text(registry)
        ws=d/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tapp\n')
        contract=d/'abi';contract.write_bytes(abi);entry=sdk/'cao-workspace-sdk'
        def fresh(out,rc=0):run(entry,'--runner',q,'--fresh',sdk,reg,ws,contract,out,rc=rc)
        first=d/'first';fresh(first);assert (first/'app').read_bytes()==ref
        assert b'const\t1.0.0' in (first/'cao.resolved').read_bytes()
        db.write_text(registry+pkg('const','1.1.0',upgraded,'const-next'))
        new=d/'next';fresh(new);assert (new/'app').read_bytes()==upgrade
        assert b'const\t1.1.0' in (new/'cao.resolved').read_bytes()
        old=d/'old';run(entry,'--runner',q,'--replay',sdk,reg,ws,first,old);assert (old/'app').read_bytes()==ref
        src=reg/'const/fragments/obj-emit.cao';src.write_bytes(src.read_bytes()+b'\n')
        reject=d/'reject';run(entry,'--runner',q,'--replay',sdk,reg,ws,first,reject,rc=1);assert not reject.exists()
        check(first/'app',ref,109,64,34);check(new/'app',upgrade,110,64,35)
        result.update(managed_workspace=True,provider_upgrade_and_old_lock=True,managed_results=[109,110,109],managed_rejections=1)
    a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
