#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Untrusted solver receipts must not bypass manager verification."""
import argparse,hashlib,json,struct,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('receipt',type=Path);a=p.parse_args()
root=Path(__file__).resolve().parents[2];work=a.work.resolve();m=work/'managers/caolib-x64';profile=work/'profile'
env={'PATH':'/nonexistent'};h=lambda b:hashlib.sha256(b).hexdigest()
def call(*args,success=True):
 r=subprocess.run([str(x) for x in args],env=env,capture_output=True,timeout=150)
 assert (r.returncode==0)==success,(args,r.returncode,r.stderr)
 return r
def receipt(*v):return b'\xa7'+struct.pack('<'+'I'*len(v),*v)
with tempfile.TemporaryDirectory(prefix='cao-cdp2-receipt-') as tmp:
 d=Path(tmp);reg=d/'reg';reg.mkdir();lic=(root/'LICENSE').read_bytes();src='草·\n'.encode();registry=[]
 for name,v,r,dep in [('alpha','1.0.0','alpha','require\tbeta\t1.0.0\n'),('beta','1.0.1','high',''),('beta','1.0.0','low',''),('gamma','1.0.0','gamma','')]:
  loc=reg/r;(loc/'fragments').mkdir(parents=True);(loc/'LICENSE').write_bytes(lic);(loc/'fragments/item.cao').write_bytes(src)
  (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\t{name}\t{v}\nlicense\t{h(lic)}\nfile\tfragment\titem\t{h(src)}\n')
  if dep:(loc/'cao.deps').write_text('CAO-DEPS\t1\n'+dep)
  registry.append(f'package\t{name}\t{v}\t{r}\n')
 (reg/'cao.registry').write_text('CAO-REGISTRY\t1\n'+''.join(registry))
 ws=d/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\talpha\t1.0.0\nuse\talpha\tfragment\titem\n')
 none=0xffffffff;good=receipt(0,2,none)
 def fake(label,data):
  source=d/(label+'.cao');exe=d/(label+'.exe');out=[];current=0
  for v in data:
   delta=(v-current+128)%256-128;out.append(('草·' if delta>=0 else '草艹')*abs(delta)+'·艹');current=v
  source.write_text('\n'.join(out)+'\n')
  call(root/'bootstrap/linux-x64/cao','linux-x64',source,exe)
  return exe
 def invoke(label,data,ok=False):
  dest=d/(label+'.lock');exe=fake(label,data)
  r=call(m,'deps-lock',reg,ws,dest,'--native-workspace',profile,'--native-solver',exe,success=ok)
  if not ok:assert b'BadNativeSolverReceipt' in r.stderr and not dest.exists(),r.stderr
  return dest
 authentic=d/'authentic';call(m,'deps-lock',reg,ws,authentic,'--native-workspace',profile,'--native-solver',work/'rebuilt/solve-x64')
 assert invoke('correct',good,True).read_bytes()==authentic.read_bytes()
 for label,data in [('truncated',good[:-1]),('overlong',good+b'\0'),('bad-tag',b'\0'+good[1:]),
                    ('missing-root',receipt(none,2,none)),('wrong-owner',receipt(1,2,none)),
                    ('wrong-version',receipt(0,1,none)),('unreachable-extra',receipt(0,2,3)),
                    ('missing-dependency',receipt(0,none,none)),('out-of-range',receipt(0,999999,none))]:
  invoke(label,data)
 (reg/'low/cao.deps').write_text('CAO-DEPS\t1\nrequire\talpha\t1.0.0\n')
 invoke('cyclic-receipt',good)
 assert not list(d.glob('.caolib-solve-*'))
a.receipt.write_text(json.dumps({'valid_receipt_exact_lock':True,'invalid_receipts_refused':10,'missing_root':True,'wrong_version':True,'unreachable_extra':True,'cyclic_receipt_refused':True},indent=2)+'\n')
