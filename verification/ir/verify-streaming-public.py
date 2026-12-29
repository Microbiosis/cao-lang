#!/usr/bin/env python3
"""Native-bound integration: actual provider calls beyond old budget,
large code on both sides of the former fixed slot."""
import argparse,hashlib,json,subprocess,time
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--case',choices=('over-cap','large-code','past-old-slot'),action='append');a=p.parse_args()
root=Path(__file__).resolve().parents[2];d=a.output.resolve();d.mkdir(parents=True,exist_ok=True)
e=root/'examples/native';provider=e/'provider';env={'PATH':'/nonexistent'}
def sha(b):return hashlib.sha256(b).hexdigest()
cases={'over-cap':('曹草'*262160,bytes.fromhex('4406ffff'),True),'large-code':('·艹'*39000,bytes(39000)+bytes.fromhex('4406ffff'),True),'past-old-slot':('·艹'*42000,bytes(42000)+bytes.fromhex('4406ffff'),True)}
for n in a.case or cases:
 prefix,want,ok=cases[n];src=d/(n+'.cao');binding=d/(n+'.caobind');app=d/(n+'-app')
 raw=prefix.encode()+b'\n'+(e/'static-provider.cao').read_bytes();src.write_bytes(raw)
 lines=(e/'ember-provider.caobind').read_text().splitlines();lines[0]='CAO-SOURCE-BIND 1 '+sha(raw);binding.write_text('\n'.join(lines)+'\n')
 cmd=[root/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound','--provider-object',root,app,src,binding]+[provider/x for x in ('ember.tsv','ember.lock','ember.o','ember-object.lock')]
 t=time.monotonic();build=subprocess.run([str(x) for x in cmd],env=env,capture_output=True,timeout=3600)
 (d/(n+'-build.log')).write_bytes(build.stdout+build.stderr)
 assert (build.returncode==0)==ok,(n,build.returncode,build.stderr[-200:])
 receipt={'source_bytes':len(raw),'source_sha256':sha(raw),'prefix_expanded_primitives':262160*16 if n=='over-cap' else len(prefix)//2,'accepted':ok,'seconds':time.monotonic()-t,'driver_sha256':sha((root/'native-toolchain/experimental/linux-x64/cao-lower-x64').read_bytes()),'plan_sha256':sha((root/'native-toolchain/linux-x64/native-source-plan').read_bytes()),'diagnostic':build.stderr.decode(errors='replace').strip()}
 if ok:
  run=subprocess.run([app],env=env,input=b'\1',capture_output=True,timeout=30)
  assert run.returncode==0 and run.stdout==want,(n,run.returncode,len(run.stdout))
  (d/(n+'-output')).write_bytes(run.stdout)
  receipt.update({'elf_bytes':app.stat().st_size,'elf_sha256':sha(app.read_bytes()),'output_bytes':len(run.stdout),'output_sha256':sha(run.stdout)})
 else:assert not app.exists()
 (d/(n+'.json')).write_text(json.dumps(receipt,indent=2)+'\n');print(n,receipt,flush=True)
