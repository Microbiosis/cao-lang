#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test exact boundary for selecting an alternate candidate."""
import hashlib,json,subprocess,tempfile,sys
from pathlib import Path
manager=Path(sys.argv[1]).resolve();receipt=Path(sys.argv[2])
h=lambda b:hashlib.sha256(b).hexdigest();li=b'MIT\n';src='·艹\n'.encode()
with tempfile.TemporaryDirectory() as td:
 d=Path(td);reg=d/'reg';reg.mkdir();idx=reg/'cao.registry';ws=d/'ws'
 rows=[]
 for i in range(514):
  loc=reg/f'v{i}';(loc/'fragments').mkdir(parents=True)
  (loc/'LICENSE').write_bytes(li);(loc/'fragments/emit.cao').write_bytes(src)
  (loc/'cao.package').write_text(f'CAO-PACKAGE\t1\npackage\tchoice\t1.0.{i}\nlicense\t{h(li)}\nfile\tfragment\temit\t{h(src)}\n')
  if i:(loc/'cao.deps').write_text('CAO-DEPS\t1\nrequire\tzz-missing\t1.0.0\n')
  rows.append(f'package\tchoice\t1.0.{i}\tv{i}\n')
 ws.write_text('CAO-WORKSPACE\t1\nrequire\tchoice\t^1.0.0\nuse\tchoice\tfragment\temit\n')
 for count in (512,513,514):
  idx.write_text('CAO-REGISTRY\t1\n'+''.join(rows[:count]));out=d/f'{count}.lock'
  p=subprocess.run([manager,'deps-lock',reg,ws,out],env={'PATH':'/nonexistent'},capture_output=True,timeout=120)
  if count<=513:assert p.returncode==0 and b'package\tchoice\t1.0.0\t' in out.read_bytes(),p.stderr
  else:assert p.returncode!=0 and b'DependencySearchLimit' in p.stderr and not out.exists(),p.stderr
 receipt.write_text(json.dumps({'511_retries':'pass','512_retries':'pass','513_retries':'refuse_no_output'},indent=2)+'\n')
