#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual large program-header and dynamic table loader-view fixtures."""
import argparse, hashlib, json, subprocess as sp, tempfile
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('sdk',type=Path);p.add_argument('--workspace-sdk',type=Path);p.add_argument('--caolib',type=Path);p.add_argument('--prior',type=Path);p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args();R=Path(__file__).resolve().parents[2];sdk=a.sdk.resolve();n=sdk/'native-toolchain/experimental/linux-x64';t=sdk/'native-toolchain/linux-x64';env={'PATH':'/nonexistent'};src=R/'examples/native/static-provider.cao'
sha=lambda b:hashlib.sha256(b).hexdigest()
def run(*args,data=None,env=env,want=0):
 r=sp.run(args,input=data,capture_output=True,env=env,timeout=300)
 assert r.returncode==want,(args[:5],r.returncode,r.stderr[:500]);return r.stdout
def host(*args,data=None):return sp.run(args,input=data,check=True,capture_output=True).stdout
def u(b,o,width=4):return int.from_bytes(b[o:o+width],'little')
def put(b,o,v,width=4):b[o:o+width]=v.to_bytes(width,'little')
def sections(b):
 sh=u(b,40,8);num=u(b,60,2);names=sh+64*u(b,62,2);sn=u(b,names+24,8)
 return {b[sn+u(b,x):].split(b'\0',1)[0].decode(): (u(b,x+24,8),u(b,x+32,8)) for x in range(sh,sh+64*num,64)}
def strip(b):
 put(b,40,0,8);put(b,58,0,2);put(b,60,0,2);put(b,62,0,2)
