# SPDX-License-Identifier: MIT
"""Unmodified LLVM 19 COFF contributions, native link and locked replay."""
import argparse, hashlib, itertools, json, os, struct, subprocess as sp, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent;repo=here.parents[2];fix=here/'compiler-objects'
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
app,helper,state=[(fix/(k+'.obj')).read_bytes() for k in ('app','helper','state')]
archive=(fix/'dependency.lib').read_bytes()
split=[(fix/(k+'-split.obj')).read_bytes() for k in ('app','helper','state')]
assert u16(helper,2)==3 and u32(helper,36)>0
# LLVM emits text bytes, then its relocation table, then initialized data.
assert u32(helper,44)<u32(helper,80) and u32(helper,80)<u32(helper,84)
assert u32(app,76)==0 and u32(app,116)==0 and u32(state,36)==0
# Locate inert FILE metadata by its primary COFF row.
def file_symbol(x):
    so,n=u32(x,8),u32(x,12)
    return next(so+18*i for i in range(n) if x[so+18*i:so+18*i+8]==b'.file\0\0\0')
assert app[file_symbol(app)+17]==2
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
    orig=build(frame(app,helper,state))
    for objs in itertools.permutations((app,helper,state)):
        execute(build(frame(*objs)),52)
    # Genuine compiler function/data section mode includes NODUPLICATES
    # COMDATs and repeated section names, plus empty default sections.
    for objs in itertools.permutations(split):execute(build(frame(*objs)),52)
    execute(build(frame(app,split[1],state)),52)
    # Real GNU archive stores the state member before helper. Recursive
    # extraction must still identify the two independent LLVM objects.
    execute(build(frame(app,archive)),52)
    reloc=build(frame(app,helper,state,aslr=True))
    for base in (None,) if native else (None,'preferred','alternate'):execute(reloc,52,base)
    # Repack the exact payload with zero padding before the symbol table,
    # preserving all section addresses; nonzero padding must reject.
    so=u32(helper,8);padded=mut(helper[:so]+bytes(8)+helper[so:],8,so+8)
    assert build(frame(app,padded,state))==orig
    execute(orig,52)
    frow=file_symbol(helper)
    textrel=u32(helper,44);dataptr=u32(helper,80);drel=u32(helper,84)
    bad=[mut(helper,80,textrel),mut(helper,84,dataptr),mut(helper,44,20),
         mut(helper,80,so-4),mut(helper,120,textrel+1), # empty BSS raw pointer
         mut(helper,frow+12,0,'H'),mut(helper,frow+17,0,'B'),
         mut(helper,frow+17,5,'B'),mut(helper,textrel+4,(frow-so)//18),
         mut(helper,textrel+4,(frow-so)//18+1),
         mut(padded,so,1,'B'),mut(helper,116,4)]
    # Bad COFF row/region never becomes a publishable carrier or PE.
    for x in bad:
        for name in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
            tool(name,frame(app,x,state),1);rejects+=1
    # Ordinary locked application (stdlib source + genuine compiled provider).
    request=lambda packet:b'CWA1'+struct.pack('<II',len(stdlib),len(abi))+stdlib+abi+packet
    lock=tool('cao-coff-lock-author',request(frame(app,helper,state)))
    locked=tool('cao-coff-build-stdlib',lock)
    execute(locked,29)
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
    rows=[pack('app','1.0.0',[('app',app,False)],stdlib,[('helper','1.0.0')]),
          pack('helper','1.0.0',[('helper',helper,True)],deps=[('state','^1.0.0')]),
          pack('state','1.0.0',[('state',state,True)])]
    def registry():(reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(rows),newline='\n')
    registry();ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tmain\n',newline='\n')
    aa=d/'abi';aa.write_bytes(abi)
    def cmd(*a,want=0):
        r=run(dist/'cao-workspace-build.exe',*a);assert r.returncode==want and not r.stdout,(a,r.returncode,r.stderr)
    dep,lk,out=[d/x for x in ('dep','lock','managed.exe')]
    cmd('--fresh-managed',reg,ws,aa,dep,lk,out);assert lk.read_bytes()==lock and out.read_bytes()==locked
    execute(out.read_bytes(),29)
    changed=mut(state,u32(state,80),8)
    rows.append(pack('state','1.1.0',[('state',changed,True)]));registry()
    dep2,lk2,out2=[d/x for x in ('dep2','lock2','managed2.exe')]
    cmd('--fresh-managed',reg,ws,aa,dep2,lk2,out2);execute(out2.read_bytes(),30)
    old=d/'old.exe';cmd('--replay',lk,old);assert old.read_bytes()==out.read_bytes();execute(old.read_bytes(),29)
    stale=d/'stale.exe';cmd('--reviewed-managed',reg,ws,aa,dep,lk2,stale,want=1);assert not stale.exists();rejects+=1
    result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,
        'toolchain_object_generator':'LLVM clang 19.1.7 x86_64-pc-windows-msvc','empty_path':True,
        'genuine_objects':6,'real_compiler_comdat':True,'runtime_checks':count,'refusals':rejects,'zero_length_sections':True,
        'interleaved_raw_and_relocation_tables':True,'inert_file_aux':True,'multirow_file_aux':True,'recursive_archive':True,
        'aslr':True,'managed_upgrade':[29,30,29],'old_lock_exact':True,'raw_and_managed_exact':True,'first_sha256':sha(orig)}
    if args.receipt:args.receipt.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)
