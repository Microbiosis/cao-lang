#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""X64 source-built chunk coordinator: exact bytes, IR-crossing emitter and atomic refusal."""
import argparse, hashlib, json, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('sdk',type=Path)
p.add_argument('repo',type=Path)
p.add_argument('result',type=Path)
a=p.parse_args()
assert __debug__
sdk=a.sdk.resolve();repo=a.repo.resolve()
helper=sdk/'cao-workspace-stream';compiler=sdk/'cao'
def h(b):return hashlib.sha256(b).hexdigest()
def encode(b):
    chunks=[];current=0
    for x in b:
        d=(x-current+128)%256-128;positive=d>=0;q,r=divmod(abs(d),16);t,u=divmod(r,10)
        p16,p10,p1=('曹草','曹·','草·') if positive else ('操草','操·','草艹')
        chunks.append(p16*q+p10*t+p1*u+'·艹\n');current=x
    return ''.join(chunks).encode()
def run(tool,source,dest,ok=True):
    start=time.monotonic()
    r=subprocess.run([helper,tool,source,dest],env={'PATH':'/nonexistent'},capture_output=True,timeout=1800)
    assert (r.returncode==0)==ok,(r.args,r.returncode,r.stderr)
    return round(time.monotonic()-start,3)
with tempfile.TemporaryDirectory(prefix='cao-stream-') as t:
    d=Path(t);src=d/'input.cao';out=d/'out';bad=d/'bad'
    actual=(sdk/'cao-workspace-replay').read_bytes()
    original=repo/'source/runtime/linux-x64-workspace-replay.cao'
    direct=subprocess.run([compiler,original,d/'direct'],env={'PATH':'/nonexistent'},capture_output=True,timeout=600)
    if direct.returncode!=0:assert not (d/'direct').exists()
    else:
        r=subprocess.run([d/'direct'],env={'PATH':'/nonexistent'},capture_output=True,check=True,timeout=90)
        assert r.stdout==actual
    sec=run(compiler,original,out);assert out.read_bytes()==actual
    run(compiler,original,out,False);assert out.read_bytes()==actual
    # Preserve a complete native ELF and deliberately cross 65535 output bytes.
    # A 4096-pair alternating positive/negative delta stress tail checks chunk encoding.
    payload=actual+(b'\x00\x7f'*4096)
    payload+=b'\0'*(65537-len(payload))
    assert len(payload)==65537
    src.write_bytes(encode(payload))
    wide=d/'wide';wide_secs=run(compiler,src,wide);assert wide.read_bytes()==payload
    # Reject at EOF after at least one full chunk has already compiled.
    src.write_bytes(encode(payload[:8192])+b'\xe8')
    run(compiler,src,bad,False);assert not bad.exists()
    for v in ('草·','草 ·','·草','曹操','草'):
        src.write_text(v)
        run(compiler,src,bad,False);assert not bad.exists()
    src.write_bytes(encode(b'\0'*64));run(compiler,src,bad,False);assert not bad.exists()
    src.unlink();src.symlink_to(original);run(compiler,src,bad,False);assert not bad.exists()
    run(repo/'bootstrap/linux-arm64/cao',original,bad,False);assert not bad.exists()
    assert not list(d.glob('*.cao-replay.*'))
    result={'source_bytes':original.stat().st_size,'actual_bytes':len(actual),'actual_sha256':h(actual),
            'single_compile_refused':direct.returncode!=0,'stream_compile_seconds':sec,
            'wide_output_bytes':len(payload),'wide_sha256':h(payload),'wide_seconds':wide_secs,
            'refusals':10,'exact_bytes':True,'child_path':'/nonexistent'}
a.result.write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result))
