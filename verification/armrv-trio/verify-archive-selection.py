#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""GNU/BSD ar selection, transitive closure, old pins and native public workspace."""
import argparse, hashlib, json, shutil, struct, subprocess, sys, tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[2]
fix=Path(__file__).resolve().parent/'fixtures'
p=argparse.ArgumentParser()
p.add_argument('qemu_dir',type=Path)
p.add_argument('--target',choices=('arm64','riscv64'),required=True)
p.add_argument('--link',type=Path)
p.add_argument('--llvm-ar',type=Path,help='LLVM ar executable for BSD archives')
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
    content=(b'archive-selection-test',abi,raw);verb=['app','stdlib','provider'][role-1]
    req=struct.pack('<4sIII',b'CBI3',*map(len,content))+b''.join(content)
    result=run(link,'--author-'+verb,data=req,rc=0 if ok else 1)
    if ok:assert result==struct.pack('<4sIIIII',b'CBL3',m,role,*map(len,content))+b''.join(h(x).encode() for x in content)+b''.join(content)
    return result
def image(locks,rc=0):return run(link,data=b''.join(locks),rc=rc)
def check(exe,data,want):
    exe.write_bytes(data);exe.chmod(0o700)
    assert run(exe,data=struct.pack('<HH',9,10))==struct.pack('<H',want)
    run(exe,data=struct.pack('<HH',65535,1),rc=6)
app=(fix/f'{tag}-app-direct.o').read_bytes();standard=(fix/f'{tag}-stdlib.o').read_bytes()
provider,helper,leaf=split((fix/f'{tag}-provider-bundle-3.cmr').read_bytes())
dead=helper.replace(b'helper1\0',b'unused1\0').replace(b'helper2\0',b'missing\0')
assert dead!=helper
with tempfile.TemporaryDirectory(prefix='cao-armrv-archive-') as tmp:
    d=Path(tmp)
    def ar(name,*items,gnu=False):
        out=d/(name+'.a');members=[]
        for i,raw in enumerate(items):
            # Exercise GNU long-name table as well as index and regular members.
            f=d/f'{name}-very-long-member-name-{i}.o';f.write_bytes(raw);members.append(f)
        subprocess.run((['ar'] if gnu or not a.llvm_ar else [a.llvm_ar,'--format=bsd'])+['crs',out,*members],check=True)
        return out.read_bytes()
    selected=ar('reverse',leaf,dead,helper)
    direct=author(1,app),author(2,standard)
    ref=image((*direct,author(3,bundle(provider,helper,leaf))))
    arc=image((*direct,author(3,bundle(provider,selected))))
    assert arc==ref
    check(d/'app',arc,24)
    assert run(link,'--classify',data=selected)==b'\x04'
    # Two independent archives, explicit symbol takes precedence, dead unresolved
    # member is not linked. Selection restarts from first archive.
    left=ar('left',leaf,dead,gnu=True);right=ar('right',helper)
    assert image((*direct,author(3,bundle(provider,left,right))))==ref
    assert image((*direct,author(3,bundle(provider,helper,left))))==ref
    missing=ar('missing',helper,dead)
    image((*direct,author(3,bundle(provider,missing))),rc=1)
    # Corrupt member header/trailer, truncate body, wrong target, invalid long name.
    foreign=bytearray(leaf);struct.pack_into('<H',foreign,18,243 if m==183 else 183)
    wrongisa=ar('wrongisa',bytes(foreign),helper)
    if a.llvm_ar:
        assert selected[8:11]==b'#1/'
        # Invalid inline name length; corrupt padding NUL before the index
        # payload rather than trusting the filename as an ELF boundary.
        badname=selected[:8]+b'#1/999999       '+selected[24:]
        inline_size=int(selected[11:24])
        assert inline_size>=len(b'__.SYMDEF')+1
        badpadding=bytearray(selected);badpadding[68+inline_size-1]=88
        extra_bad=[bytes(badpadding)]
    else:
        # First regular member's GNU long-name offset outside name table.
        at=8
        while selected[at:at+16].rstrip() in (b'/',b'//',b'/SYM64/'):
            n=int(selected[at+48:at+58]);at+=60+n+(n&1)
        assert selected[at:at+1]==b'/'
        badname=selected[:at]+b'/999999         '+selected[at+16:]
        extra_bad=[]
    bad=[selected[:8]+b'X'+selected[9:],selected[:-1],selected.replace(b'`\n',b'!?',1),wrongisa,badname,*extra_bad]
    for raw in bad:author(3,bundle(provider,raw),False)
    changed=bytearray(leaf);sh=struct.unpack_from('<Q',leaf,40)[0]
    rows=[struct.unpack_from('<IIQQQQIIQQ',leaf,sh+64*j) for j in range(struct.unpack_from('<H',leaf,60)[0])]
    code=next(x for x in rows if x[1:3]==(1,6) and x[5]);at=code[4];word=struct.unpack_from('<I',leaf,at)[0]
    assert word==(0x11000c00 if m==183 else 0x00350513)
    struct.pack_into('<I',changed,at,word+(0x400 if m==183 else 0x100000))
    newarc=ar('upgraded',bytes(changed),dead,helper)
    upgrade=image((*direct,author(3,bundle(provider,newarc))))
    check(d/'new',upgrade,25)
    assert image((*direct,author(3,bundle(provider,selected))))==ref
    result={'target':t,'archive_format':'bsd' if a.llvm_ar else 'gnu','runtime':'qemu-user','empty_path':True,'direct_archive_selection':True,'cross_archive_closure':True,'explicit_priority':True,'unselected_missing_dependency_ignored':True,'archive_rejections':len(bad)+1,'old_image_exact':True,'linked_image_sha256':h(ref),'managed_workspace':False}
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
        registry='CAO-REGISTRY\t1\n'+pkg('app','1.0.0',app,'app',('stdlib','provider'))+pkg('stdlib','1.0.0',standard,'stdlib')+pkg('provider','1.0.0',provider,'provider',('archive',))+pkg('archive','1.0.0',selected,'archive')
        db=reg/'cao.registry';db.write_text(registry)
        ws=d/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tapp\n')
        contract=d/'abi';contract.write_bytes(abi);entry=sdk/'cao-workspace-sdk'
        def fresh(out,rc=0):run(entry,'--runner',q,'--fresh',sdk,reg,ws,contract,out,rc=rc)
        first=d/'first';fresh(first);assert (first/'app').read_bytes()==ref
        assert b'archive\t1.0.0' in (first/'cao.resolved').read_bytes()
        db.write_text(registry+pkg('archive','1.1.0',newarc,'archive-next'))
        new=d/'next';fresh(new);assert (new/'app').read_bytes()==upgrade
        old=d/'old';run(entry,'--runner',q,'--replay',sdk,reg,ws,first,old);assert (old/'app').read_bytes()==ref
        # Mutated locked source rejects before publication.
        src=reg/'archive/fragments/obj-emit.cao';src.write_bytes(src.read_bytes()+b'\n')
        reject=d/'reject';run(entry,'--runner',q,'--replay',sdk,reg,ws,first,reject,rc=1);assert not reject.exists()
        result.update(managed_workspace=True,provider_upgrade_and_old_lock=True,managed_rejections=1)
    a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
