#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Pure Cao field receipts and the official wide raw ELF provider build."""
import hashlib,json,os,pathlib,struct,subprocess,sys,tempfile
P=pathlib.Path
R=P(__file__).resolve().parents[2]
SDK=P(sys.argv[1]).resolve() if len(sys.argv)>1 else R
OLD=os.getenv('CAO_TEST_OLD_LINK')
T=SDK/'native-toolchain/linux-x64';N=SDK/'native-toolchain/experimental/linux-x64'
def h(b):return hashlib.sha256(b).hexdigest()
def invoke(*args,inp=None):
 return subprocess.run(list(map(str,args)),input=inp,capture_output=True,env={'PATH':'/nonexistent'},timeout=180)
def run(*args,inp=None,ok=True):
 p=invoke(*args,inp=inp);assert (p.returncode==0)==ok,(args,p.returncode,p.stderr[-500:]);return p.stdout
def dec(tool,data,root=SDK):
 return run(root/'native-toolchain/linux-x64'/('native-provider-elf-'+tool),inp=data)
def frame(rows):
 return b''.join(b'\xa5'+x for x in rows)+b'\xa6'
def sym(name=0,info=18,other=0,sec=1,value=0,size=1):
 return struct.pack('<IBBHQQ',name,info,other,sec,value,size)
def symout(s):
 return s[6:8]+s[4:6]+s[:4]+s[8:]
def rela(site=0,typ=2,idx=1,add=-4):
 return struct.pack('<QQq',site,(idx<<32)|typ,add)
def relaout(r):
 return r[:4]+r[8:9]+r[12:16]+r[16:20]
hdr=bytearray((R/'examples/native/provider/ember.o').read_bytes()[:64])
cases=0;negative=0
def positive(tool,raw,expected):
 global cases
 assert dec(tool,raw)==expected,(tool,raw[:80],dec(tool,raw).hex(),expected.hex())
 cases+=1
def negative_case(tool,raw):
 global negative
 # The pure Cao parsers signal rejection by absence of the exact final
 # seal (earlier complete records may have been written). The public gate
 # validates exact count and length before use.
 r=invoke(T/('native-provider-elf-'+tool),inp=raw)
 assert r.returncode or not r.stdout.endswith(b'\xa8'),(tool,raw[:80],r.stdout.hex())
 negative+=1
for x in [0,64,0xffffff,0x1000000,0x1000001,0x7fffffff,0xffffffff]:
 raw=hdr.copy();struct.pack_into('<Q',raw,40,x)
 positive('header',bytes(raw)+b'\xa5',struct.pack('<I',x)+raw[60:64]+b'\xa8')
 if OLD and x<=0xffffff:
  z=dec('header',bytes(raw)+b'\xa5',P(OLD).resolve());assert z==struct.pack('<I',x)[:3]+raw[60:63]+b'\xa8'
for x in [0x100000000,0xffffffffffffffff]:
 raw=hdr.copy();struct.pack_into('<Q',raw,40,x);negative_case('header',bytes(raw)+b'\xa5')
for i in range(65):negative_case('header',(bytes(hdr)+b'\xa5')[:i])
# Byte-accurate compatibility for each low field. New outputs have exactly
# one extra byte in the formerly narrow field.
fixed={0:127,1:69,2:76,3:70,4:2,5:1,6:1,7:0,8:0,16:1,17:0,18:62,19:0,20:1,
       **{i:0 for i in range(21,40)},**{i:0 for i in range(44,52)},52:64,53:0,54:0,55:0,56:0,57:0,58:64,59:0}
for i,k in fixed.items():
 b=hdr.copy();b[i]=(k+1)%256;negative_case('header',bytes(b)+b'\xa5')
rows=[bytes(24)]
for i,x in enumerate([0,1,0xffffff,0x1000000,0x1000001,0x7fffffff,0xffffffff]):
 rows.append(sym(x,18,i%4,1+i,0x100000000+i,0x200000000+i))
positive('symbols',frame(rows),b''.join(symout(x) for x in rows)+b'\xa8')
for sec in [1,2,127,255,256,257,0xfeff,0xfff1]:
 row=sym(0x1000001,18,3,sec,123,456);positive('symbols',frame([bytes(24),row]),bytes(24)+symout(row)+b'\xa8')
for s in [sym(1,18,4,1),sym(1,18,0,0),sym(1,18,0,0xff00),sym(1,18,0,0xfff2)]:
 negative_case('symbols',frame([bytes(24),s]))
negative_case('symbols',frame([bytes(24)]))
negative_case('symbols',frame([sym(1),sym(2)]))
for i in range(51):negative_case('symbols',frame([bytes(24),sym(0x1000001)])[:i])
rows=[]
for x in [0,1,0xffffff,0x1000000,0x1000001,0x7fffffff,0xffffffff]:
 for a in [-0x80000000,-129,-1,0,127,128,0x7fffffff]:
  r=rela(x,2,0xffffffff,a);rows.append(r)
 rows.append(rela(x,4,1,-4))
positive('rela',frame(rows),b''.join(relaout(x) for x in rows)+b'\xa8')
positive('rela',b'\xa6',b'\xa8')
positive('rela',frame([rela(1,2,65536)]),relaout(rela(1,2,65536))+b'\xa8')
for x in [rela(0x100000000),rela(0xffffffffffffffff),rela(1,1),rela(1,4,1,-3),rela(1,2,0),rela(1,2,1,-0x80000001),rela(1,2,1,0x80000000)]:
 negative_case('rela',frame([x]))
for i in range(26):negative_case('rela',frame([rela(0x1000001)])[:i])
# Exercise sign handling across all 256 possible high addend bytes.
for high in range(256):
 a=int.from_bytes(bytes([0,0,0,high]),'little',signed=True);r=rela(0x1000001,2,1,a)
 positive('rela',frame([r]),relaout(r)+b'\xa8')
 r=bytearray(r);r[20]^=1;negative_case('rela',frame([bytes(r)]))
