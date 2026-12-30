#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare actual installed file and image compiler variants with the prior release."""
import argparse,hashlib,json,subprocess,tempfile
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('prior',type=Path);p.add_argument('g1',type=Path);p.add_argument('g2',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
r=Path(__file__).resolve().parents[2];env={'PATH':'/nonexistent'};rows=[];h=lambda b:hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory(prefix='cao-installed-core-') as td:
 t=Path(td);small=t/'small.cao';small.write_text('草·草·？艹\n');bad=t/'bad.cao';bad.write_text('草 ·\n');mixed=t/'mixed.cao';mixed.write_text('草· 草艹 曹草 操草 漕· 曺· ··\n'*512+'草·？艹')
 for tool in ('cao-file-compiler','cao-image-compiler'):
  exes=(a.prior/tool,a.g1/tool,a.g2/tool);assert exes[1].read_bytes()==exes[2].read_bytes()
  for name,s,ok in [('small',small,True),('example',r/'examples/sixteen.cao',True),('mixed',mixed,True),('plan',r/'source/tools/native-source-plan.cao',True),('bad',bad,False),('missing',t/'absent',False)]:
   data=[]
   for i,exe in enumerate(exes):
    out=t/f'{tool}-{name}-{i}';pr=subprocess.run([exe.resolve(),s,out],env=env,capture_output=True,timeout=600)
    assert (pr.returncode==0)==ok,(tool,name,i,pr.returncode,pr.stderr[:100]);assert out.exists()==ok
    if ok:
     data.append(out.read_bytes())
     if name in ('small','example','mixed'):
      actual=subprocess.check_output([out],env=env);assert actual=={'small':b'2\n','example':b'20\n','mixed':b'1\n'}[name],(tool,name,i,actual)
   if ok:assert data[1]==data[2] and data[0][:256]==data[1][:256] and data[0][5632:]==data[1][5632:] and data[1][256:5632]==(r/'bootstrap/linux-x64/cao').read_bytes()[256:5632],(tool,name)
   rows.append({'tool':tool,'case':name,'accepted':ok,'prior_output_sha256':h(data[0]) if ok else None,'candidate_output_sha256':h(data[1]) if ok else None,'bytes':len(data[0]) if ok else 0})
(a.receipt).write_text(json.dumps({'schema':'cao-installed-compiler-regression-v1','path_empty':True,'rows':rows},indent=2)+'\n');print('installed compiler variants',len(rows),'exact cases')
