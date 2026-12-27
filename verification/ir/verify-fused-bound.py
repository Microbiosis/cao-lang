#!/usr/bin/env python3
"""The officially integrated bound route must work without the split stages."""
from pathlib import Path
import tempfile,shutil,subprocess,hashlib,json,argparse
p=argparse.ArgumentParser(description=__doc__);p.add_argument('rebuilt',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
root=Path(__file__).resolve().parents[2];g2=a.rebuilt.resolve();env={'PATH':'/nonexistent'}
def h(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def run(cmd,data=b'',ok=True):
 r=subprocess.run([str(x) for x in cmd],input=data,capture_output=True,env=env,timeout=600)
 assert (r.returncode==0)==ok,(cmd,r.returncode,r.stderr[:200]);return r.stdout
results={}
with tempfile.TemporaryDirectory(prefix='cao-fused-bound-') as td:
 t=Path(td);sdk=t/'sdk';sdk.mkdir()
 for folder in ('native-toolchain','stdlib','examples','linux-x64'):shutil.copytree(root/folder,sdk/folder)
 for dir in (sdk/'native-toolchain/linux-x64',sdk/'native-toolchain/experimental/linux-x64'):
  for f in dir.iterdir():
   if f.is_file() and f.stat().st_mode&0o111:
    source=g2/f.name;assert source.is_file() and h(source)==h(f)
    shutil.copy2(source,f)
 tools=sdk/'native-toolchain/linux-x64';n=sdk/'native-toolchain/experimental/linux-x64'
 oldtools=['native-source-decode','native-primitive-fold','native-source-ir','native-structure']
 for f in oldtools:(tools/f).unlink()
 e=sdk/'examples/native'
 provider=[e/'provider'/v for v in ('ember.tsv','ember.lock','ember.o','ember-object.lock')]
 def build(name,src,bind,external,ok=True,objects=None):
  dest=t/name;cmd=[n/'cao-bound-schedule','--native-bound']
  if external:cmd+=['--provider-object']
  cmd+=[sdk,dest,src,bind]
  if external:cmd+=objects if objects is not None else provider
  run(cmd,ok=ok)
  if not ok:assert not dest.exists()
  return dest
 for name,src,bind,ext,data,want in [
  ('tensor',e/'tensor-geometry.cao',e/'tensor-geometry.caobind',False,(e/'tensor-geometry.bin').read_bytes(),None),
  ('external',e/'static-provider.cao',e/'ember-provider.caobind',True,b'\x01',bytes.fromhex('4406ffff'))]:
  dest=build(name,src,bind,ext);output=run([dest],data)
  if want is not None:assert output==want
  results[name]={'elf_sha256':h(dest),'output_sha256':hashlib.sha256(output).hexdigest(),'bytes':dest.stat().st_size}
 stress=t/'stress.cao';stress.write_bytes(('草· ·· 曹草 ·· ··\n'*2048).encode()+(e/'static-provider.cao').read_bytes())
 bind=t/'stress.caobind';lines=(e/'ember-provider.caobind').read_text().splitlines();lines[0]='CAO-SOURCE-BIND 1 '+h(stress);bind.write_text('\n'.join(lines)+'\n')
 dest=build('stress',stress,bind,True);assert run([dest],b'\x01')==bytes.fromhex('4406ffff')
 results['stress']={'elf_sha256':h(dest),'bytes':dest.stat().st_size}
 # Invalid lexical input with exact source binding still fails before output.
 bad=t/'bad.cao';bad.write_bytes('草 ·\n'.encode()+stress.read_bytes())
 badbind=t/'bad.caobind';lines[0]='CAO-SOURCE-BIND 1 '+h(bad);badbind.write_text('\n'.join(lines)+'\n')
 build('malformed',bad,badbind,True,ok=False)
 # Corrupt object independently, stale lock refuses.
 obj=t/'stale.o';src=bytearray(provider[2].read_bytes());src[-1]^=1;obj.write_bytes(src)
 build('stale',e/'static-provider.cao',e/'ember-provider.caobind',True,ok=False,objects=[*provider[:2],obj,provider[3]])
 # Even when the old split tools are available, absent fusion tool must not fall back.
 for f in oldtools:shutil.copy2(g2/f,tools/f)
 (tools/'native-source-plan').unlink()
 build('no-fusion',e/'static-provider.cao',e/'ember-provider.caobind',True,ok=False)
 results['negative']={'malformed_source_with_matching_binding_refused':True,'stale_object_refused':True,'missing_fusion_refused_even_with_old_stages_present':True}
a.receipt.write_text(json.dumps(results,indent=2)+'\n');print(json.dumps(results),flush=True)