# True raw provider: original ELF has code, relocation sites and the section
# table past 24 bits. Extend the real string table with a zero-filled prefix;
# rewrite every nonzero st_name to the actual high string offset.
with tempfile.TemporaryDirectory() as td:
 w=P(td);f=R/'verification/two-object-ro'
 src=(f/'spark.S').read_text().replace('cao_spark_provider:', '.type cao_spark_provider,@function\n.zero 16777216\ncao_spark_provider:').replace('.global cao_post_bias','.size cao_spark_provider, .-cao_spark_provider\n.global cao_post_bias').replace('cao_post_bias:', '.type cao_post_bias,@function\ncao_post_bias:')
 helper=(f/'helper.S').read_text().replace('cao_test_bias:', '.type cao_test_bias,@function\ncao_test_bias:')
 obj=w/'raw.o';subprocess.run(['as','--64','-o',obj],input=(src+'\n'+helper+'\n.p2align 4\n').encode(),check=True)
 b=bytearray(obj.read_bytes());sh=struct.unpack_from('<Q',b,40)[0];num=struct.unpack_from('<H',b,60)[0]
 sections=[struct.unpack_from('<IIQQQQIIQQ',b,sh+64*i) for i in range(num)]
 si=next(i for i,s in enumerate(sections) if s[1]==2);sy=sections[si];sti=sy[6];st=sections[sti]
 patches=[struct.unpack_from('<Q',b,i)[0] for s in sections if s[1]==4 for i in range(s[4],s[4]+s[5],24)]
 add=0x1000000;off=len(b);original=bytes(b[st[4]:st[4]+st[5]])
 b.extend(bytes(add));b.extend(original)
 struct.pack_into('<QQ',b,sh+64*sti+24,off,add+len(original))
 names=[]
 for i in range(sy[4],sy[4]+sy[5],24):
  x=struct.unpack_from('<I',b,i)[0]
  if x:struct.pack_into('<I',b,i,x+add);names.append(x+add)
 assert sh>0xffffff and max(patches)>0xffffff and min(names)>0xffffff
 obj.write_bytes(b)
 abi=R/'examples/native/provider/spark.tsv';bind=R/'examples/native/static-provider.caobind';app=R/'examples/native/static-provider.cao'
 ident=w/'id';d=w/'digest';al=w/'abi.lock'
 d.write_bytes(run(N/'cao-sha256',T,abi));run(N/'cao-abi-envelope',T,abi,ident);al.write_bytes(run(N/'cao-sha256',T,abi,'--emit-lock',ident))
 def lock(p):
  l=p.with_suffix('.lock');l.write_bytes(run(N/'cao-sha256',T,p,'--emit-object-lock',ident,d));return l
 def build(p,l,o,root=SDK,ok=True):
  run(root/'native-toolchain/experimental/linux-x64/cao-bound-schedule','--native-bound','--provider-object',root,o,app,bind,abi,al,p,l,ok=ok)
  if ok:return run(o,inp=b'\x01')
  assert not o.exists()
 l=lock(obj);one=w/'one';two=w/'two'
 assert build(obj,l,one)==bytes.fromhex('0c06ffff')
 assert build(obj,l,two)==bytes.fromhex('0c06ffff') and one.read_bytes()==two.read_bytes()
 if OLD:build(obj,l,w/'prior',P(OLD).resolve(),False)
 image=one.read_bytes()
 # Same-size stale lock mutation past all previous budgets, and a
 # freshly locked symbol-name out of the actual string table.
 k=off+add+1; b[k]^=1; obj.write_bytes(b);build(obj,l,w/'tamper',ok=False);b[k]^=1;obj.write_bytes(b)
 bad=w/'bad.o';badbytes=bytearray(b);struct.pack_into('<I',badbytes,sy[4]+24,0xffffffff);bad.write_bytes(badbytes);build(bad,lock(bad),w/'bad-name',ok=False)
 badbytes=bytearray(b);rel=next(s for s in sections if s[1]==4);struct.pack_into('<Q',badbytes,rel[4],0x100000000);bad.write_bytes(badbytes);build(bad,lock(bad),w/'bad-reloc',ok=False)
 badbytes=bytearray(b);struct.pack_into('<Q',badbytes,40,0x100000000);bad.write_bytes(badbytes);build(bad,lock(bad),w/'bad-header',ok=False)
 # Native supervisor rejects unsealed/truncated RELA receipt; matching
 # count must be checked even though the raw native planner revalidates it.
 digest=w/'objdigest';digest.write_bytes(bytes(32)+b'\xa6')
 head=w/'header';head.write_bytes(dec('header',bytes(b[:64])+b'\xa5'))
 rf=w/'relaframe';rf.write_bytes(frame([rela(1)]))
 rr=w/'relareceipt';rr.write_bytes(b'\xa8')
 run(N/'cao-bound-schedule','r','o',digest,head,rf,rr,ok=False)
 rr.write_bytes(relaout(rela(1))+b'\xa8')
 run(N/'cao-bound-schedule','r','o',digest,head,rf,rr)
 print(json.dumps({'receipt_positive':cases,'receipt_negative':negative,'raw_object_bytes':len(b),'section_header_offset':sh,'max_live_relocation_offset':max(patches),'min_live_name_offset':min(names),'actual_string_table_offset':off,'app_bytes':len(image),'app_sha256':h(image),'stdout':'0c06ffff','old_refused':bool(OLD),'actual_negative_builds':4,'missing_rela_receipt_count_refused':True,'old_header_cse4_crp3_refused':bool(OLD)},indent=2))
