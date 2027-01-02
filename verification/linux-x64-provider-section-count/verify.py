#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual ordinary high-index raw single-provider ELF and preflight receipts."""
import argparse,hashlib,json,struct,subprocess as sp,tempfile,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('sdk',type=Path);p.add_argument('--prior',type=Path);p.add_argument('--workspace-sdk',type=Path);p.add_argument('--caolib',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
sdk=a.sdk.resolve();R=Path(__file__).resolve().parents[2];n=sdk/'native-toolchain/experimental/linux-x64';t=sdk/'native-toolchain/linux-x64';env={'PATH':'/nonexistent'}
def run(*args,data=None,root=env,want=0):
 r=sp.run(args,input=data,capture_output=True,env=root,timeout=300)
 assert r.returncode==want,(args[:6],r.returncode,r.stderr[-500:])
 return r.stdout
def u(b,o,k=4):return int.from_bytes(b[o:o+k],'little')
def put(b,o,v,k=4):b[o:o+k]=v.to_bytes(k,'little')
def sha(b):return hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory() as td:
 w=Path(td);abi=R/'examples/native/provider/spark.tsv';bind=R/'examples/native/static-provider.caobind';src=R/'examples/native/static-provider.cao';ident=w/'id';digest=w/'digest';al=w/'abi.lock'
 digest.write_bytes(run(n/'cao-sha256',t,abi));run(n/'cao-abi-envelope',t,abi,ident);al.write_bytes(run(n/'cao-sha256',t,abi,'--emit-lock',ident))
 def lock(obj):
  lk=obj.with_suffix('.lock');lk.write_bytes(run(n/'cao-sha256',t,obj,'--emit-object-lock',ident,digest));return lk
 def build(obj,lk,out,root=sdk,want=0):
  run(root/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound','--provider-object',root,out,src,bind,abi,al,obj,lk,want=want)
  if want:assert not out.exists();return
  return run(out,data=b'\x01').hex()
 f=R/'verification/two-object-ro'
 body=(f/'spark.S').read_text().replace('cao_spark_provider:', '.type cao_spark_provider,@function\ncao_spark_provider:').replace('.global cao_post_bias','.size cao_spark_provider, .-cao_spark_provider\n.global cao_post_bias').replace('cao_post_bias:', '.type cao_post_bias,@function\ncao_post_bias:')
 body+='\n'+(f/'helper.S').read_text().replace('cao_test_bias:', '.type cao_test_bias,@function\ncao_test_bias:')+'\n.p2align 4\n'
 body=body.replace('.text\n','.section .text.high,"ax",@progbits\n')
 def gen(obj,padding):
  code=''.join(f'.section .meta{j:05d},"",@progbits\n.fill 16,1,{j%256}\n' for j in range(padding))+body
  sp.run(['as','--64','-o',obj],input=code.encode(),check=True)
  return bytearray(obj.read_bytes())
 small=w/'tiny.o';probe=gen(small,0);base=u(probe,60,2)
 cases=[];negative=[];expected=None
 for count in (255,256,257,1024,65279):
  obj=w/f'p{count}.o';b=gen(obj,count-base);assert u(b,60,2)==count
  sh=u(b,40,8);rows=[sh+64*i for i in range(count)];sym=next(r for r in rows if u(b,r+4)==2);rels=[r for r in rows if u(b,r+4)==4]
  max_code=max(u(b,r+44) for r in rels);symidx=(sym-sh)//64
  # Verify the independent native preflight and pure Cao record lengths.
  hr=run(t/'native-provider-elf-header',data=bytes(b[:64])+b'\xa5');assert hr==b[40:44]+b[60:64]+b'\xa8'
  head=w/'head';head.write_bytes(hr);frame=run(n/'cao-object-frames','s',obj,head);assert len(frame)==65*count+1
  facts=run(t/'native-provider-elf-sections',data=frame);assert len(facts)==52*count+1 and facts[-1]==0xa8
  factfile=w/'facts';factfile.write_bytes(facts)
  sy=run(t/'native-provider-elf-symbols',data=run(n/'cao-object-frames','y',obj,factfile));assert sy[-1]==0xa8 and len(sy)==u(b,sym+32,8)+1
  lk=lock(obj);out=w/f'app-{count}';start=time.monotonic();result=build(obj,lk,out);elapsed=time.monotonic()-start
  assert result=='0c06ffff',result
  if expected is None:expected=out.read_bytes()
  assert out.read_bytes()==expected
  if a.prior:
   # Previous raw header receipt could only encode shstrndx <=255.
   old=w/f'prior-{count}';build(obj,lk,old,a.prior.resolve(),want=0 if count<=256 else 1)
   if count<=256:assert old.read_bytes()==expected
  cases.append({'sections':count,'object_bytes':len(b),'code_index':max_code,'symbol_table_index':symidx,'shstrndx':u(b,62,2),'rela_sections':len(rels),'section_frame_bytes':len(frame),'facts_bytes':len(facts),'result':result,'exact':True,'build_seconds':round(elapsed,3)})
 def reject(label,mutate):
  bb=bytearray(b);mutate(bb);bad=w/('bad-'+label+'.o');bad.write_bytes(bb);build(bad,lock(bad),w/('reject-'+label),want=1);negative.append(label)
 reject('reserved-section-count',lambda b:put(b,60,0xff00,2))
 reject('zero-extended-count',lambda b:put(b,60,0,2))
 reject('bad-shstrndx',lambda b:put(b,62,0xffff,2))
 reject('truncated-section-table',lambda b:b.__delitem__(slice(len(b)-1,len(b))))
 reject('bad-table-offset',lambda b:put(b,40,0xffffffffffffffff,8))
 reject('bad-symbol-link',lambda b:put(b,sym+40,65279))
 reject('bad-relocation-target',lambda b:put(b,rels[0]+44,65279))
 reject('bad-symbol-section',lambda b:put(b,u(b,sym+24,8)+24+6,0xffff,2))
 # Independently exercise the sorted interval overlap check.
 candidates=[r for r in rows if u(b,r+4)==1 and u(b,r+32,8)==16 and not u(b,r+8,8)]
 assert len(candidates)>65000
 reject('late-nonalloc-overlap',lambda b:put(b,candidates[-1]+24,u(b,candidates[0]+24,8),8))
 # Real extended numbering fixture, not a forged count.
 ext=w/'extended.o';eb=gen(ext,65280-base);assert u(eb,60,2)==0 and u(eb,u(eb,40,8)+32,8)>=65280
 build(ext,lock(ext),w/'reject-real-extended',want=1);negative.append('real-extended-count')
 # Reordering the header references is not required to detect nonmonotone file intervals.
 swap=bytearray(b);x,y=candidates[0],candidates[-1];vx=u(swap,x+24,8);vy=u(swap,y+24,8);put(swap,x+24,vy,8);put(swap,y+24,vx,8)
 perm=w/'permuted.o';perm.write_bytes(swap);permout=w/'permuted';assert build(perm,lock(perm),permout)=='0c06ffff' and permout.read_bytes()==expected
 # Standalone frame rejects the old 8-byte receipt after coordinated upgrade.
 head.write_bytes(hr[:7]+b'\xa8');run(n/'cao-object-frames','s',obj,head,want=1);negative.append('old-header-receipt')
 if a.workspace_sdk:
  # Native workspace computes the exact lock; caolib invokes the raw single-provider path.
  g=a.workspace_sdk.resolve();pkg=w/'pkg';(pkg/'fragments').mkdir(parents=True);(pkg/'LICENSE').write_bytes((R/'stdlib/source/LICENSE').read_bytes());(pkg/'fragments/app.cao').write_bytes(src.read_bytes());(pkg/'cao.index').write_text('CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n')
  run(g/'cao-workspace-build','--sdk-pack',g,pkg,pkg/'cao.index',pkg/'cao.package')
  pd=run(g/'cao-integrity','sha256',pkg/'cao.package').decode().strip();reg=w/'reg';run(g/'cao-workspace-build','--sdk-registry',g,reg,pkg,pd,'-')
  ws=w/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n');resolved=w/'res';run(g/'cao-workspace-range',g/'cao-workspace-replay',g/'cao-integrity',reg,ws,resolved)
  if a.caolib:
   m=w/'managed';run(a.caolib.resolve(),'deps-exe',reg,ws,resolved/'cao.resolved',sdk,m,bind,'--provider-object',abi,al,obj,lk)
   assert m.read_bytes()==expected and run(m,data=b'\x01').hex()=='0c06ffff'
 result={'cases':cases,'negative':negative,'reordered_intervals_exact':True,'prior_checked':bool(a.prior),'workspace_lock':bool(a.workspace_sdk),'caolib_raw':bool(a.workspace_sdk and a.caolib),'native_linux_x64':True,'empty_path':True}
 a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
