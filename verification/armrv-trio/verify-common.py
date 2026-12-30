#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""ELF COMMON allocation and native locked archive replay."""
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
    content=(b'common-storage-test',abi,raw);verb=['app','stdlib','provider'][role-1]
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
def obj(name):return (fix/f'{tag}-{name}.o').read_bytes()
app=obj('app-common-own'); extapp=obj('app-common-external')
provider=obj('provider-common-own'); extprovider=obj('provider-common-external')
standard=obj('stdlib-common'); large=obj('common-large'); strong=obj('common-strong')
weak=obj('common-weak'); short=obj('common-short'); readonly=obj('common-readonly'); function=obj('common-function')
sym=symbol(large,'provider_zero')
def check(exe,data,want,align=32,extent=8,zero=True):
    exe.write_bytes(data);exe.chmod(0o700)
    assert run(exe,data=struct.pack('<HH',9,10))==struct.pack('<H',want)
    run(exe,data=struct.pack('<HH',65535,1),rc=6)
    ph=[struct.unpack_from('<II6Q',data,64+56*j) for j in range(struct.unpack_from('<H',data,56)[0])]
    ro=next(x for x in ph if x[0]==1 and x[1]==4); rw=next(x for x in ph if x[0]==1 and x[1]==6)
    address=struct.unpack_from('<Q',data,ro[2]+8)[0]-4
    assert not address%align and rw[3]<=address and address+extent<=rw[3]+rw[6],(exe,hex(address),align,extent,rw)
    assert (address>=rw[3]+rw[5])==zero
with tempfile.TemporaryDirectory(prefix='cao-armrv-common-') as tmp:
    d=Path(tmp);std=author(2,standard);nrun=nreject=0
    def linked(pr,ap=app,rc=0):return image((author(1,ap),std,author(3,pr)),rc)
    def arc(name,raw):
        f=d/(name+'.o');f.write_bytes(raw);ar=d/(name+'.a')
        subprocess.run(['ar','crs',ar,f],check=True)
        return ar.read_bytes()
    common_arc=arc('common',large);strong_arc=arc('strong',strong)
    assert run(link,'--classify',data=large)==b'\x04' and run(link,'--classify',data=common_arc)==b'\x04'
    # The standard library reads the initial cell then writes 1; provider sees
    # that write and stores 31 in the next word; app reads it by ABS64 + 4.
    cases=[(app,provider,106,32,8,True),(app,bundle(provider,large),106,64,16,True),
           (app,bundle(provider,weak),106,32,8,True),(app,bundle(provider,strong),107,32,8,False),
           (app,bundle(provider,strong,large),107,64,16,False),
           (app,bundle(provider,large,weak),106,64,16,True),
           (extapp,bundle(extprovider,large),106,64,16,True),
           (extapp,bundle(extprovider,common_arc),106,64,16,True),
           (app,bundle(provider,strong_arc),106,32,8,True),
           (app,bundle(provider,large,large),106,64,16,True)]
    for i,(ap,pr,want,align,extent,zero) in enumerate(cases):
        check(d/f'run{i}',linked(pr,ap),want,align,extent,zero);nrun+=2
    check(d/'weak-only',linked(bundle(extprovider,weak),extapp),115,64,16,False);nrun+=2
    assert linked(bundle(provider,strong_arc))==linked(provider)
    assert linked(bundle(extprovider,common_arc),extapp)==linked(bundle(extprovider,large),extapp)
    # Size and alignment are independent; larger extent not higher alignment.
    mixed=mutate(large,sym+8,'Q',4)
    check(d/'mixed',linked(bundle(provider,mixed)),106,32,16);nrun+=2
    wide_common=mutate(large,sym+16,'Q',8193)
    check(d/'wide-common',linked(bundle(provider,wide_common)),106,64,8193);nrun+=2
    sh=struct.unpack_from('<Q',strong,40)[0]; si=struct.unpack_from('<H',strong,symbol(strong,'provider_zero')+6)[0]
    poorly_aligned=mutate(strong,sh+si*64+48,'Q',4)
    for pr,ap in [(bundle(provider,poorly_aligned),app),(extprovider,extapp),(bundle(provider,short),app),(bundle(provider,readonly),app),
                  (bundle(provider,function),app),(bundle(provider,strong,strong),app),
                  (bundle(provider,large,short),app)]:
        linked(pr,ap,1);nreject+=1
    for offset,fmt,vals in [(4,'B',(0x01,0x10,0x21,0x12)),(5,'B',(1,2)),(8,'Q',(0,3,128)),(16,'Q',(0,0x100000000))]:
        for val in vals:
            author(3,bundle(provider,mutate(large,sym+offset,fmt,val)),False);nreject+=1
    # Changed exact source hash is rejected, preserved prior package is replayable.
    ref=linked(bundle(provider,large));upgrade=linked(bundle(provider,strong))
    result={'target':t,'runtime':'qemu-user','empty_path':True,'common_max_size_alignment':True,
            'strong_over_common_over_weak':True,'zero_initialized_bss':True,'cross_object_store_abs64':True,
            'archive_selection':True,'runtime_cases':nrun,'rejections':nreject,
            'managed_workspace':False,'baseline_sha256':h(ref),'upgrade_sha256':h(upgrade)}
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
        registry='CAO-REGISTRY\t1\n'+pkg('app','1.0.0',app,'app',('stdlib','provider'))+pkg('stdlib','1.0.0',standard,'stdlib')+pkg('provider','1.0.0',provider,'provider',('const',))+pkg('const','1.0.0',large,'const')
        db=reg/'cao.registry';db.write_text(registry)
        ws=d/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tapp\n')
        contract=d/'abi';contract.write_bytes(abi);entry=sdk/'cao-workspace-sdk'
        def fresh(out,rc=0):run(entry,'--runner',q,'--fresh',sdk,reg,ws,contract,out,rc=rc)
        first=d/'first';fresh(first);assert (first/'app').read_bytes()==ref
        assert b'const\t1.0.0' in (first/'cao.resolved').read_bytes()
        db.write_text(registry+pkg('const','1.1.0',strong,'const-next'))
        new=d/'next';fresh(new);assert (new/'app').read_bytes()==upgrade
        assert b'const\t1.1.0' in (new/'cao.resolved').read_bytes()
        old=d/'old';run(entry,'--runner',q,'--replay',sdk,reg,ws,first,old);assert (old/'app').read_bytes()==ref
        src=reg/'const/fragments/obj-emit.cao';src.write_bytes(src.read_bytes()+b'\n')
        reject=d/'reject';run(entry,'--runner',q,'--replay',sdk,reg,ws,first,reject,rc=1);assert not reject.exists()
        check(first/'app',ref,106,64,16);check(new/'app',upgrade,107,32,8,False);check(old/'app',ref,106,64,16)
        result.update(managed_workspace=True,provider_upgrade_and_old_lock=True,managed_results=[106,107,106],managed_rejections=1)
    a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
