#!/usr/bin/env python3
"""Actual bound application whose source exceeds the old SHA snapshot limit."""
import argparse,hashlib,json,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
root=Path(__file__).resolve().parents[2];d=a.output.resolve();d.mkdir(parents=True,exist_ok=True)
e=root/'examples/native';provider=e/'provider';env={'PATH':'/nonexistent'}
raw=b' '*(1<<24)+b'\n'+(e/'static-provider.cao').read_bytes()
src=d/'wide.cao';src.write_bytes(raw)
binding=d/'wide.caobind';lines=(e/'ember-provider.caobind').read_text().splitlines()
lines[0]='CAO-SOURCE-BIND 1 '+hashlib.sha256(raw).hexdigest();binding.write_text('\n'.join(lines)+'\n')
app=d/'wide-app'
cmd=[root/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound','--provider-object',root,app,src,binding]+[provider/x for x in ('ember.tsv','ember.lock','ember.o','ember-object.lock')]
t=time.monotonic()
with (d/'build.log').open('wb') as f:
    r=subprocess.run([str(x) for x in cmd],env=env,stdout=f,stderr=subprocess.STDOUT,timeout=14400)
assert r.returncode==0,(r.returncode,(d/'build.log').read_bytes()[-200:])
q=subprocess.run([app],env=env,input=b'\x01',capture_output=True,timeout=30)
assert q.returncode==0 and q.stdout==bytes.fromhex('4406ffff'),(q.returncode,q.stdout,q.stderr)
receipt={'source_bytes':len(raw),'source_sha256':hashlib.sha256(raw).hexdigest(),'elapsed_seconds':time.monotonic()-t,'elf_sha256':hashlib.sha256(app.read_bytes()).hexdigest(),'output_hex':q.stdout.hex()}
# A changed but syntactically legal byte beyond the former length limit
# must invalidate the original lock, and no executable may be published.
with src.open('r+b') as f:
    f.seek((1<<24)-1); f.write(b'\n')
bad=d/'bad-app';badcmd=list(cmd);badcmd[4]=bad
try:
    r=subprocess.run([str(x) for x in badcmd],env=env,capture_output=True,timeout=120)
finally:
    src.write_bytes(raw)
assert r.returncode!=0 and not bad.exists(),(r.returncode,r.stdout,r.stderr)
receipt['large_snapshot_tamper_refused']=True
receipt['tamper_stderr']=r.stderr.decode(errors='replace')
(d/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(receipt,flush=True)
