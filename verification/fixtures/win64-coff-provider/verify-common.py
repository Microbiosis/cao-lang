# SPDX-License-Identifier: MIT
"""LLVM 19 COFF tentative storage, archive selection and native lock replay."""
import argparse, hashlib, itertools, json, os, struct, subprocess as sp, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent;repo=here.parents[2];fix=here/'common-objects'
p=argparse.ArgumentParser();p.add_argument('--receipt',type=Path);args=p.parse_args()
sdk=Path(os.environ.get('CAO_WIN64_TEST_SDK',repo)).resolve()
dist=sdk/'native-toolchain/experimental/win64'
native=os.name=='nt';env={'PATH':''}
if native:
    for k in ('SystemRoot','WINDIR','TEMP','TMP'):
        if k in os.environ:env[k]=os.environ[k]
sha=lambda b:hashlib.sha256(b).hexdigest()
u32=lambda b,p:struct.unpack_from('<I',b,p)[0]
u16=lambda b,p:struct.unpack_from('<H',b,p)[0]
def frame(*objects,aslr=False):
    return (b'CMX2' if aslr else b'CMX1')+struct.pack('<I',len(objects))+b''.join(struct.pack('<I',len(x))+x for x in objects)
def mut(b,at,v,fmt='I'):
    a=bytearray(b);struct.pack_into('<'+fmt,a,at,v);return bytes(a)
def emitter(raw):
    current=0;lines=[]
    for byte in raw:
        d=(byte-current+128)%256-128;q,r=divmod(abs(d),16);t,u=divmod(r,10)
        ops=('曹草','曹·','草·') if d>=0 else ('操草','操·','草艹')
        lines.append(ops[0]*q+ops[1]*t+ops[2]*u+'·艹');current=byte
    return ('\n'.join(lines)+'\n').encode()
app,small,large,strong,short,consumer,only=[(fix/(n+'.obj')).read_bytes() for n in ('app','small','large','strong','small-strong','consumer','only')]
readonly=(fix/'readonly.obj').read_bytes();function=(fix/'function.obj').read_bytes()
archive=(fix/'common.lib').read_bytes();onlylib=(fix/'only.lib').read_bytes();stronglib=(fix/'strong.lib').read_bytes()
def sym(raw,name):
    so,n=u32(raw,8),u32(raw,12)
    return next(so+18*i for i in range(n) if raw[so+18*i:so+18*i+8].rstrip(b'\0')==name.encode())
