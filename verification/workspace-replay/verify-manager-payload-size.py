#!/usr/bin/env python3
"""Actual caolib package/lock/build coverage beyond historical payload budgets."""
import argparse, hashlib, json, subprocess, tempfile, sys
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('manager',type=Path)
p.add_argument('--runner',type=Path)
p.add_argument('--baseline',type=Path)
p.add_argument('--sdk',type=Path)
p.add_argument('--composer',type=Path)
p.add_argument('--lock-writer',type=Path)
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args()
root=Path(__file__).resolve().parents[2];env={'PATH':'/nonexistent'}
manager=([str(a.runner.resolve())] if a.runner else [])+[str(a.manager.resolve())]
def digest(b):return hashlib.sha256(b).hexdigest()
def call(*args,ok=True,tool=None,timeout=600):
    q=subprocess.run([*(tool or manager),*map(str,args)],env=env,capture_output=True,timeout=timeout)
    assert (q.returncode==0)==ok,(args,q.returncode,q.stderr[-500:])
    return q
rows={}
with tempfile.TemporaryDirectory() as td:
    d=Path(td);pkg=d/'pkg';(pkg/'fragments').mkdir(parents=True)
    (pkg/'LICENSE').write_bytes(b'MIT\n')
    index=pkg/'cao.index';index.write_text('CAO-INDEX\t1\npackage\tcao-wide\t1.0.0\nfile\tfragment\tapp\n')
    source=pkg/'fragments/app.cao';manifest=pkg/'cao.package'
    # Exact old size and one byte over, both valid single entries.
    for n in (262144,262145):
        raw=b' '*(n-len('·艹'.encode()))+'·艹'.encode()
        source.write_bytes(raw);manifest.unlink(missing_ok=True)
        call('pack',pkg,index,manifest);call('verify',pkg)
        rows[f'fragment_{n}']={'bytes':n,'sha256':digest(raw)}
    if a.baseline:
        rejected=d/'old.package'
        q=call('pack',pkg,index,rejected,ok=False,tool=[str(a.baseline.resolve())])
        assert not rejected.exists() and b'StreamTooLong' in q.stderr
        rows['historical_fragment_refused']=True
    # License is payload too, not a metadata-frame record.
    license=b'MIT\n'+b' '*(1100000-4);(pkg/'LICENSE').write_bytes(license)
    # More than 4 MiB single valid fragment and more than 5 MB machine code.
    raw=b' '*(4*1024*1024)+('？草'+'·艹'*215000+'？？').encode()+(root/'examples/native/static-provider.cao').read_bytes()
    source.write_bytes(raw);manifest.unlink()
    call('pack',pkg,index,manifest);call('verify',pkg)
    assert digest(raw) in manifest.read_text()
    installed=d/'installed';call('install',pkg,installed)
    assert (installed/'fragments/app.cao').read_bytes()==raw and (installed/'LICENSE').read_bytes()==license
    call('verify',installed)
    call('install',pkg,installed,ok=False)
    (d/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tcao-wide\t1.0.0\tpkg\n')
    ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tcao-wide\t1.0.0\nuse\tcao-wide\tfragment\tapp\n')
    lock=d/'lock';call('deps-lock',d,ws,lock);call('deps-check',d,ws,lock)
    out=d/'out.cao';call('deps-build',d,ws,lock,out);assert out.read_bytes()==raw
    call('deps-build',d,ws,lock,out,ok=False);assert out.read_bytes()==raw
    replay=d/'replay';call('deps-replay-plan',d,ws,lock,replay)
    assert (replay/'000.cao').read_bytes()==raw
    vendor=d/'vendor';call('deps-vendor',d,ws,lock,vendor)
    assert (vendor/'cao-wide/fragments/app.cao').read_bytes()==raw
    rows['wide_package']={'bytes':len(raw),'sha256':digest(raw),'license_bytes':len(license),'pack_verify_install_lock_check_build_replay_vendor':True,'existing_output_preserved':True}
    if a.composer:
        assert a.lock_writer and not a.runner
        native=d/'native.cao'
        call('deps-build',d,ws,lock,native,'--native-compose',a.composer.resolve(),'--native-lock-writer',a.lock_writer.resolve())
        assert native.read_bytes()==raw
        rows['native_compose']={'bytes':len(raw),'sha256':digest(raw),'identical':True}
        # A same-length tampering composer with valid A7 must be refused.
        fake=d/'wrong-composer'
        fake.write_text(f'#!{sys.executable}\n'
                        'import sys\n'
                        'b=sys.stdin.buffer.read(); p=4; out=bytearray()\n'
                        'while b[p]:\n n=b[p];out.extend(b[p+1:p+1+n]);p+=1+n\n'
                        'out[0]^=1;sys.stdout.buffer.write(out+b"\\xa7")\n')
        fake.chmod(0o755)
        corrupt=d/'corrupt.cao'
        call('deps-build',d,ws,lock,corrupt,'--native-compose',fake,'--native-lock-writer',a.lock_writer.resolve(),ok=False)
        assert not corrupt.exists()
        rows['native_compose']['same_length_bad_receipt_refused']=True

    if a.sdk:
        assert not a.runner
        examples=root/'examples/native';prov=examples/'provider';bind=d/'app.caobind'
        lines=(examples/'ember-provider.caobind').read_text().splitlines()
        lines[0]='CAO-SOURCE-BIND 1 '+digest(raw);bind.write_text('\n'.join(lines)+'\n')
        app=d/'app';call('deps-exe',d,ws,lock,a.sdk.resolve(),app,bind,'--provider-object',*[prov/x for x in ('ember.tsv','ember.lock','ember.o','ember-object.lock')])
        q=subprocess.run([app],input=b'\x01',env=env,capture_output=True,timeout=30)
        assert q.returncode==0 and q.stdout==bytes.fromhex('4406ffff')
        rows['wide_application']={'elf_bytes':app.stat().st_size,'sha256':digest(app.read_bytes()),'output_hex':q.stdout.hex()}
        assert app.stat().st_size>5_000_000
    # Same-length source change invalidates already pinned package+workspace.
    source.write_bytes(b'\n'+raw[1:]);bad=d/'bad.cao';call('verify',pkg,ok=False);call('deps-build',d,ws,lock,bad,ok=False)
    assert not bad.exists()
    source.write_bytes(raw[:-1]+b'\xff');bad_pack=d/'bad.package'
    call('pack',pkg,index,bad_pack,ok=False);assert not bad_pack.exists()
    rows['negative_cases']={'stale_same_length_rejected':True,'invalid_tail_rejected':True,'no_partial_publish':True}
    # Both conversion input and output sizes are checked against actual resources.
    # 60,000 sixteen-increment instructions => 4,800,000 bytes after expansion.
    expansion=d/'expand.cao';expansion.write_bytes('曹草'.encode()*60000)
    expanded=d/'expanded.cao';call('expand',expansion,expanded)
    expected='草·'.encode()*960000;assert expanded.read_bytes()==expected
    compact=d/'compact.cao';call('compact',expanded,compact)
    reexpanded=d/'reexpanded.cao';call('expand',compact,reexpanded);assert reexpanded.read_bytes()==expected
    formatted=d/'formatted.cao';call('format',expanded,formatted)
    assert b''.join(formatted.read_bytes().split())==expected
    # Formatter must also preserve a bound call token.
    fmt_in=d/'abi.cao';fmt_in.write_text('曹操');fmt_out=d/'abi-out.cao';call('format',fmt_in,fmt_out)
    assert fmt_out.read_text().strip()=='曹操'
    rows['conversion']={'expanded_bytes':len(expected),'compact_bytes':compact.stat().st_size,'formatted_bytes':formatted.stat().st_size,'round_trip':True}
a.receipt.write_text(json.dumps({'manager_sha256':digest(a.manager.read_bytes()),'cases':rows},indent=2)+'\n')
print(json.dumps(rows,ensure_ascii=False),flush=True)
