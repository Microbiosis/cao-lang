#!/usr/bin/env python3
"""Native package author, pinned install and replay above fixed historic sizes."""
import argparse,hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('sdk',type=Path);p.add_argument('--manager',type=Path,required=True)
p.add_argument('--runner',type=Path);p.add_argument('--arch',choices=['x64','arm64','riscv64'],default='x64')
p.add_argument('--receipt',type=Path,required=True)
p.add_argument('--registry-over',action='store_true',help='exercise former 128 MiB registry byte cap')
a=p.parse_args()
sdk=a.sdk.resolve();manager=a.manager.resolve();q=a.runner.resolve() if a.runner else None
pack=sdk/'cao-package-pack';replay=sdk/'cao-workspace-replay'
integrity=sdk/('cao-integrity' if a.arch=='x64' else 'cao-workspace-integrity')
env={'PATH':'/nonexistent'}
def sha(x):return hashlib.sha256(x).hexdigest()
def native(exe,*args,ok=True,wrap=False,timeout=240):
    argv=([q,exe,'--runner',q] if q and wrap else [q,exe] if q else [exe])+list(args)
    r=subprocess.run([str(x) for x in argv],env=env,capture_output=True,timeout=timeout)
    assert (r.returncode==0)==ok,(argv,r.returncode,r.stderr[-500:])
    return r
def mgr(*args):
    r=subprocess.run([str(x) for x in ([q,manager] if q else [manager])+list(args)],env=env,capture_output=True,timeout=240)
    assert r.returncode==0,(args,r.returncode,r.stderr)
    return r
rows={}
with tempfile.TemporaryDirectory() as td:
    d=Path(td);pkg=d/'pkg';(pkg/'fragments').mkdir(parents=True)
    (pkg/'LICENSE').write_bytes(b'MIT\n')
    index=pkg/'cao.index';index.write_text('CAO-INDEX\t1\npackage\tcao-wide\t1.0.0\nfile\tfragment\tapp\n')
    source=pkg/'fragments/app.cao';manifest=pkg/'cao.package'
    # Every possible byte alignment at 16KiB and a token spanning a chunk boundary.
    for n in (262144,262145):
        raw=b' '*(16384-2)+'？草？？'.encode()+b' '*(n-(16384-2)-12-len('草·？艹'.encode()))+'草·？艹'.encode()
        assert len(raw)==n
        source.write_bytes(raw);manifest.unlink(missing_ok=True)
        native(pack,sdk,pkg,index,manifest,wrap=True);other=d/'oracle';other.unlink(missing_ok=True)
        mgr('pack',pkg,index,other);assert other.read_bytes()==manifest.read_bytes()
        rows[f'fragment_{n}']=sha(raw)
    license=b'MIT\n'+b' '*(1100000-4);(pkg/'LICENSE').write_bytes(license)
    # Large straight payload, valid loops crossing chunk boundaries; no
    # machine-code blowup in the ordinary compiler case.
    raw=b' '*(4*1024*1024+16381)+'？草？？ 草·？艹'.encode()
    source.write_bytes(raw);manifest.unlink()
    native(pack,sdk,pkg,index,manifest,wrap=True);other.unlink();mgr('pack',pkg,index,other)
    assert manifest.read_bytes()==other.read_bytes()
    pin=sha(manifest.read_bytes());installed=d/'install'
    native(pack,'--install',sdk,pkg,installed,pin,'-',wrap=True)
    assert (installed/'fragments/app.cao').read_bytes()==raw and (installed/'LICENSE').read_bytes()==license
    native(pack,'--install',sdk,pkg,installed,pin,'-',wrap=True,ok=False)
    reg=d/'registry'
    native(pack,'--registry',sdk,reg,pkg,pin,'-',wrap=True)
    assert (reg/'pkg-000/fragments/app.cao').read_bytes()==raw
    plan=d/'plan';native(replay,'--author',integrity,plan,source,wrap=True)
    assert (plan/'000.cao').read_bytes()==raw
    assert (plan/'build.csp').read_text()=='CSP1\n'+sha(raw)+'\n'
    rows['wide_source']={'bytes':len(raw),'sha256':sha(raw),'license_bytes':len(license),'native_pack_matches_manager':True,'native_install_registry_author_exact':True}
    if a.arch=='x64':
        output=d/'out.cao'
        native(replay,'--compose-source',integrity,plan/'build.csp',plan,output)
        assert output.read_bytes()==raw
        native(replay,'--compose-source',integrity,plan/'build.csp',plan,output,ok=False)
        rows['compose_source_exact']=True
        # Same actual package can go through native workspace source build.
        ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tcao-wide\t1.0.0\nuse\tcao-wide\tfragment\tapp\n')
        result=d/'bld'
        native(sdk/'cao-workspace-build','--sdk-range',sdk,reg,ws,result)
        result2=d/'replay-build';native(sdk/'cao-workspace-build','--sdk-locked',sdk,reg,ws,result/'cao.resolved',result2)
        assert (result/'app').read_bytes()==(result2/'app').read_bytes()
        assert native(result/'app').stdout==b'1\n'
        rows['native_workspace_build_replay']=True
    else:
        # Target replay with ordinary compiler (not the bound linker).
        result=d/'app';native(replay,sdk/'compiler',integrity,plan/'build.csp',plan,result,wrap=True)
        assert native(result).stdout==b'1\n'
        rows['native_target_replay']=True
    # Same length tamper rejected under original pinned manifest; invalid chunk
    # boundary/UTF-8 tokens rejected, no destination published.
    source.write_bytes(b'\n'+raw[1:]);bad=d/'bad'
    native(pack,'--install',sdk,pkg,bad,pin,'-',wrap=True,ok=False);assert not bad.exists()
    for invalid in (raw+b'\xff',raw+'？草'.encode(),b' '*(16384-2)+'草'.encode()+b' '+b'\xff'):
        source.write_bytes(invalid);native(pack,sdk,pkg,index,bad,wrap=True,ok=False);assert not bad.exists()
    rows['negative_cases']=True
    if a.registry_over:
        # No sparse zero padding: write a single valid token and real spaces
        # through the old aggregate registry size, then authenticate/install.
        huge_size=128*1024*1024+1
        with source.open('wb') as f:
            op='草·'.encode();f.write(op);remaining=huge_size-len(op)
            chunk=b' '*(1024*1024)
            while remaining:
                n=min(remaining,len(chunk));f.write(chunk[:n]);remaining-=n
        manifest.unlink()
        native(pack,sdk,pkg,index,manifest,wrap=True,timeout=600)
        with source.open('rb') as f: expected=hashlib.file_digest(f,'sha256').hexdigest()
        assert expected in manifest.read_text()
        huge=d/'huge-registry';native(pack,'--registry',sdk,huge,pkg,sha(manifest.read_bytes()),'-',wrap=True,timeout=600)
        copy=huge/'pkg-000/fragments/app.cao'
        with copy.open('rb') as f: actual=hashlib.file_digest(f,'sha256').hexdigest()
        assert copy.stat().st_size==huge_size and actual==expected
        rows['registry_over']={'source_bytes':huge_size,'sha256':actual,'exact':True}
a.receipt.write_text(json.dumps({'arch':a.arch,'pack_sha256':sha(pack.read_bytes()),'replay_sha256':sha(replay.read_bytes()),'cases':rows},indent=2)+'\n')
print(json.dumps(rows),flush=True)
