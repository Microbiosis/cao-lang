#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Real cross-object function, data, weak and COMMON names beyond 63 bytes."""
import argparse,hashlib,json,subprocess as sp,tempfile,struct
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('sdk',type=Path);p.add_argument('--prior',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
R=Path(__file__).resolve().parents[2];sdk=a.sdk.resolve();n=sdk/'native-toolchain/experimental/linux-x64';t=sdk/'native-toolchain/linux-x64';m=sdk/'linux-x64/caolib';env={'PATH':'/nonexistent'}
src=R/'examples/native/static-provider.cao';base=R/'verification/four-object'
def run(*args,data=None,want=0):
 r=sp.run(args,input=data,capture_output=True,env=env,timeout=300)
 assert r.returncode==want,(args[:5],r.returncode,r.stderr[:500]);return r.stdout
def asm(o,s):sp.run(['as','--64','-o',o],input=s.encode(),check=True,capture_output=True)
def u(b,o,w):return int.from_bytes(b[o:o+w],'little')
def put(b,o,v,w):b[o:o+w]=v.to_bytes(w,'little')
def sym_rows(o):
 b=o.read_bytes();sh=u(b,40,8);count=u(b,60,2)
 for i in range(count):
  row=sh+64*i
  if u(b,row+4,4)!=2:continue
  off,sz=u(b,row+24,8),u(b,row+32,8);sr=sh+64*u(b,row+40,4);st,ss=u(b,sr+24,8),u(b,sr+32,8)
  return {b[st+u(b,j,4):st+ss].split(b'\0',1)[0].decode():j for j in range(off,off+sz,24)},sr,st,ss
 raise AssertionError('no symtab')
with tempfile.TemporaryDirectory() as tmp:
 w=Path(tmp);bind=w/'bind';bind.write_bytes((R/'examples/native/static-provider.caobind').read_bytes());abi=w/'abi';abi.write_bytes((R/'examples/native/provider/spark.tsv').read_bytes());digest=w/'digest';digest.write_bytes(run(n/'cao-sha256',t,abi));i=w/'id';run(n/'cao-abi-envelope',t,abi,i);al=w/'abi.lock';al.write_bytes(run(n/'cao-sha256',t,abi,'--emit-lock',i))
 def lock(o):
  lk=o.with_suffix('.lock');lk.write_bytes(run(n/'cao-sha256',t,o,'--emit-object-lock',i,digest));return o,lk
 pkg=w/'pkg';(pkg/'fragments').mkdir(parents=True);(pkg/'LICENSE').write_bytes((R/'stdlib/source/LICENSE').read_bytes());(pkg/'fragments/app.cao').write_bytes(src.read_bytes());(pkg/'cao.index').write_text('CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n')
 run(m,'pack',pkg,pkg/'cao.index',pkg/'cao.package');(w/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tcao-check\t1.0.0\tpkg\n')
 ws=w/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n');wl=w/'workspace.lock';run(m,'deps-lock',w,ws,wl)
 short=('cao_test_bias','cao_ro_bias','cao_post_bias','cao_return_core','cao_bias_core','shared_counter')
 helper=(base/'helper.S').read_text().replace('    add eax,dword ptr','''    lea r11,[rip+shared_counter]
    test r11b,15
    jnz bad_alignment
    cmp dword ptr [r11],0
    jne bad_alignment
    cmp dword ptr [r11+12],0
    jne bad_alignment
    mov dword ptr [r11],7
    mov dword ptr [r11+12],9
    add eax,dword ptr''')+'\n.comm shared_counter,4,4\n'
 const=(base/'constants.S').read_text().replace('cao_post_bias:\n','''cao_post_bias:
    cmp dword ptr [rip+shared_counter],7
    jne common_bad
    cmp dword ptr [rip+shared_counter+12],9
    jne common_bad
    mov dword ptr [rip+shared_counter],0
    mov dword ptr [rip+shared_counter+12],0
    jmp common_ok
common_bad:
    ud2
common_ok:
''')+'\n.comm shared_counter,16,16\n'
 def build(length):
  names={s:'n'*(length-1)+chr(65+j) for j,s in enumerate(short)}
  assert all(len(x)==length for x in names.values())
  texts=[(base/'spark.S').read_text(),helper,const,(base/'return.S').read_text().replace('.global cao_return_core','.weak cao_return_core')]
  objects=[]
  for j,s in enumerate(texts):
   for old,new in names.items():s=s.replace(old,new)
   o=w/f'obj-{length}-{j}.o';asm(o,s);objects.extend(lock(o))
  # Real ELF rows, not just long text in the source.
  for old in short:
   assert sum(names[old] in sym_rows(o)[0] for o in objects[::2])>=2,(old,length)
  return objects,names
 def direct(pair,out,root=sdk,want=0):run(root/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound-four',root,out,src,bind,abi,al,*pair,'cao_spark_provider',want=want)
 def managed(pair,out,want=0):run(m,'deps-exe',w,ws,wl,sdk,out,bind,'--provider-objects',abi,al,*pair,'cao_spark_provider',want=want)
 def execute(o):return run(o,data=b'\x01').hex()
 cases=[];expected=None
 for length in (63,64,65,127,128,1024,8192,65536):
  pair,names=build(length);out=w/f'linked-{length}';mo=w/f'managed-{length}';direct(pair,out);managed(pair,mo)
  b=out.read_bytes();assert b==mo.read_bytes() and execute(out)==execute(mo)=='0c06ffff'
  if expected is None:expected=b
  assert b==expected
  if a.prior:
   old=w/f'prior-{length}';direct(pair,old,a.prior.resolve(),want=0 if length==63 else 1)
   assert old.read_bytes()==b if length==63 else not old.exists()
  cases.append({'name_bytes':length,'six_distinct_names':True,'shared_prefix_bytes':length-1,'inputs_bytes':sum(o.stat().st_size for o in pair[::2]),'output':'0c06ffff','byte_identical':True,'sha256':hashlib.sha256(b).hexdigest()})
 negative=[]
 # Re-lock malformed input bytes; truncate actual string extent before the
 # referenced NUL, use an out-of-range st_name, or change the last byte.
 for label,object_index,key in [('ref-unterminated',0,'cao_test_bias'),('def-unterminated',1,'cao_test_bias'),('common-unterminated',1,'shared_counter'),('ref-out-of-range',0,'cao_test_bias'),('def-wrong-suffix',1,'cao_test_bias'),('common-out-of-range',2,'shared_counter')]:
  pair,names=build(1024);o=pair[2*object_index];rows,sr,st,ss=sym_rows(o);b=bytearray(o.read_bytes());row=rows[names[key]];off=u(b,row,4)
  if label.endswith('unterminated'):put(b,sr+32,off+1024,8)
  elif label.endswith('out-of-range'):put(b,row,ss,4)
  else:b[st+off+1023]=ord('Z')
  bad=w/f'bad-{label}.o';bad.write_bytes(b);pair[2*object_index:2*object_index+2]=lock(bad)
  out=w/f'reject-{label}';direct(pair,out,want=1);assert not out.exists();negative.append(label)
 receipt={'cases':cases,'negative':negative,'prior_checked':bool(a.prior),'native_linux_x64':True,'empty_path':True,'scope':'internal ELF static cross-object names; ABI entry and dynamic names unchanged'}
 a.receipt.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