assert u16(small,sym(small,'shared')+12)==0 and u32(small,sym(small,'shared')+8)==4
assert u16(large,sym(large,'shared')+12)==0 and u32(large,sym(large,'shared')+8)==16
assert u16(strong,sym(strong,'shared')+12)!=0
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
stdlib=(here/'stdlib-small.cao').read_bytes()
with tempfile.TemporaryDirectory(prefix='cao-llvm-coff-') as td:
    d=Path(td);runner=[];count=0;rejects=0
    if not native:
        h=d/'harness';sp.run(['cc','-O2','-fPIE','-pie',here/'pe-abi-harness.c','-o',h],check=True);runner=[h]
    def run(exe,*a,data=b'',base=None):
        e=dict(env)
        if base:e['CAO_PE_TEST_BASE']=base
        if native:
            with tempfile.TemporaryFile() as stream:
                stream.write(data);stream.seek(0);return sp.run([*runner,exe,*a],stdin=stream,env=e,capture_output=True,timeout=120)
        return sp.run([*runner,exe,*a],input=data,env=e,capture_output=True,timeout=120)
    def tool(name,data,rc=0):
        r=run(dist/(name+'.exe'),data=data)
        assert r.returncode==rc,(name,r.returncode,r.stderr)
        if rc:assert not r.stdout
        return r.stdout
    def execute(image,want,base=None):
        global count
        f=d/'run.exe';f.write_bytes(image)
        r=run(f,base=base);assert r.returncode==want,(want,r.returncode,r.stderr)
        count+=1
    def build(packet):
        carrier=tool('cao-coff-multi-link',packet)
        image=tool('cao-coff-pe-link',carrier)
        assert image==tool('cao-coff-build',packet)
        return image
    orig=build(frame(app,small,large))
    for objs in itertools.permutations((app,small,large)):execute(build(frame(*objs)),69)
    for objs in ((app,small,large,strong),(strong,large,small,app)):execute(build(frame(*objs)),77)
    # Unresolved function references select the two members; the common-only
    # library is selected by an unresolved data symbol, too.
    execute(build(frame(app,archive)),69)
    execute(build(frame(consumer,onlylib)),51)
    assert build(frame(app,small,large,stronglib))==orig
    execute(orig,69)
    # Same storage via an initialized relocated pointer at a nonzero addend.
    relocated=build(frame(app,small,large,aslr=True))
    for base in (None,) if native else (None,'preferred','alternate'):execute(relocated,69,base)
    carrier=tool('cao-coff-multi-link',frame(app,small,large))
    assert carrier[:4]==b'CWP2' and u32(carrier,12)==8 and u32(carrier,16)>=32
    assert u32(carrier,16)-u32(carrier,12)>=16 # common lives in virtual, not file-backed RW.
    common_at=sym(large,'shared')
    raw_data=u32(large,20+40+20)
    # Missing exports, incompatible/short/duplicate strong definitions,
    # malformed size/type, max image overflow and out-of-range addend.
    wrong_type=mut(large,common_at+14,0x20,'H')
    # Large virtual COMMON must also work when an independent relocation page is required.
    for size in (65534,65535,16777219):
        wide=mut(large,common_at+8,size)
        execute(build(frame(app,small,wide)),69)
        rebased=build(frame(app,small,wide,aslr=True))
        for base in (None,) if native else ('preferred','alternate'):execute(rebased,69,base)
    too_big=mut(large,common_at+8,0xffffffff)
    overflow=mut(large,common_at+8,0x7fffffff)
    too_short=mut(large,common_at+8,8)
    wrong_add=mut(large,raw_data,16)
    packets=[frame(app,small),frame(app,large),frame(app,small,large,short),
             frame(app,small,large,strong,strong),frame(app,small,large,readonly),frame(app,small,large,function),frame(app,small,wrong_type),
             frame(app,small,too_big),frame(app,small,overflow),
             frame(app,small,too_short),frame(app,small,wrong_add)]
    for packet in packets:
        for name in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
            tool(name,packet,1);rejects+=1
    # Build a source-emitted managed provider, then introduce an explicit strong
    # definition as a versioned package update and reproduce the old lock.
    request=lambda packet:b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+packet
    lock=tool('cao-coff-lock-author',request(frame(app,large,small)))
    locked=tool('cao-coff-build-stdlib',lock);execute(locked,46)
    # Native registry resolves mixed prebuilt and source-emitter packages.
    reg=d/'registry';lic=(repo/'LICENSE').read_bytes()
    def pack(name,ver,items,source=None,deps=()):
        folder=name+'-'+ver;loc=reg/folder;(loc/'objects').mkdir(parents=True)
        (loc/'LICENSE').write_bytes(lic)
        rows=f'CAO-PACKAGE\t1\npackage\t{name}\t{ver}\nlicense\t{sha(lic)}\n'
        if source:
            (loc/'fragments').mkdir();(loc/'fragments/main.cao').write_bytes(source)
            rows+=f'file\tfragment\tmain\t{sha(source)}\n'
        for key,raw,emit in items:
            if emit:raw=emitter(raw)
            kind,ext=('object-source','.cao') if emit else ('object','.obj')
            (loc/'objects'/(key+ext)).write_bytes(raw);rows+=f'file\t{kind}\t{key}\t{sha(raw)}\n'
        (loc/'cao.package').write_text(rows,newline='\n')
        if deps:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t{v}\n' for x,v in deps),newline='\n')
        return f'package\t{name}\t{ver}\t{folder}\n'
    rows=[pack('app','1.0.0',[('app',app,False)],stdlib,[('small','1.0.0'),('large','^1.0.0')]),
          pack('small','1.0.0',[('small',small,True)]),
          pack('large','1.0.0',[('large',large,True)])]
    def registry():(reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(rows),newline='\n')
    registry();ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
    aa=d/'abi';aa.write_bytes(abi)
    def cmd(*a,want=0):
        r=run(dist/'cao-workspace-build.exe',*a);assert r.returncode==want and not r.stdout,(a,r.returncode,r.stderr)
    dep,lk,out=[d/x for x in ('dep','lock','managed.exe')]
    cmd('--fresh-managed',reg,ws,aa,dep,lk,out);assert lk.read_bytes()==lock and out.read_bytes()==locked
    execute(out.read_bytes(),46)
    rows.append(pack('large','1.1.0',[('large',large,True),('strong',strong,True)]));registry()
    dep2,lk2,out2=[d/x for x in ('dep2','lock2','managed2.exe')]
    cmd('--fresh-managed',reg,ws,aa,dep2,lk2,out2);execute(out2.read_bytes(),54)
    old=d/'old.exe';cmd('--replay',lk,old);assert old.read_bytes()==out.read_bytes();execute(old.read_bytes(),46)
    stale=d/'stale.exe';cmd('--reviewed-managed',reg,ws,aa,dep,lk2,stale,want=1);assert not stale.exists();rejects+=1
    result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,
        'toolchain_object_generator':'LLVM clang 19.1.7 x86_64-pc-windows-msvc -fcommon','empty_path':True,
        'common_size_merge_largest':True,'strong_writable_precedence':True,'zero_fill':True,'alignment':16,
        'bounded_common_addends':True,'runtime_checks':count,'refusals':rejects,'genuine_objects':9,
        'recursive_archive':True,'common_only_archive':True,'explicit_common_does_not_extract':True,
        'aslr':True,'managed_upgrade':[46,54,46],'old_lock_exact':True,'raw_and_managed_exact':True,'first_sha256':sha(orig)}
    if args.receipt:args.receipt.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)
