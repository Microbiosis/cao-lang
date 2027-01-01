#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Actual wide, individually locked raw provider and native relocation transaction."""
import hashlib,os,pathlib,struct,subprocess,sys,tempfile,json
P=pathlib.Path; R=P(__file__).resolve().parents[2]; SDK=P(sys.argv[1]).resolve() if len(sys.argv)>1 else R
old=os.getenv('CAO_TEST_OLD_LINK')
n=SDK/'native-toolchain/experimental/linux-x64';t=SDK/'native-toolchain/linux-x64'
def run(*args,ok=True,inp=None):
 p=subprocess.run(list(map(str,args)),input=inp,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env={'PATH':'/nonexistent'},timeout=120)
 assert (p.returncode==0)==ok,(args,p.returncode,p.stderr[-500:])
 return p.stdout
def h(b):return hashlib.sha256(b).hexdigest()
with tempfile.TemporaryDirectory() as td:
 w=P(td);abi=R/'examples/native/provider/spark.tsv';bind=R/'examples/native/static-provider.caobind';app=R/'examples/native/static-provider.cao'
 id=w/'id';digest=w/'digest';al=w/'abi.lock';digest.write_bytes(run(n/'cao-sha256',t,abi));run(n/'cao-abi-envelope',t,abi,id);al.write_bytes(run(n/'cao-sha256',t,abi,'--emit-lock',id))
 f=R/'verification/two-object-ro'
 src=(f/'spark.S').read_text().replace('cao_spark_provider:', '.type cao_spark_provider,@function\ncao_spark_provider:').replace('.global cao_post_bias', '.size cao_spark_provider, .-cao_spark_provider\n.global cao_post_bias').replace('cao_post_bias:', '.type cao_post_bias,@function\ncao_post_bias:')
 helper=(f/'helper.S').read_text().replace('cao_test_bias:', '.type cao_test_bias,@function\ncao_test_bias:')
 def build(pad):
  # GNU assembler only for test input; entry and real PC32/PLT32 sites
  # occur after the live section padding.
  code=src.replace('cao_spark_provider:',f'.zero {pad}\n cao_spark_provider:')+'\n'+helper+'\n.p2align 4\n'
  p=w/f'provider-{pad}.o'
  subprocess.run(['as','--64','-o',p],input=code.encode(),check=True)
  return p
 def lock(p):q=p.with_suffix('.lock');q.write_bytes(run(n/'cao-sha256',t,p,'--emit-object-lock',id,digest));return q
 def build_app(p,q,dest,root=SDK,ok=True):
  run(root/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound','--provider-object',root,dest,app,bind,abi,al,p,q,ok=ok)
  if ok:return run(dest,inp=b'\x01')
  assert not dest.exists()
 small=build(0);sl=lock(small);expected=build_app(small,sl,w/'small')
 assert expected==bytes.fromhex('0c06ffff')
 wide=build(2097152);wl=lock(wide);data=wide.read_bytes()
 sh=struct.unpack_from('<Q',data,40)[0];num=struct.unpack_from('<H',data,60)[0]
 rows=[struct.unpack_from('<IIQQQQIIQQ',data,sh+64*i) for i in range(num)]
 patch=[]
 for row in rows:
  if row[1]==4:
   patch.extend(struct.unpack_from('<Q',data,k)[0] for k in range(row[4],row[4]+row[5],24))
 assert len(data)>2097152 and sh>2097152 and max(patch)>2097152, (len(data),sh,patch)
 assert build_app(wide,wl,w/'wide')==expected
 assert build_app(wide,wl,w/'replay')==expected and (w/'wide').read_bytes()==(w/'replay').read_bytes()
 if old:build_app(wide,wl,w/'old',P(old).resolve(),False)
 # Wrong content, re-locked malformed header, relocation overflow, output collision.
 dirty=bytearray(data);dirty[2097152]^=1;wide.write_bytes(dirty)
 build_app(wide,wl,w/'tamper',ok=False)
 wide.write_bytes(data)
 bad=w/'bad.o';bad.write_bytes(data[:-1]);build_app(bad,lock(bad),w/'truncate',ok=False)
 bad.write_bytes(data);q=bytearray(data);rel=next(r for r in rows if r[1]==4);struct.pack_into('<Q',q,rel[4],0xffffffff);bad.write_bytes(q)
 build_app(bad,lock(bad),w/'reloc',ok=False)
 before=(w/'wide').read_bytes()
 run(n/'cao-bound-schedule','--native-bound','--provider-object',SDK,w/'wide',app,bind,abi,al,wide,wl,ok=False)
 assert (w/'wide').read_bytes()==before
 # A sparse unrepresentable raw object is rejected before reading gigabytes.
 huge=w/'huge.o';huge.touch()
 with huge.open('r+b') as out:out.truncate(0x100000000)
 run(n/'cao-front-data','o',huge,ok=False)
 print(json.dumps({'raw_object_bytes':len(data),'section_header_offset':sh,'max_live_relocation_offset':max(patch),'entry_stdout':expected.hex(),'app_sha256':h(before),'full_app_bytes':len(before),'old_refused':bool(old),'refusals':5},indent=2))
