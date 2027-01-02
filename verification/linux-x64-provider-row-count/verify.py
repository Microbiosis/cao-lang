#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Real raw provider symbol count / relocation rows, U32 live symbol ordinal."""
import argparse,hashlib,json,struct,subprocess as sp,tempfile,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('sdk',type=Path);p.add_argument('--prior',type=Path);p.add_argument('--workspace-sdk',type=Path);p.add_argument('--caolib',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
sdk=a.sdk.resolve();R=Path(__file__).resolve().parents[2];n=sdk/'native-toolchain/experimental/linux-x64';t=sdk/'native-toolchain/linux-x64';env={'PATH':'/nonexistent'}
def run(*args,data=None,want=0):
 r=sp.run(args,input=data,capture_output=True,env=env,timeout=300)
 assert r.returncode==want,(args[:6],r.returncode,r.stderr[-500:]);return r.stdout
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
 body=(R/'verification/two-object-ro/spark.S').read_text().split('.section .rodata')[0].replace('cao_spark_provider:', '.type cao_spark_provider,@function\ncao_spark_provider:').replace('.global cao_post_bias','.size cao_spark_provider, .-cao_spark_provider\n.global cao_post_bias').replace('cao_post_bias:', '.type cao_post_bias,@function\ncao_post_bias:')
 body+='''
.text
.global cao_test_bias
.type cao_test_bias,@function
.p2align 4
cao_test_bias:
 lea r11,[rip+high_cell]
 movsxd rdx,dword ptr [r11]
 add r11,rdx
 add eax,dword ptr [r11]
 jmp cao_post_bias
.p2align 4
.global high_value
.type high_value,@object
high_value: .long 3
.size high_value,4
.p2align 4
.section .rodata,"a",@progbits
.p2align 4
'''
 def gen(obj,pads,relas):
  # These aliases are actual symbol-table rows pointing to one existing code
  # location. Each of the rodata cells is a real PC32 patch, and the very last
  # one is dereferenced by cao_test_bias at runtime.
  code='.intel_syntax noprefix\n.text\n'+''.join(f'.globl pad_{j:06d}\npad_{j:06d}:\n' for j in range(pads))+body+f'.rept {relas-1}\n.long high_value - .\n.endr\n.global high_cell\n.type high_cell,@object\nhigh_cell: .long high_value - .\n.size high_cell,4\n'
  sp.run(['as','--64','-o',obj],input=code.encode(),check=True);return bytearray(obj.read_bytes())
 def facts(b):
  sh=u(b,40,8);rows=[sh+64*i for i in range(u(b,60,2))];sym=next(r for r in rows if u(b,r+4)==2);rels=[r for r in rows if u(b,r+4)==4]
  return sym,rels,u(b,sym+32,8)//24,sum(u(b,r+32,8)//24 for r in rels)
 # Probe base symbol count and fixed code relocation rows.
 tiny=w/'tiny.o';x=gen(tiny,0,1);_,_,base,base_relas=facts(x)
 cases=[];negative=[];by_relas={}
 # Independent boundary cases and combined maximum. 70,011 symbol rows
 # and 70,000 relocation rows exercise an actual >U16 r_info symbol.
 for ns,nr in [(base,base_relas),(43690,43690),(43691,43690),(base,43691),(base,70000),(70011,base_relas),(70011,70000)]:
  obj=w/f'p{ns}-{nr}.o';b=gen(obj,ns-base,nr-base_relas+1);sym,rels,actual_ns,actual_nr=facts(b)
  assert (actual_ns,actual_nr)==(ns,nr)
  real_relocs=[(u(b,k,8),u(b,k+12),u(b,k+8)) for r in rels for k in range(u(b,r+24,8),u(b,r+24,8)+u(b,r+32,8),24)]
  max_index=max(q[1] for q in real_relocs);assert max_index==ns-1
  hr=run(t/'native-provider-elf-header',data=bytes(b[:64])+b'\xa5');head=w/'head';head.write_bytes(hr)
  section_frame=run(n/'cao-object-frames','s',obj,head);fr=run(t/'native-provider-elf-sections',data=section_frame);ff=w/'facts';ff.write_bytes(fr)
  sf=run(n/'cao-object-frames','y',obj,ff);rf=run(n/'cao-object-frames','r',obj,ff)
  assert len(sf)==25*ns+1 and len(rf)==25*nr+1
  sr=run(t/'native-provider-elf-symbols',data=sf);rr=run(t/'native-provider-elf-rela',data=rf)
  assert len(sr)==24*ns+1 and len(rr)==13*nr+1 and sr[-1]==rr[-1]==0xa8
  assert max(u(rr,j+5) for j in range(0,len(rr)-1,13))==max_index
  lk=lock(obj);out=w/f'app-{ns}-{nr}';start=time.monotonic();result=build(obj,lk,out);elapsed=time.monotonic()-start
  assert result=='0c06ffff',result
  image=out.read_bytes()
  if nr in by_relas:assert image==by_relas[nr]
  else:by_relas[nr]=image
  if a.prior:
   old=w/f'prior-{ns}-{nr}';exceeds=ns>43690 or nr>43690;build(obj,lk,old,a.prior.resolve(),want=1 if exceeds else 0)
   if not exceeds:assert old.read_bytes()==image
  cases.append({'symbol_rows':ns,'relocation_rows':nr,'highest_live_symbol_index':max_index,'object_bytes':len(b),'symbol_frame_bytes':len(sf),'rela_frame_bytes':len(rf),'rela_receipt_bytes':len(rr),'result':result,'exact_same_layout':True,'build_seconds':round(elapsed,3)})
 # Verify last real patch (runtime uses it) and malformed high index/site.
 r=rels[-1];last=u(b,r+24,8)+u(b,r+32,8)-24
 def reject(label,mutate):
  bb=bytearray(b);mutate(bb);bad=w/('bad-'+label+'.o');bad.write_bytes(bb);build(bad,lock(bad),w/('reject-'+label),want=1);negative.append(label)
 reject('symbol-index-equals-count',lambda b:put(b,last+12,ns))
 reject('symbol-index-u32-max',lambda b:put(b,last+12,0xffffffff))
 reject('zero-symbol-index',lambda b:put(b,last+12,0))
 reject('bad-relocation-type',lambda b:put(b,last+8,3))
 reject('overlapping-patches',lambda b:put(b,last,u(b,last-24,8),8))
 reject('relocation-out-of-section',lambda b:put(b,last,0xffffffff,8))
 reject('late-unknown-symbol-section',lambda b:put(b,u(b,sym+24,8)+24*(ns-1)+6,0xffff,2))
 reject('truncated-table',lambda b:b.__delitem__(slice(len(b)-1,len(b))))
 # Same-sized old lock tampering.
 dirty=bytearray(b);dirty[last+12]^=1;obj.write_bytes(dirty);build(obj,lk,w/'reject-stale-lock',want=1);obj.write_bytes(b);negative.append('stale-lock')
 # Independent supervisor rejects old 11-byte receipt for a valid record.
 one=rf[:25]+b'\xa6';rfp=w/'one-rela';rfp.write_bytes(one);rrp=w/'one-receipt';one_receipt=run(t/'native-provider-elf-rela',data=one)
 assert len(one_receipt)==14
 rrp.write_bytes(one_receipt[:7]+one_receipt[9:]);od=w/'digest-raw';od.write_bytes(bytes(32)+b'\xa6')
 run(n/'cao-bound-schedule','r','o',od,head,rfp,rrp,want=1);negative.append('old-11-byte-receipt')
 rrp.write_bytes(one_receipt);run(n/'cao-bound-schedule','r','o',od,head,rfp,rrp)
 if a.workspace_sdk:
  g=a.workspace_sdk.resolve();pkg=w/'pkg';(pkg/'fragments').mkdir(parents=True);(pkg/'LICENSE').write_bytes((R/'stdlib/source/LICENSE').read_bytes());(pkg/'fragments/app.cao').write_bytes(src.read_bytes());(pkg/'cao.index').write_text('CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n')
  run(g/'cao-workspace-build','--sdk-pack',g,pkg,pkg/'cao.index',pkg/'cao.package')
  pd=run(g/'cao-integrity','sha256',pkg/'cao.package').decode().strip();reg=w/'reg';run(g/'cao-workspace-build','--sdk-registry',g,reg,pkg,pd,'-')
  ws=w/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n');resolved=w/'res';run(g/'cao-workspace-range',g/'cao-workspace-replay',g/'cao-integrity',reg,ws,resolved)
  if a.caolib:
   m=w/'managed';run(a.caolib.resolve(),'deps-exe',reg,ws,resolved/'cao.resolved',sdk,m,bind,'--provider-object',abi,al,obj,lk)
   assert m.read_bytes()==by_relas[nr] and run(m,data=b'\x01').hex()=='0c06ffff'
 result={'cases':cases,'negative':negative,'prior_checked':bool(a.prior),'workspace_lock':bool(a.workspace_sdk),'caolib_raw':bool(a.workspace_sdk and a.caolib),'native_linux_x64':True,'empty_path':True}
 a.receipt.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
