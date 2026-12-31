#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Reject native receipts whose registry row stream disagrees with the input."""
import argparse, hashlib, json, subprocess, tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[2]
p=argparse.ArgumentParser()
for key in ('manager','scanner','profile','receipt'):p.add_argument(key,type=Path)
a=p.parse_args(); assert __debug__
env={'PATH':'/nonexistent'}
def scan(data):
 return subprocess.check_output([a.scanner.resolve()],input=data,env=env)
with tempfile.TemporaryDirectory() as td:
 d=Path(td);reg=d/'reg';reg.mkdir();ws=d/'workspace'
 license=b'MIT\n';code='·艹\n'.encode();h=lambda b:hashlib.sha256(b).hexdigest()
 raw=b'CAO-REGISTRY\t1\npackage\tapp\t1.0.0\tapp\npackage\tprovider\t1.0.0\tprovider\n'
 (reg/'cao.registry').write_bytes(raw)
 for name in ('app','provider'):
  loc=reg/name;(loc/'fragments').mkdir(parents=True)
  (loc/'LICENSE').write_bytes(license);(loc/'fragments/emit.cao').write_bytes(code)
  (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t1.0.0\nlicense\t{h(license)}\nfile\tfragment\temit\t{h(code)}\n')
 ws.write_text('CAO-WORKSPACE\t1\nrequire\tapp\t1.0.0\nrequire\tprovider\t1.0.0\nuse\tapp\tfragment\temit\nuse\tprovider\tfragment\temit\n')
 constraints=scan(b'CAC1\n1.0.0\n1.0.0\n')
 app=scan(raw.split(b'package\tprovider')[0])[:-1]
 provider=scan(b'CAO-REGISTRY\t1\npackage\tprovider'+raw.split(b'package\tprovider')[1])[:-1]
 correct=app+provider+b'\xa9'
 assert correct==scan(raw)
 def c_array(b):return ','.join(map(str,b))
 results=[]
 for label,receipt in [('valid',correct),('missing',app+b'\xa9'),('reordered',provider+app+b'\xa9'),
      ('extra',app+provider+app+b'\xa9'),('wrong-path',correct.replace(b'provider\x00'+b'\x01',b'provides\x00'+b'\x01',1)),
      ('truncated-typed',correct[:-2]+b'\xa9')]:
  assert label=='valid' or receipt!=correct,label
  # Test-only native ELF wrapper. Produce authentic constraints, but the
  # intentionally damaged registry receipt; no runtime fallback is possible.
  src=d/f'{label}.c';exe=d/label
  src.write_text('#include <stdio.h>\n'+f'static unsigned char c[]={{ {c_array(constraints)} }},r[]={{ {c_array(receipt)} }};\n'+
      'int main(void){int a=getchar(),b=getchar(),z=getchar();while(getchar()!=EOF){};if(a!=67||b!=65)return 1;return z==67?fwrite(c,1,sizeof(c),stdout)!=sizeof(c):fwrite(r,1,sizeof(r),stdout)!=sizeof(r);}\n')
  subprocess.run(['cc','-no-pie',src,'-o',exe],check=True)
  dest=d/f'{label}.lock'
  cmd=[a.manager.resolve(),'deps-lock',reg,ws,dest,'--native-workspace',a.profile.resolve(),'--native-registry',exe]
  r=subprocess.run(cmd,env=env,capture_output=True,timeout=300)
  assert (r.returncode==0)==(label=='valid'),(label,r.returncode,r.stderr)
  assert dest.exists()==(label=='valid')
  results.append({'case':label,'accepted':label=='valid','no_partial_lock':not dest.exists() if label!='valid' else True})
a.receipt.write_text(json.dumps({'schema':'cao-native-registry-receipt-binding-v1','cases':results},indent=2)+'\n')
