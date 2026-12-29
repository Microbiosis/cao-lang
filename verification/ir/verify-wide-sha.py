#!/usr/bin/env python3
"""Check exact wide snapshots and fused native SHA-256 against independent hashlib."""
import argparse, hashlib, json, random, subprocess, tempfile, time
from pathlib import Path

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--receipt',type=Path,required=True)
p.add_argument('--random',action='store_true',help='also test 0..1024 lengths, 64 larger samples and a 64 MiB file')
a=p.parse_args()
root=Path(__file__).resolve().parents[2]
tool=root/'native-toolchain/linux-x64'
cli=root/'native-toolchain/experimental/linux-x64'
env={'PATH':'/nonexistent'}
sha=cli/'cao-sha256'
front=cli/'cao-front-data'
report={'schema':'cao-wide-sha-candidate','small_digest':[],'wide_snapshot':[],'full_large_digest':[]}
def save():
    a.receipt.write_text(json.dumps(report,indent=2)+'\n')
def run(cmd,**kw):
    return subprocess.run([str(x) for x in cmd],env=env,capture_output=True,**kw)
with tempfile.TemporaryDirectory() as td:
    d=Path(td); f=d/'input'
    for n in (0,1,2,31,55,56,57,63,64,65,119,120,127,128,255,1024):
        raw=bytes((i*17+71)%256 for i in range(n));f.write_bytes(raw)
        r=run([sha,tool,f])
        assert r.returncode==0 and r.stdout==hashlib.sha256(raw).digest()+b'\xa6',(n,r.stderr,r.stdout)
        with f.open('rb') as fd:
            r=run([sha,tool,'-'],stdin=fd)
            assert r.returncode==0 and r.stdout==hashlib.sha256(raw).digest()+b'\xa6',(n,r.stderr)
        report['small_digest'].append({'bytes':n,'digest':r.stdout[:-1].hex(),'stdin_and_path':True})
    save()
    for n in (0,55,56,63,64,65,65535,65536,65537,(1<<24)-1,1<<24,(1<<24)+65):
        raw=(bytes(range(256))*((n+255)//256))[:n];f.write_bytes(raw)
        r=run([front,'s',f])
        assert r.returncode==0 and r.stdout==raw,(n,r.stderr,len(r.stdout))
        report['wide_snapshot'].append({'bytes':n,'sha256':hashlib.sha256(raw).hexdigest()})
        t=time.monotonic()
        r=run([sha,tool,f])
        assert r.returncode==0 and r.stdout==hashlib.sha256(raw).digest()+b'\xa6',(n,r.stderr)
        report['full_large_digest'].append({'bytes':n,'digest':r.stdout[:-1].hex(),'seconds':time.monotonic()-t})
        print('snapshot and digest',n,flush=True)
        save()
    # Missing/mismatched stage must fail noiselessly; nonregular input too.
    assert run([sha,tool,d/'missing']).returncode!=0
    for path in (d,Path('/dev/null')):
        for cmd in ([front,'s',path],[sha,tool,path]):
            r=run(cmd);assert r.returncode!=0 and not r.stdout
    report['nonregular_refused']=True
    # A nonzero stdin offset must not masquerade as the full snapshot.
    with f.open('rb') as fd:
        fd.seek(1)
        r=run([sha,tool,'-'],stdin=fd)
        assert r.returncode!=0 and not r.stdout
    report['short_stdin_refused']=True
    if a.random:
        rnd=random.Random(0xca0)
        sizes=list(range(1025))+[rnd.randrange(1026,1048576) for _ in range(64)]+[64*1024*1024]
        t=time.monotonic()
        for n in sizes:
            raw=rnd.randbytes(n);f.write_bytes(raw)
            r=run([sha,tool,f])
            assert r.returncode==0 and r.stdout==hashlib.sha256(raw).digest()+b'\xa6',(n,r.stderr)
        report['random']={'deterministic_seed':0xca0,'matched':len(sizes),'largest_bytes':n,'largest_sha256':r.stdout[:-1].hex(),'elapsed_seconds':time.monotonic()-t}
    save()
