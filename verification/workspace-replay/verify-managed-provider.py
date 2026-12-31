#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Native manager compiles individually locked packages and constructs provider payload itself."""
import argparse, hashlib, platform, shutil, struct, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
FIX=ROOT/'verification/armrv-trio/fixtures'
EMIT=ROOT/'verification/armrv-pair/emit.py'
ABI=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
P=argparse.ArgumentParser(description=__doc__)
P.add_argument('qemu_bin_dir',type=Path,nargs='?')
P.add_argument('--host-native',action='store_true')
P.add_argument('--suite',type=Path,required=True)
P.add_argument('--target',choices=['arm64','riscv64'])
P.add_argument('--data-only',action='store_true',help='independent RO/RW/BSS data packages and cross-object data relocation')
P.add_argument('--multi-fragment',action='store_true',help='select two distinct fragments from one locked package')
P.add_argument('--auto-large-smoke',action='store_true',help='single application selection and all 15 other objects discovered, classify ABI roles, one real 16-object build')
P.add_argument('--large-chain',action='store_true',help='16 independent packages and cross-object function calls')
P.add_argument('--graph-size',type=int,default=0,help='add metadata-only reachable packages without changing the actually linked object roles')
P.add_argument('--wide-source',nargs=2,type=int,metavar=('OLD_BYTES','NEW_BYTES'),help='pad the selected bundled leaf source to exact sizes; verify CMS1 lengths and locked hashes')
a=P.parse_args()
if a.wide_source and (a.auto_large_smoke or a.multi_fragment or a.data_only):P.error('--wide-source uses the explicit provider fixture')
if a.wide_source and not (65536<=a.wide_source[0]<a.wide_source[1]<=0xffffffff):P.error('invalid wide source sizes')
if a.auto_large_smoke and not a.large_chain:P.error("--auto-large-smoke requires --large-chain")
if a.large_chain and (a.data_only or a.multi_fragment):P.error('--large-chain is a separate fixture')
if a.multi_fragment and not a.data_only:P.error('--multi-fragment requires --data-only')
if not __debug__:P.error('assertions required')
if a.host_native:
    if a.qemu_bin_dir or sys.platform!='linux' or platform.machine() not in ('aarch64','riscv64'):P.error('matching Linux host required')
elif not a.qemu_bin_dir:P.error('supply QEMU directory')
def h(x):return hashlib.sha256(x).hexdigest()
def run(*cmd,inp=b'',ok=True):
    r=subprocess.run(cmd,input=inp,capture_output=True,env={'PATH':'/nonexistent'},timeout=900)
    assert (r.returncode==0 if ok else r.returncode==1),(cmd,r.returncode,r.stderr)
    return r.stdout
def tree(p):return {str(x.relative_to(p)):x.read_bytes() for x in p.rglob('*') if x.is_file()}
def split(data):
    assert data[:4]==b'CMR1'
    off=8;out=[]
    for i in range(struct.unpack_from('<I',data,4)[0]):
        n=struct.unpack_from('<I',data,off)[0];off+=4
        out.append(data[off:off+n]);off+=n
    assert off==len(data)
    return out
