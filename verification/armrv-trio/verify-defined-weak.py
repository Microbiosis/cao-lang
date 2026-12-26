#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Defined weak ELF symbols, prevailing definitions and native lock replay."""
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
    content=(b'archive-selection-test',abi,raw);verb=['app','stdlib','provider'][role-1]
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
def replace_word(data,old,new):
    out=bytearray(data); sec=next(x for x in sections(data) if x[1]==1 and x[2]==2 and x[5]>=8)
    assert struct.unpack_from('<I',data,sec[4])[0]==old
    struct.pack_into('<I',out,sec[4],new);return bytes(out)
app=(fix/f'{tag}-app-got-address.o').read_bytes()
standard=(fix/f'{tag}-stdlib-got-address.o').read_bytes()
provider=(fix/f'{tag}-provider-got-address.o').read_bytes()
weak_provider=binding(binding(provider,'provider_helper',2),'cao_provider_bias',2)
data_override=(fix/f'{tag}-weak-override-data.o').read_bytes()
func_override=(fix/f'{tag}-weak-override-func.o').read_bytes()
next_data=replace_word(data_override,24,25)
weak_data=binding(data_override,'cao_provider_bias',2)
weak_func=binding(func_override,'provider_helper',2)
# The original provider's own calls and data accesses must follow the
# prevailing symbols, not merely cross-object callers.
with tempfile.TemporaryDirectory(prefix='cao-armrv-weak-') as tmp:
    d=Path(tmp); direct=author(1,app),author(2,standard)
    def linked(raw,rc=0):return image((*direct,author(3,raw)),rc)
    base=linked(provider)
    tests=[(weak_provider,78),(bundle(weak_provider,weak_data,weak_func),78),
           (bundle(weak_provider,data_override),79),
           (bundle(weak_provider,func_override),56),
           (bundle(weak_provider,func_override,data_override),56),
           (bundle(weak_provider,data_override,weak_data),79),
           (bundle(weak_provider,weak_data,data_override),79),
           (bundle(weak_provider,next_data),80)]
    for i,(raw,want) in enumerate(tests):check(d/f'run{i}',linked(raw),want)
    assert linked(weak_provider)==base
    ref=linked(bundle(weak_provider,data_override));upgrade=linked(bundle(weak_provider,next_data))
    for bad in [bundle(provider,data_override),bundle(provider,func_override),
                bundle(weak_provider,data_override,data_override),
                bundle(weak_provider,func_override,func_override)]:
        linked(bad,1)
    # A conflicting symbol kind is never resolved by weak precedence.
    conflict=data_override.replace(b'cao_provider_bias\0',b'provider_helper\0\0\0')
    assert len(conflict)==len(data_override) and conflict!=data_override
    linked(bundle(weak_provider,conflict),1)
    short=bytearray(data_override)
    struct.pack_into('<Q',short,symbol(short,'cao_provider_bias')+16,4)
    # The initialized function/data pointer relocation paths must use the
    # same prevailing definitions, including pointers to own weak symbols.
    ptr_app=(fix/f'{tag}-app-function-pointer.o').read_bytes()
    ptr_std=(fix/f'{tag}-stdlib-absolute-data.o').read_bytes()
    ptr_provider=(fix/f'{tag}-provider-function-pointer.o').read_bytes()
    ptr_weak=binding(binding(ptr_app,'app_data',2),'app_const',2)
    ptr_locks=author(1,ptr_app),author(2,ptr_std),author(3,ptr_provider)
    ptr_image=image(ptr_locks)
    assert image((author(1,ptr_weak),*ptr_locks[1:]))==ptr_image
    check(d/'ptr',ptr_image,78)
    ptr_override=func_override.replace(b'provider_helper\0',b'app_data\0'+b'\0'*7)
    assert len(ptr_override)==len(func_override) and ptr_override!=func_override
    redirected=image((author(1,ptr_weak),ptr_locks[1],author(3,bundle(ptr_provider,ptr_override))))
    check(d/'ptr-override',redirected,66)
    image((*ptr_locks[:2],author(3,bundle(binding(ptr_provider,'cao_provider_bias',2),bytes(short)))),1)
    # ABI role definitions and undefined weak symbols remain rejected.
    author(3,binding(provider,'provider',2),False)
    author(3,binding(provider,'std_extra',2),False)
    # An archive member offering only an already-defined weak name is not
    # extracted; a strong candidate in an explicit object still prevails.
    arc=d/'override.a'; f=d/'override.o';f.write_bytes(data_override)
    subprocess.run(['ar','crs',arc,f],check=True)
    assert linked(bundle(weak_provider,arc.read_bytes()))==base
    result={'target':t,'runtime':'qemu-user','empty_path':True,'defined_weak_function_and_data':True,
            'same_object_references':True,'strong_over_weak':True,'first_weak':True,
            'no_archive_extraction_for_defined_weak':True,'runtime_cases':2*len(tests)+4,
            'rejections':8,'managed_workspace':False,'linked_image_sha256':h(ref)}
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
        registry='CAO-REGISTRY\t1\n'+pkg('app','1.0.0',app,'app',('stdlib','provider'))+pkg('stdlib','1.0.0',standard,'stdlib')+pkg('provider','1.0.0',weak_provider,'provider',('override',))+pkg('override','1.0.0',data_override,'override')
        db=reg/'cao.registry';db.write_text(registry)
        ws=d/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tapp\n')
        contract=d/'abi';contract.write_bytes(abi);entry=sdk/'cao-workspace-sdk'
        def fresh(out,rc=0):run(entry,'--runner',q,'--fresh',sdk,reg,ws,contract,out,rc=rc)
        first=d/'first';fresh(first);assert (first/'app').read_bytes()==ref
        assert b'override\t1.0.0' in (first/'cao.resolved').read_bytes()
        db.write_text(registry+pkg('override','1.1.0',next_data,'override-next'))
        new=d/'next';fresh(new);assert (new/'app').read_bytes()==upgrade
        old=d/'old';run(entry,'--runner',q,'--replay',sdk,reg,ws,first,old);assert (old/'app').read_bytes()==ref
        # Mutated locked source rejects before publication.
        src=reg/'override/fragments/obj-emit.cao';src.write_bytes(src.read_bytes()+b'\n')
        reject=d/'reject';run(entry,'--runner',q,'--replay',sdk,reg,ws,first,reject,rc=1);assert not reject.exists()
        check(first/'app',ref,79);check(new/'app',upgrade,80)
        result.update(managed_workspace=True,provider_upgrade_and_old_lock=True,managed_rejections=1)
    a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result),flush=True)
