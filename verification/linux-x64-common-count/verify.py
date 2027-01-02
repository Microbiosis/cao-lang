#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual tentative definition count, first-seen layout and resolution."""
import argparse, hashlib, json, subprocess as sp, tempfile, struct
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('sdk',type=Path);p.add_argument('--prior',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
R=Path(__file__).resolve().parents[2];sdk=a.sdk.resolve();n=sdk/'native-toolchain/experimental/linux-x64';t=sdk/'native-toolchain/linux-x64';m=sdk/'linux-x64/caolib';env={'PATH':'/nonexistent'}
src=R/'examples/native/static-provider.cao';base=R/'verification/four-object'
def run(*args,data=None,want=0):
 r=sp.run(args,input=data,capture_output=True,env=env,timeout=300)
 assert r.returncode==want,(args[:5],r.returncode,r.stderr[:500]);return r.stdout
def asm(o,s):sp.run(['as','--64','-o',o],input=s.encode(),check=True,capture_output=True)
def common_rows(o):
 b=o.read_bytes();sh=struct.unpack_from('<Q',b,40)[0];count=struct.unpack_from('<H',b,60)[0]
 for i in range(count):
  row=sh+64*i
  if struct.unpack_from('<I',b,row+4)[0]!=2:continue
  off,sz=struct.unpack_from('<QQ',b,row+24);sr=sh+64*struct.unpack_from('<I',b,row+40)[0];st,ss=struct.unpack_from('<QQ',b,sr+24);rows=[j for j in range(off,off+sz,24) if struct.unpack_from('<H',b,j+6)[0]==0xfff2];names=[b[st+struct.unpack_from('<I',b,j)[0]:st+ss].split(b'\0',1)[0].decode() for j in rows];return rows,names
 raise AssertionError('no symtab')
def h(name):
 x=0xcbf29ce484222325
 for c in name.encode():x=((x^c)*0x100000001b3)&((1<<64)-1)
 return x
with tempfile.TemporaryDirectory() as tmp:
 w=Path(tmp);bind=w/'bind';bind.write_bytes((R/'examples/native/static-provider.caobind').read_bytes());abi=w/'abi';abi.write_bytes((R/'examples/native/provider/spark.tsv').read_bytes());digest=w/'digest';digest.write_bytes(run(n/'cao-sha256',t,abi));i=w/'id';run(n/'cao-abi-envelope',t,abi,i);al=w/'abi.lock';al.write_bytes(run(n/'cao-sha256',t,abi,'--emit-lock',i))
 def lock(o):
  lk=o.with_suffix('.lock');lk.write_bytes(run(n/'cao-sha256',t,o,'--emit-object-lock',i,digest));return o,lk
 spark=w/'spark.o';asm(spark,(base/'spark.S').read_text());spair=lock(spark)
 ret=w/'return.o';asm(ret,(base/'return.S').read_text());rpair=lock(ret)
 pkg=w/'pkg';(pkg/'fragments').mkdir(parents=True);(pkg/'LICENSE').write_bytes((R/'stdlib/source/LICENSE').read_bytes());(pkg/'fragments/app.cao').write_bytes(src.read_bytes());(pkg/'cao.index').write_text('CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n')
 run(m,'pack',pkg,pkg/'cao.index',pkg/'cao.package')
 (w/'cao.registry').write_text('CAO-REGISTRY\t1\npackage\tcao-check\t1.0.0\tpkg\n')
 ws=w/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n');wl=w/'workspace.lock';run(m,'deps-lock',w,ws,wl)
 helper=(base/'helper.S').read_text()
 const=(base/'constants.S').read_text()
 def build(count,mode='merged'):
  # Pair of distinct colliding names at 16384 buckets; names from same
  # object cannot alias. Both have real runtime references.
  bucket={};i=0
  while True:
   name=f'collision_{i:06d}';key=h(name)&16383
   if key in bucket: first,second=bucket[key],name;break
   bucket[key]=name;i+=1
  assert first!=second
  names=[first,second]+[f'common_{j:06d}' for j in range(count-3)]+['shared_counter']
  assert len(names)==count
  init=5 if mode=='strong' else 0
  check=f'''    lea r11,[rip+shared_counter]
    test r11b,15
    jnz bad_alignment
    cmp dword ptr [r11],{init}
    jne bad_alignment
    cmp dword ptr [r11+12],0
    jne bad_alignment
    mov dword ptr [r11],7
    mov dword ptr [r11+12],9
    lea r11,[rip+{first}]
    cmp dword ptr [r11],0
    jne bad_alignment
    mov dword ptr [r11],23
    lea r11,[rip+{second}]
    cmp dword ptr [r11],0
    jne bad_alignment
    mov dword ptr [r11],31
'''
  hs=''.join(f'.comm {name},4,4\n' for name in names)+helper.replace('    add eax,dword ptr',check+'    add eax,dword ptr')+'\n'
  cs=const.replace('cao_post_bias:\n',f'''cao_post_bias:
    cmp dword ptr [rip+shared_counter],7
    jne common_bad
    cmp dword ptr [rip+shared_counter+12],9
    jne common_bad
    cmp dword ptr [rip+{first}],23
    jne common_bad
    cmp dword ptr [rip+{second}],31
    jne common_bad
    mov dword ptr [rip+shared_counter],{init}
    mov dword ptr [rip+shared_counter+12],0
    mov dword ptr [rip+{first}],0
    mov dword ptr [rip+{second}],0
    jmp common_ok
common_bad:
    ud2
common_ok:
''')+'\n.comm shared_counter,16,16\n'
  ro=w/f'return-{count}-{mode}.o'
  rs=(base/'return.S').read_text()
  if mode!='merged':rs+=f'\n.data\n.p2align 4\n.{("global" if mode=="strong" else "weak")} shared_counter\n.type shared_counter,@object\n.size shared_counter,16\nshared_counter: .long {5 if mode=="strong" else 99}; .zero 12\n'
  asm(ro,rs)
  ho=w/f'helper-{count}-{mode}.o';co=w/f'constants-{count}-{mode}.o'
  asm(ho,hs);asm(co,cs);rows,actual_names=common_rows(ho);assert len(rows)==count and actual_names==names,(actual_names[:4],actual_names[-4:],names[:4],names[-4:])
  b=ho.read_bytes();assert struct.unpack_from('<Q',b,rows[-1]+16)[0]==4
  return (*spair,*lock(ho),*lock(co),*lock(ro)),ho,rows
 def direct(pair,out,root=sdk,want=0):
  run(root/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound-four',root,out,src,bind,abi,al,*pair,'cao_spark_provider',want=want)
 def managed(pair,out,want=0):run(m,'deps-exe',w,ws,wl,sdk,out,bind,'--provider-objects',abi,al,*pair,'cao_spark_provider',want=want)
 def execute(o):return run(o,data=b'\x01').hex()
 cases=[];negative=[]
 for count,mode in [(64,'merged'),(65,'merged'),(1024,'merged'),(4097,'merged'),(4097,'strong'),(4097,'weak'),(16385,'merged')]:
  pair,ho,rows=build(count,mode);out=w/f'linked-{count}-{mode}';mo=w/f'managed-{count}-{mode}';direct(pair,out);managed(pair,mo)
  assert out.read_bytes()==mo.read_bytes() and execute(out)==execute(mo)=='0c06ffff'
  if a.prior and mode=='merged':
   old=w/f'old-{count}';direct(pair,old,a.prior.resolve(),want=0 if count==64 else 1)
   assert old.read_bytes()==out.read_bytes() if count==64 else not old.exists()
  cases.append({'distinct_common':count,'merged_rows':count+1,'high_slot':count-1,'mode':mode,'file_bytes':ho.stat().st_size,'result':execute(out),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'managed_identical':True})
 # Corrupt independently re-locked real high-row data. No output must appear.
 for label,offset,value in [('bad-alignment',8,3),('zero-size',16,0),('bad-name-offset',0,0xffffffff),('hidden',5,2)]:
  pair,ho,rows=build(65,'merged');b=bytearray(ho.read_bytes());width={0:4,5:1,8:8,16:8}[offset];b[rows[-1]+offset:rows[-1]+offset+width]=value.to_bytes(width,'little')
  bad=w/f'bad-{label}.o';bad.write_bytes(b);inputs=(*pair[:2],*lock(bad),*pair[4:]);out=w/f'reject-{label}';direct(inputs,out,want=1);assert not out.exists();negative.append(label)
 receipt={'cases':cases,'negative':negative,'prior_checked':bool(a.prior),'hash_collision_test':True,'empty_path':True,'native_linux_x64':True}
 a.receipt.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