def pack(objs):return b'CMR1'+struct.pack('<I',len(objs))+b''.join(struct.pack('<I',len(x))+x for x in objs)
def verify(t,isa,tag,m):
    q=None if a.host_native else a.qemu_bin_dir.resolve()/f'qemu-{isa}'
    def native(*args):return (q,*args) if q else args
    with tempfile.TemporaryDirectory(prefix='cao managed provider ') as tmp:
        d=Path(tmp);sdk=d/'sdk';sdk.mkdir()
        for p in (a.suite.resolve()/t/'g2').iterdir():shutil.copy2(p,sdk/p.name)
        for p in sdk.iterdir():
            if p.name!='compiler':assert p.read_bytes()==(ROOT/f'native-toolchain/experimental/linux-{t}'/p.name).read_bytes()
        entry=native(sdk/'cao-workspace-sdk',*(('--runner',q) if q else ()))
        reg=d/'registry';reg.mkdir();ws=d/'workspace';abi=d/'abi';abi.write_bytes(ABI)
        roles=['app','stdlib','provider','helper1','helper2']
        deps={'app':['stdlib','provider'],'stdlib':[],'provider':['helper1'],'helper1':['helper2'],'helper2':[]}
        base_objs=[(FIX/f'{tag}-app-direct.o').read_bytes(),(FIX/f'{tag}-stdlib.o').read_bytes(),*split((FIX/f'{tag}-provider-bundle-3.cmr').read_bytes())]
        if a.data_only:
            roles=['app','stdlib','provider','helper1','extra','constants','helper2']
            deps={'app':['stdlib','provider'],'stdlib':['helper2'],'provider':['helper1','extra'],
                  'helper1':['constants'],'extra':['constants','helper2'],'constants':['helper2'],'helper2':[]}
            base_objs=[(FIX/f'{tag}-app-data-origin.o').read_bytes(),(FIX/f'{tag}-stdlib-data-origin.o').read_bytes(),
                       *((FIX/f'{tag}-provider-dataonly-{k}.o').read_bytes() for k in ('entry','helper','extra','constants','state'))]
        baseline=89 if a.data_only else 24
        if a.large_chain:
            roles=['app','stdlib','provider']+[f'helper{i}' for i in range(1,14)]
            deps={'app':['stdlib','provider'],'stdlib':[]}
            deps.update({r:roles[j+1:j+2] for j,r in enumerate(roles) if j>=2})
            base_objs=base_objs[:2]+split((FIX/f'{tag}-provider-bundle-14.cmr').read_bytes())
            baseline=35
        leaf_name=roles[-1]
        lic=(ROOT/'LICENSE').read_bytes()
        def package(name,version,obj,folder):
            p=reg/folder;(p/'fragments').mkdir(parents=True);(p/'LICENSE').write_bytes(lic)
            fragment='obj-emit' if a.auto_large_smoke and name!='app' else 'emit'
            src=p/'fragments'/f'{fragment}.cao';raw=d/f'{folder}.o';raw.write_bytes(obj)
            # Only the verifier generates test source fixtures; runtime compiles them independently.
            subprocess.run([sys.executable,EMIT,raw,src],check=True)
            if a.wide_source and name==leaf_name and version in ('1.0.0','1.1.0'):
                n=a.wide_source[version=='1.1.0'];b=src.read_bytes();assert len(b)<=n;src.write_bytes(b+b' '*(n-len(b)))
            (p/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{version}\nlicense\t{h(lic)}\nfile\tfragment\t{fragment}\t{h(src.read_bytes())}\n')
            if deps[name]:
                (p/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{k}\t^1.0.0\n' for k in deps[name]))
            return src.read_bytes()
        extra_graph=[f'meta-{i:04d}' for i in range(max(0,a.graph_size-len(roles)))]
        if extra_graph:deps['app']+=extra_graph
        selections=[(name,'obj-emit' if a.auto_large_smoke and name!='app' else 'emit') for name in roles]
        if a.multi_fragment:
            deps['provider']=['helper1']
            deps['helper1']=['constants','helper2']
            selections[4]=('helper1','extra')
        sources=[]
        for (name,fragment),obj in zip(selections,base_objs):
            if fragment in ('emit','obj-emit'):
                sources.append(package(name,'1.0.0',obj,name))
            else:
                p=reg/name;src=p/'fragments'/f'{fragment}.cao'
                raw=d/f'{fragment}.o';raw.write_bytes(obj)
                subprocess.run([sys.executable,EMIT,raw,src],check=True)
                sources.append(src.read_bytes())
                with (p/'cao.package').open('a') as manifest:
                    manifest.write(f'file\tfragment\t{fragment}\t{h(sources[-1])}\n')
        package_names=list(dict.fromkeys(name for name,entry in selections))
        for i,name in enumerate(extra_graph):
            p=reg/name;(p/'fragments').mkdir(parents=True);(p/'LICENSE').write_bytes(lic)
            src=b' ';(p/'fragments/ordinary.cao').write_bytes(src)
            (p/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\tordinary\t{h(src)}\n')
            if i+1<len(extra_graph):
                (p/'cao.deps').write_text(f'CAO-DEPS\t1\nrequire\t{extra_graph[i+1]}\t1.0.0\n')
        package_names+=extra_graph
        registry='CAO-REGISTRY\t1\n'+''.join(f'package\t{name}\t1.0.0\t{name}\n' for name in package_names)
        (reg/'cao.registry').write_text(registry)
        text=('CAO-OBJECT-WORKSPACE' if a.auto_large_smoke else 'CAO-WORKSPACE')+'\t1\nrequire\tapp\t^1.0.0\n'+''.join(f'use\t{name}\tfragment\t{entry}\n' for name,entry in (selections[:1] if a.auto_large_smoke else selections))
        ws.write_text(text)
        def fresh(out,ok=True):run(*entry,'--fresh',sdk,reg,ws,abi,out,ok=ok)
        def replay(lock,out,ok=True):run(*entry,'--replay',sdk,reg,ws,lock,out,ok=ok)
        def approved(lock,out,ok=True):run(*entry,'--build-locked',sdk,reg,ws,lock,abi,out,ok=ok)
        def oracle(out,want,ver,ss,oo):
            lock=(out/'cao.resolved').read_bytes()
            assert sum(x.startswith(b'package\t') for x in lock.splitlines())==len(package_names)
            assert f'package\t{leaf_name}\t{ver}\t'.encode() in lock
            for (name,entry),src in zip(selections,ss):
                assert any(line.startswith(f'use\t{name}\t'.encode()) and line.endswith(f'\tfragment\t{entry}\t{h(src)}'.encode()) for line in lock.splitlines())
            if a.multi_fragment:
                assert sum(line.startswith(b'package\thelper1\t') for line in lock.splitlines())==1
            rec=(out/'provider.cbl3').read_bytes()
            magic,arch,role,sl,al,ol=struct.unpack_from('<4sIIIII',rec)
            assert (magic,arch,role)==(b'CBL3',m,3)
            order=[2]+sorted(range(3,len(ss)),key=selections.__getitem__) if a.auto_large_smoke else list(range(2,len(ss)))
            source=b'CMS1'+struct.pack('<I',len(ss)-2)+b''.join(struct.pack('<I',len(ss[i]))+h(ss[i]).encode() for i in order)
            obj=pack([oo[i] for i in order])
            if a.auto_large_smoke:
                rows=[x.decode().split('\t') for x in lock.splitlines() if x.startswith(b'use\t')]
                assert [(x[1],x[4]) for x in rows]==selections[:1]+sorted(selections[1:])
            assert (sl,al,ol)==(len(source),len(ABI),len(obj))
            assert rec[24:216]==b''.join(h(x).encode() for x in (source,ABI,obj))
            assert rec[216:]==source+ABI+obj
            assert run(*native(out/'app'),inp=struct.pack('<HH',9,10))==struct.pack('<H',want)
            overflow=subprocess.run(native(out/'app'),input=struct.pack('<HH',65535,1),capture_output=True,env={'PATH':'/nonexistent'})
            assert overflow.returncode==6 and not overflow.stdout
        start=d/'first';fresh(start);oracle(start,baseline,'1.0.0',sources,base_objs)
        first=tree(start)
        print(t,len(package_names),'independent packages,',len(selections),'independent fragments, native CMR1 and CMS1 lock matched, output',baseline,flush=True)
        if a.auto_large_smoke:
            print(t,'one explicit app, 15 discovered objects, automatic roles and sorted extras; 16-object executable ran',flush=True)
            return
        # Upgrade only the last independently versioned package. Other package sources/versions remain unchanged.
        leaf=bytearray(base_objs[-1]);sh=struct.unpack_from('<Q',leaf,40)[0]
        ss=[struct.unpack_from('<IIQQQQIIQQ',leaf,sh+i*64) for i in range(struct.unpack_from('<H',leaf,60)[0])]
        if a.data_only:
            data=[x for x in ss if x[1:3]==(1,3) and x[5]];assert len(data)==1
            at=data[0][4];assert struct.unpack_from('<I',leaf,at)[0]==11
            struct.pack_into('<I',leaf,at,12)
        else:
            code=[x for x in ss if x[1:3]==(1,6) and x[5]];assert len(code)==1
            at=code[0][4];word=struct.unpack_from('<I',leaf,at)[0];assert word==(0x11000c00 if m==183 else 0x00350513)
            struct.pack_into('<I',leaf,at,word+(0x400 if m==183 else 0x100000))
        new_src=package(leaf_name,'1.1.0',bytes(leaf),'leaf-next')
        upgraded_sources=sources[:-1]+[new_src];upgraded_objs=base_objs[:-1]+[bytes(leaf)]
        reg_next=registry+f'package\t{leaf_name}\t1.1.0\tleaf-next\n'
        (reg/'cao.registry').write_text(reg_next)
        next_out=d/'next';fresh(next_out);oracle(next_out,baseline+1,'1.1.0',upgraded_sources,upgraded_objs)
        before=tree(next_out);assert tree(start)==first
        replayed=d/'replay';replay(next_out,replayed);assert tree(replayed)=={k:v for k,v in before.items() if not k.endswith('.cbl3')}
        old=d/'locked-old';approved(start,old);assert tree(old)==first
        print(t,'upgrade only '+leaf_name,baseline,'->',baseline+1,'byte-identical replay and old-lock rebuild',baseline,flush=True)
        bad=d/'bad';damaged=d/'damaged';shutil.copytree(next_out,damaged)
        rec=bytearray((damaged/'provider.cbl3').read_bytes());rec[-1]^=1;(damaged/'provider.cbl3').write_bytes(rec)
        replay(damaged,bad,ok=False);assert not bad.exists()
        # A fresh, valid package/lock that supplies no required helper2 symbol.
        old_symbol,new_symbol=(b'provider_state\0',b'provider_statz\0') if a.data_only else ((leaf_name+'\0').encode(),(leaf_name[:-1]+'Z\0').encode())
        broken=bytes(leaf).replace(old_symbol,new_symbol);assert broken!=bytes(leaf)
        package(leaf_name,'1.2.0',broken,'leaf-bad')
        (reg/'cao.registry').write_text(reg_next+f'package\t{leaf_name}\t1.2.0\tleaf-bad\n')
        fresh(bad,ok=False);assert not bad.exists()
        # Duplicate selected package and reordered lock are refused.
        ws.write_text(text+f'use\t{leaf_name}\tfragment\temit\n')
        approved(next_out,bad,ok=False);assert not bad.exists()
        left,right=roles[-2:]
        row=lambda k:f'use\t{k}\tfragment\temit\n'
        ws.write_text(text.replace(row(left)+row(right),row(right)+row(left)))
        approved(next_out,bad,ok=False);assert not bad.exists()
        if a.multi_fragment:
            same1='use\thelper1\tfragment\temit\n'
            same2='use\thelper1\tfragment\textra\n'
            ws.write_text(text.replace(same1+same2,same2+same1))
            approved(next_out,bad,ok=False);assert not bad.exists()
            ws.write_text(text+same2)
            approved(next_out,bad,ok=False);assert not bad.exists()
        ws.write_text(text)
        if a.wide_source:
            src=reg/'leaf-next/fragments/emit.cao';original=src.read_bytes();assert len(original)==a.wide_source[1]
            src.write_bytes(original[:-1]+b'\n');approved(next_out,bad,ok=False);assert not bad.exists();src.write_bytes(original)
            print(t,'exact CMS1 source lengths',*a.wide_source,'and same-size source tamper refused',flush=True)
        assert tree(next_out)==before and tree(start)==first and not list(d.glob('*.cao-replay.*'))
        print(t,'corrupt member, missing export, duplicate package and changed order rejected without outputs',flush=True)
pairs=[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)]
if a.target:pairs=[x for x in pairs if x[0]==a.target]
if a.host_native:pairs=[x for x in pairs if x[1]==platform.machine()]
assert pairs
with ThreadPoolExecutor(len(pairs)) as pool:list(pool.map(lambda x:verify(*x),pairs))