with tempfile.TemporaryDirectory() as td:
 w=Path(td);bind=w/'bind';bind.write_bytes((R/'examples/native/static-provider.caobind').read_bytes());abi=w/'abi';abi.write_bytes((R/'examples/native/provider/spark.tsv').read_bytes());digest=w/'digest';digest.write_bytes(run(n/'cao-sha256',t,abi));i=w/'id';run(n/'cao-abi-envelope',t,abi,i);al=w/'abi.lock';al.write_bytes(run(n/'cao-sha256',t,abi,'--emit-lock',i))
 def lock(o):
  lk=o.with_suffix('.lock');lk.write_bytes(run(n/'cao-sha256',t,o,'--emit-object-lock',i,digest));return lk
 spark=w/'spark.o';host('as','--64','-o',spark,data=(R/'verification/two-object-ro/spark.S').read_bytes()+(R/'verification/linux-x64-bound-writable/storage.inc').read_bytes());sl=lock(spark)
 def asm(o,source):host('as','--64','-o',o,data=(source+'.section .note.GNU-stack,"",@progbits\n').encode())
 def provider(name,version=None):
  o=w/'provider.o';ref=name if not version else 'requested'
  asm(o,'.text\n'+(f'.symver requested,{name}@{version}\n' if version else '')+f'.globl cao_test_bias\n.type cao_test_bias,@function\ncao_test_bias:\n push %r8\n push %r9\n push %rbx\n call {ref}\n pop %rbx\n pop %r9\n pop %r8\n ret\n')
  return o,lock(o)
 def direct(obj,tail,out,root=sdk):
  return (root/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound-two',root,out,src,bind,abi,al,spark,sl,*obj,'cao_spark_provider',*tail)
 cases=[];negative=[];managed={};managed_cases=[]
 def headers(b):
  off=u(b,32,8);num=u(b,56,2)
  return [off+56*j for j in range(num)]
 def fixture(ph,extent,late=False):
  lib=w/f'libph{ph}dy{extent}.so';script=w/'layout.ld'
  # PT_DYNAMIC is deliberately the last program-header row.
  layout='PHDRS { text PT_LOAD FILEHDR PHDRS FLAGS(5); data PT_LOAD FLAGS(6); stack PT_GNU_STACK FLAGS(6);\n'+''.join(f'n{j} PT_NULL;\n' for j in range(ph-4))+' dyn PT_DYNAMIC FLAGS(6); }\n'
  layout+='SECTIONS { . = SIZEOF_HEADERS; .hash : { *(.hash) } :text .gnu.hash : { *(.gnu.hash) } :text .dynsym : { *(.dynsym) } :text .dynstr : { *(.dynstr) } :text .text : { *(.text) } :text . = ALIGN(0x1000); .dynamic : { *(.dynamic) . = '+str(extent)+'; } :data :dyn .data : { *(.data) } :data /DISCARD/ : { *(.note.GNU-stack) } }'
  script.write_text(layout);host('ld','-shared','--hash-style=both','-soname',lib.name,'-T',script,'-o',lib,high)
  raw=bytearray(lib.read_bytes());rows=headers(raw);dy=rows[-1];assert len(rows)==ph and u(raw,dy)==2
  off=u(raw,dy+8,8);assert u(raw,dy+32,8)==extent and sections(raw)['.dynamic']==(off,extent)
  tag_index=0
  if late:
   # Move the real linker-generated dynamic entries after 4097 valid DT_DEBUG
   # entries. Real loader must reach the late SONAME, hash and symbol tables.
   actual=[]
   for j in range(extent//16):
    tag=u(raw,off+16*j,8)
    if not tag:break
    actual.append(raw[off+16*j:off+16*j+16])
   assert len(actual)>0 and 4097+len(actual)<extent//16
   for j in range(4097):
    put(raw,off+16*j,21,8);put(raw,off+16*j+8,0,8)
   for j,entry in enumerate(actual,4097):raw[off+16*j:off+16*j+16]=entry
   tag_index=4097
  strip(raw);lib.write_bytes(raw)
  return lib,raw,dy,off,tag_index
 high=w/'high.o';asm(high,'.text\n.globl high_segments\n.type high_segments,@function\nhigh_segments: mov $1,%eax; ret\n')
 obj=provider('high_segments')
 def reject(label,raw,mutate):
  bad=w/('bad-'+label+'.so');b=bytearray(raw);mutate(b);bad.write_bytes(b)
  out=w/('reject-'+label);run(*direct(obj,['--shared',bad],out),want=1);assert not out.exists();negative.append(label)
 for ph,extent,late in [(256,65536,False),(257,65536,False),(256,65552,False),(300,131072,True)]:
  lib,raw,dy,off,tag_index=fixture(ph,extent,late)
  explicit=w/'explicit';auto=w/'auto';pin=w/'pin';prior=w/'prior'
  for f in (explicit,auto,pin,prior):f.unlink(missing_ok=True)
  run(*direct(obj,['--dynamic',lib.name,'high_segments'],explicit))
  run(*direct(obj,['--shared',lib],auto));run(*direct(obj,['--shared-pin',lib,sha(raw)],pin))
  expected=explicit.read_bytes();assert expected==auto.read_bytes()==pin.read_bytes()
  actual=run(pin,data=b'\1',env={**env,'LD_LIBRARY_PATH':str(w)});assert actual.hex()=='9a06ffff'
  exceeds=ph>256 or extent>65536
  if a.prior:
   run(*direct(obj,['--shared',lib],prior,a.prior.resolve()),want=1 if exceeds else 0)
   assert (not prior.exists()) if exceeds else prior.read_bytes()==expected
  cases.append({'file':lib.name,'bytes':len(raw),'program_headers':ph,'dynamic_header_index':ph-1,'dynamic_bytes':extent,'first_real_dynamic_tag_index':tag_index,'result':actual.hex(),'exact':True,'exceeds_old_limit':exceeds})
  if late:
   managed_cases.append((lib,'high_segments',None,raw,expected))
   reject('zero-phnum',raw,lambda b:put(b,56,0,2))
   reject('unsupported-PN_XNUM',raw,lambda b:put(b,56,65535,2))
   reject('truncated-phdr-span',raw,lambda b:put(b,56,65534,2))
   reject('bad-phentsize',raw,lambda b:put(b,54,55,2))
   reject('bad-phoff',raw,lambda b:put(b,32,0xfffffffffffffff8,8))
   reject('phoff-over-header',raw,lambda b:put(b,32,0,8))
   reject('duplicate-dynamic',raw,lambda b:put(b,headers(b)[3],2))
   reject('empty-dynamic',raw,lambda b:put(b,dy+32,0,8))
   reject('odd-dynamic-size',raw,lambda b:put(b,dy+32,extent-1,8))
   reject('dynamic-over-memsz',raw,lambda b:put(b,dy+40,extent-16,8))
   reject('dynamic-unmapped',raw,lambda b:put(b,dy+16,0xfffffffffffffff0,8))
   reject('dynamic-file-offset-mismatch',raw,lambda b:put(b,dy+8,off+16,8))
   def missing_null(b):
    for j in range(extent//16):
     if not u(b,off+16*j,8):put(b,off+16*j,21,8)
   reject('missing-terminator',raw,missing_null)
   def too_large(b):
    put(b,dy+32,0xfffffffffffffff0,8);put(b,dy+40,0xfffffffffffffff0,8)
   reject('dynamic-span-overflow',raw,too_large)
 if a.workspace_sdk:
  g=a.workspace_sdk.resolve();pkg=w/'pkg';(pkg/'fragments').mkdir(parents=True);(pkg/'LICENSE').write_bytes((R/'stdlib/source/LICENSE').read_bytes());(pkg/'fragments/app.cao').write_bytes(src.read_bytes());(pkg/'cao.index').write_text('CAO-INDEX\t1\npackage\tcao-check\t1.0.0\nfile\tfragment\tapp\n')
  run(g/'cao-workspace-build','--sdk-pack',g,pkg,pkg/'cao.index',pkg/'cao.package')
  pkgdigest=run(g/'cao-integrity','sha256',pkg/'cao.package').decode().strip();reg=w/'reg';run(g/'cao-workspace-build','--sdk-registry',g,reg,pkg,pkgdigest,'-')
  ws=w/'workspace';ws.write_text('CAO-WORKSPACE\t1\nrequire\tcao-check\t1.0.0\nuse\tcao-check\tfragment\tapp\n');resolved=w/'res';run(g/'cao-workspace-range',g/'cao-workspace-replay',g/'cao-integrity',reg,ws,resolved)
  for lib,sym,version,raw,expected in managed_cases:
   obj=provider(sym,version);tail=['--shared-pin',lib,sha(raw)];objects=(spark,sl,*obj,'cao_spark_provider');out=w/('managed-'+lib.name)
   run(g/'cao-workspace-build','--sdk-locked-bound-many',g,sdk,reg,ws,resolved/'cao.resolved',out,bind,abi,al,*objects,*tail);assert (out/'app').read_bytes()==expected
   assert run(out/'app',data=b'\1',env={**env,'LD_LIBRARY_PATH':str(w)}).hex()=='9a06ffff'
   managed[lib.name]={'native_locked':True}
   if a.caolib:
    for name,tail in [('raw',['--shared',lib]),('pin',tail)]:
     result=w/('caolib-'+name+'-'+lib.name);run(a.caolib.resolve(),'deps-exe',reg,ws,resolved/'cao.resolved',sdk,result,bind,'--provider-objects',abi,al,*objects,*tail);assert result.read_bytes()==expected;assert run(result,data=b'\1',env={**env,'LD_LIBRARY_PATH':str(w)}).hex()=='9a06ffff'
    managed[lib.name]['caolib_raw_and_pin']=True
 receipt={'native_linux_x64':True,'empty_path':True,'cases':cases,'negative':negative,'managed':managed,'prior_checked':bool(a.prior)}
 a.receipt.write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps(receipt,indent=2))
