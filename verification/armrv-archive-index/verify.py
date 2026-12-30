#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual native archive classification, locking, ordinal selection and workspace replay."""
import argparse, hashlib, json, os, shutil, struct, subprocess as sp, tempfile, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'verification/armrv-wide-object'))
from fixtures import members,pack,archive
sys.path.insert(0,str(root/'verification/armrv-wide-cmr1'))
from emit import source
p=argparse.ArgumentParser();p.add_argument('qemu',type=Path);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--receipt',type=Path,required=True);p.add_argument('--managed',action='store_true');p.add_argument('--target',choices=('arm64','riscv64'));a=p.parse_args();assert __debug__
fix=root/'verification/armrv-trio/fixtures'
abi=b'cao-abi-v2\nnumber.uadd(u16,u16)->u16;status=u16\nprovider(u16)->u16\n'
env={'PATH':'/nonexistent'};h=lambda x:hashlib.sha256(x).hexdigest()
def loop(record,n):
    # The outer counter lives one cell left of the emitter, which restores
    # its own pointer after its zero-run loops. Identical ar members may have
    # identical names; neither archive index metadata nor filename is trusted.
    code='';section=source(record).decode().strip()
    while n:
        k=min(255,n);n-=k
        code+='··'+'曹草'*(k//16)+'草·'*(k%16)+'？草艹草··'+section+'艹艹草艹？？'
    return code
def repeated_archive(dead,leaf,helper,n,bsd=False):
    prefix=archive([leaf],bsd)
    body=archive([dead],bsd)[8:]
    suffix=archive([helper],bsd)[8:]
    raw=prefix+body*n+suffix
    src=(source(prefix).decode().strip()+loop(body,n)+'··'+source(suffix).decode().strip()+'\n').encode()
    return raw,src
def verify(spec):
    t,isa,tag,m=spec;q=a.qemu.resolve()/('qemu-'+isa)
    tool=root/f'native-toolchain/experimental/linux-{t}/cao-prel-link-trio'
    old=a.baseline.resolve()/f'{t}-trio'
    def run(exe,*args,data=b'',rc=0):
        r=sp.run([q,exe,*args],input=data,capture_output=True,env=env,timeout=2400)
        assert r.returncode==rc,(t,exe,args,r.returncode,rc,r.stderr[:200])
        if rc:assert not r.stdout
        return r.stdout
    def author(tool,role,raw,rc=0,src=b'archive-index-test'):
        parts=src,abi,raw
        req=struct.pack('<4sIII',b'CBI3',*map(len,parts))+b''.join(parts)
        got=run(tool,'--author-'+('app','stdlib','provider')[role-1],data=req,rc=rc)
        if not rc:assert got==struct.pack('<4sIIIII',b'CBL3',m,role,*map(len,parts))+b''.join(h(x).encode() for x in parts)+b''.join(parts)
        return got
    app=(fix/f'{tag}-app-direct.o').read_bytes();std=(fix/f'{tag}-stdlib.o').read_bytes();provider,helper,leaf=members((fix/f'{tag}-provider-bundle-3.cmr').read_bytes())
    dead=helper.replace(b'helper1\0',b'unused1\0').replace(b'helper2\0',b'missing\0');assert dead!=helper
    direct=author(tool,1,app)+author(tool,2,std)
    ref=run(tool,data=direct+author(tool,3,pack([provider,helper,leaf])))
    assert ref==run(old,data=direct+author(old,3,pack([provider,helper,leaf])))
    rows=[];forms=[]
    for bsd in (False,True):
        for count in (16,17,32,33,64,65,128,257):
            raw,src=repeated_archive(dead,leaf,helper,count-2,bsd)
            assert run(tool,'--classify',data=raw)==b'\x04'
            frame=author(tool,3,pack([provider,raw]));got=run(tool,data=direct+frame);assert got==ref
            if count<=64:
                assert run(old,'--classify',data=raw)==b'\x04'
                assert author(old,3,pack([provider,raw]))==frame
                assert run(old,data=direct+frame)==ref
            elif count==65:
                run(old,'--classify',data=raw,rc=1);author(old,3,pack([provider,raw]),rc=1)
            rows.append({'format':'bsd' if bsd else 'gnu','members':count,'archive_bytes':len(raw),'exact_image':True,'source_bytes':len(src)})
            if count==65 and not bsd:forms.append((raw,src))
        # Member 65 is malformed, even if not needed by any selected object.
        raw=archive([leaf,helper,*([dead]*62),b'X'+dead[1:]],bsd)
        run(tool,'--classify',data=raw,rc=1);author(tool,3,pack([provider,raw]),rc=1)
    # Total archive candidates exceed 64 across two separate containers.
    left=archive([leaf]+[dead]*63,False);right=archive([dead]*63+[helper],True)
    frame=author(tool,3,pack([provider,left,right]));assert run(tool,data=direct+frame)==ref
    author(old,3,pack([provider,left,right]),rc=1)
    # Strong duplicate definition order and explicit-object preference.
    changed=bytearray(leaf)
    sh=struct.unpack_from('<Q',leaf,40)[0]
    secs=[struct.unpack_from('<IIQQQQIIQQ',leaf,sh+64*j) for j in range(struct.unpack_from('<H',leaf,60)[0])]
    at=next(x[4] for x in secs if x[1:3]==(1,6) and x[5])
    word=struct.unpack_from('<I',leaf,at)[0]
    assert word==(0x11000c00 if m==183 else 0x00350513)
    struct.pack_into('<I',changed,at,word+(0x400 if m==183 else 0x100000))
    changed=bytes(changed)
    raw=archive([leaf,changed,helper]+[dead]*65)
    assert run(tool,data=direct+author(tool,3,pack([provider,raw])))==ref
    alternate=run(tool,data=direct+author(tool,3,pack([provider,archive([changed,leaf,helper]+[dead]*65)])))
    assert alternate!=ref and alternate==run(tool,data=direct+author(tool,3,pack([provider,helper,changed])))
    assert run(tool,data=direct+author(tool,3,pack([provider,helper,leaf,raw])))==ref
    missing=archive([helper]+[dead]*65)
    run(tool,data=direct+author(tool,3,pack([provider,missing])),rc=1)
    stale=bytearray(frame);stale[-1]^=1;run(tool,data=direct+stale,rc=1)
    # Independently named data-only exports and code that imports them;
    # one member has several keys of different lengths. Selection order
    # remains identical to the previous linker for a short archive.
    da=(fix/f'{tag}-app-data-origin.o').read_bytes();ds=(fix/f'{tag}-stdlib-data-origin.o').read_bytes()
    objects=[(fix/f'{tag}-provider-dataonly-{x}.o').read_bytes() for x in ('entry','helper','extra','constants','state')]
    dp=author(tool,1,da)+author(tool,2,ds)
    small=pack([objects[0],archive(objects[1:])]);wide=pack([objects[0],archive([*([dead]*65),*objects[1:]])])
    data_image=run(tool,data=dp+author(tool,3,small))
    assert data_image==run(old,data=dp+author(old,3,small))
    assert data_image==run(tool,data=dp+author(tool,3,wide))
    result={'target':t,'current_link_sha256':h(tool.read_bytes()),'baseline_link_sha256':h(old.read_bytes()),'rows':rows,'cross_archive_128':True,'malformed_late_and_stale_refused':True,'missing_refused':True,'exact_image_sha256':h(ref),'multi_key_code_data_archive_sha256':h(data_image),'managed':False}
    with tempfile.TemporaryDirectory(prefix='cao-archive-index-') as td:
        d=Path(td);exe=d/'app';exe.write_bytes(ref);exe.chmod(0o700)
        assert run(exe,data=struct.pack('<HH',9,10))==struct.pack('<H',24)
        other=d/'alternate';other.write_bytes(alternate);other.chmod(0o700)
        assert run(other,data=struct.pack('<HH',9,10))==struct.pack('<H',25)
        di=d/'data-image';di.write_bytes(data_image);di.chmod(0o700)
        assert run(di,data=struct.pack('<HH',9,10))==struct.pack('<H',89)
        run(exe,data=struct.pack('<HH',65535,1),rc=6)
        if a.managed:
            raw,src=forms[0];dist=tool.parent;sdk=d/'sdk';sdk.mkdir();reg=d/'registry';reg.mkdir()
            for name in ('cao-workspace-sdk','cao-workspace-build','cao-workspace-replay','cao-workspace-integrity','cao-workspace-range','cao-prel-link-trio'):
                shutil.copy2(dist/name,sdk/name)
            shutil.copy2(root/f'bootstrap/linux-{t}/cao',sdk/'compiler')
            def pkg(name,src,dep=(),fragment='obj-emit'):
                loc=reg/name;(loc/'fragments').mkdir(parents=True);lic=(root/'LICENSE').read_bytes();(loc/'LICENSE').write_bytes(lic)
                (loc/'fragments'/f'{fragment}.cao').write_bytes(src)
                (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(lic)}\nfile\tfragment\t{fragment}\t{h(src)}\n')
                if dep:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+''.join(f'require\t{x}\t1.0.0\n' for x in dep))
            pkg('app',source(app),('stdlib','provider'),'app');pkg('stdlib',source(std));pkg('provider',source(provider),('archive',));pkg('archive',src)
            (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(f'package\t{x}\t1.0.0\t{x}\n' for x in ('app','stdlib','provider','archive')))
            ws=d/'workspace';ws.write_text('CAO-OBJECT-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tapp\n');contract=d/'abi';contract.write_bytes(abi)
            entry=sdk/'cao-workspace-sdk';out=d/'fresh'
            run(entry,'--runner',q,'--fresh',sdk,reg,ws,contract,out)
            assert (out/'app').read_bytes()==ref;assert run(out/'app',data=struct.pack('<HH',9,10))==struct.pack('<H',24)
            record=(out/'provider.cbl3').read_bytes();sl,al,ol=struct.unpack_from('<III',record,12)
            assert record[216+sl+al:]==pack([provider,raw]);assert record[216:220]==b'CMS1';assert record[152:216]==h(pack([provider,raw])).encode()
            replay=d/'replay';run(entry,'--runner',q,'--replay',sdk,reg,ws,out,replay)
            assert (replay/'app').read_bytes()==ref
            # Existing caolib's public CBL3 interface takes three explicit
            # role sources, unlike the native auto-discovery workspace.
            # Feed a composite emitter using exactly the same archive bytes.
            (reg/'archive/fragments/obj-emit.cao').write_bytes(src+b'\n')
            reject=d/'reject';run(entry,'--runner',q,'--replay',sdk,reg,ws,out,reject,rc=1);assert not reject.exists()
            (reg/'archive/fragments/obj-emit.cao').write_bytes(src)
            print(t,'native fresh, reviewed replay and tamper refusal exact',flush=True)
            bundle_raw=pack([provider,raw])
            header=bundle_raw[:-len(raw)]
            composite=(source(header).decode().strip()+'··'+src.decode()).encode()
            provider_dir=reg/'provider'
            (provider_dir/'fragments/bundle.cao').write_bytes(composite)
            manifest=provider_dir/'cao.package'
            contents=manifest.read_text();at=contents.index('file\tfragment')
            manifest.write_text(contents[:at]+f'file\tfragment\tbundle\t{h(composite)}\n'+contents[at:])
            explicit=d/'explicit'
            explicit.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nuse\tapp\tfragment\tapp\nuse\tstdlib\tfragment\tobj-emit\nuse\tprovider\tfragment\tbundle\n')
            mgr=root/'linux-x64/caolib';lock=d/'dep'
            def host(*args,rc=0):
                r=sp.run([mgr,*args],capture_output=True,env=env,timeout=2400);assert r.returncode==rc,(t,args,r.returncode,r.stderr[:300])
            host('deps-lock',reg,explicit,lock)
            dest=d/'mgr';host('deps-exe',reg,explicit,lock,root,dest,'--armrv-author',f'linux-{t}',contract,'--runner',q);assert dest.read_bytes()==ref
            records=[]
            for role,raw_obj,sc in ((1,app,source(app)),(2,std,source(std)),(3,bundle_raw,composite)):
                rec=d/f'record-{role}';rec.write_bytes(author(tool,role,raw_obj,src=sc));records.append(rec)
            dest=d/'mgr-reviewed';host('deps-exe',reg,explicit,lock,root,dest,'--armrv-objects',f'linux-{t}',*records,'--runner',q);assert dest.read_bytes()==ref
            result.update(managed=True,managed_members=65,exact_archive_and_cms1=True,manager_author=True,manager_reviewed=True,reviewed_replay=True,tamper_no_output=True)

    print(json.dumps(result),flush=True);return result
specs=[('arm64','aarch64','arm',183),('riscv64','riscv64','rv',243)];specs=[s for s in specs if not a.target or s[0]==a.target]
with ThreadPoolExecutor(max_workers=len(specs)) as ex:rows=list(ex.map(verify,specs))
a.receipt.write_text(json.dumps({'schema':'cao-armrv-archive-index-v1','targets':rows},indent=2)+'\n')
