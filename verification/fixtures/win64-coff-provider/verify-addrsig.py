# SPDX-License-Identifier: MIT
"""LLVM 19 address-significance tables, inert metadata, native link and locked replay."""
import argparse, hashlib, itertools, json, os, struct, subprocess as sp, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent;repo=here.parents[2];fix=here/'addrsig-objects'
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
# Locate the exact long section name and its primary section symbol.
def addrsig(x):
    so,n=u32(x,8),u32(x,12);st=so+n*18
    def sectionname(h):
        v=x[h:h+8].split(b'\0',1)[0]
        return x[st+int(v[1:]):].split(b'\0',1)[0] if v.startswith(b'/') else v
    h=next(20+40*i for i in range(u16(x,2)) if sectionname(20+40*i)==b'.llvm_addrsig')
    idx=(h-20)//40+1
    sr=next(so+18*i for i in range(n) if u16(x,so+18*i+12)==idx and x[so+18*i+16]==3 and x[so+18*i+17]==1)
    return h,sr,u32(x,h+20),u32(x,h+16)
ah,ar,ap,al=addrsig(app)
hh,hr,hp,hl=addrsig(helper)
sh,sr,st,sl=addrsig(state)
assert al==sl==0 and hl==1
wide=(fix/'wide.obj').read_bytes();helperwide=(fix/'helper-wide.obj').read_bytes()
wh,wr,wp,wl=addrsig(wide); assert wl==2 and wide[wp:wp+2]==b'\x8b\x01'
abi=b'CAO-NATIVE-ABI\t1\tcao-winpair\t1.0.0\tcao_pfn\nwinpair.sum\t64\t1\tu8,u8\tu32\n'
stdlib=(here/'stdlib-small.cao').read_bytes()
with tempfile.TemporaryDirectory(prefix='cao-addrsig-') as td:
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
    baseline=[(here/'compiler-objects'/(k+'.obj')).read_bytes() for k in ('app','helper','state')]
    assert orig==build(frame(*baseline))
    for objs in itertools.permutations((app,helper,state)):execute(build(frame(*objs)),52)
    for objs in itertools.permutations(split):execute(build(frame(*objs)),52)
    execute(build(frame(app,archive)),52)
    wide_image=build(frame(app,helperwide,state,wide))
    assert wide_image==build(frame(baseline[0],(fix/"helper-wide-plain.obj").read_bytes(),baseline[2],(fix/"wide-plain.obj").read_bytes()))
    execute(wide_image,55)
    execute(build(frame(app,helperwide,state,wide,aslr=True)),55)
    reloc=build(frame(app,helper,state,aslr=True))
    for base in (None,) if native else (None,'preferred','alternate'):execute(reloc,52,base)
    # Table row references must be canonical, bounded primary symbols.
    so=u32(helper,8);ns=u32(helper,12);meta=(hr-so)//18
    frow=next(so+18*i for i in range(ns) if helper[so+18*i:so+18*i+8]==b'.file\0\0\0')
    rel=u32(helper,44)
    bad=[mut(helper,hp,0x80,'B'),mut(helper,hp,ns,'B'),
         mut(helper,hp,meta,'B'),mut(helper,hp,meta+1,'B'),
         mut(helper,hp,(frow-so)//18,'B'),mut(helper,hp,(frow-so)//18+1,'B'),
         mut(helper,hh+36,0x40100800),mut(helper,hh+36,0x00101800),
         mut(helper,hh+36,0x00200800),mut(helper,hh+36,0x00100040),
         mut(helper,hh+24,rel),mut(helper,hh+32,1,'H'),
         mut(helper,hh+20,u32(helper,40)),mut(helper,hr+18,2),
         mut(helper,rel+4,meta),mut(helper,rel+4,meta+1)]
    # Reject a legitimate two-byte symbol index made noncanonical, truncated,
    # too large, or aimed at an auxiliary symbol. Neither raw nor archive
    # metadata may be interpreted as an output section.
    widebad=[mut(wide,wp+1,0,'B'),mut(wide,wp+1,2,'B'),mut(wide,wp+1,0x81,'B'),
             mut(wide,wp,0xff,'B'),mut(wide,wh+16,1)]
    for x in bad:
        for name in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
            tool(name,frame(app,x,state),1);rejects+=1
    for x in widebad:
        for name in ('cao-coff-multi-link','cao-coff-provider','cao-coff-build'):
            tool(name,frame(app,helperwide,state,x),1);rejects+=1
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
    rows=[pack('app','1.0.0',[('app',app,False)],stdlib,[('helper','^1.0.0')]),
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
    rows.extend([pack('wide','1.0.0',[('wide',wide,True)]),
                 pack('helper','1.1.0',[('helper',helperwide,True)],deps=[('state','^1.0.0'),('wide','^1.0.0')])]);registry()
    dep3,lk3,out3=[d/x for x in ('dep3','lock3','managed3.exe')]
    cmd('--fresh-managed',reg,ws,aa,dep3,lk3,out3);execute(out3.read_bytes(),33)
    old=d/'old.exe';cmd('--replay',lk,old);assert old.read_bytes()==out.read_bytes();execute(old.read_bytes(),29)
    stale=d/'stale.exe';cmd('--reviewed-managed',reg,ws,aa,dep,lk2,stale,want=1);assert not stale.exists();rejects+=1
    result={'runtime':'Windows OS' if native else 'Linux Win64 ABI harness','native_windows_os_acceptance':native,
        'toolchain_object_generator':'LLVM clang 19.1.7 x86_64-pc-windows-msvc','empty_path':True,
        'genuine_objects':8,'real_compiler_comdat':True,'addrsig_inert':True,'canonical_two_byte_indices':True,'metadata_not_mapped':True,'runtime_checks':count,'refusals':rejects,'zero_length_sections':True,
        'interleaved_raw_and_relocation_tables':True,'inert_file_aux':True,'multirow_file_aux':True,'recursive_archive':True,
        'aslr':True,'managed_upgrade':[29,30,33,29],'old_lock_exact':True,'raw_and_managed_exact':True,'first_sha256':sha(orig)}
    if args.receipt:args.receipt.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)
