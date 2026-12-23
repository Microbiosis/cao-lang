# SPDX-License-Identifier: MIT
# Run from the repository root on Linux x86-64; harness is verification-only.
from pathlib import Path
import os,struct,subprocess as s,sys,tempfile
n=Path("native-toolchain/experimental/win64").resolve()
f=Path(__file__).resolve().parent
env={"PATH":"/nonexistent"}
with tempfile.TemporaryDirectory() as work:
 w=Path(work)
 h=w/'harness'
 s.run(['cc','-O2','-fPIE','-pie',str(f/'pe-abi-harness.c'),'-o',str(h)],check=True)
 def run(p,data=b''): return s.run([str(h),str(p)],input=data,stdout=s.PIPE,env=env)
 parser=n/'cao-coff-provider.exe'
 emitter=w/'emitter'
 s.run([str(Path('bootstrap/linux-x64/cao').resolve()),str(Path('source/runtime/win64-coff-provider.cao').resolve()),str(emitter)],env=env,check=True)
 assert s.check_output([str(emitter)],env=env)==parser.read_bytes()
 for stem, status in [('provider',42),('provider-rel32',42),('provider-ro',49),('provider-multi-ro',55)]:
  receipt=run(parser,(f/(stem+'.obj')).read_bytes())
  assert receipt.returncode==0 and receipt.stdout==(f/(stem+'.cwp')).read_bytes()
  link=run(n/'cao-coff-pe-link.exe',receipt.stdout)
  assert link.returncode==0
  app=w/(stem+'.exe');app.write_bytes(link.stdout)
  assert (actual:=run(app).returncode)==status,(stem,actual,status)
 raw=(f/'provider-ro.obj').read_bytes()
 rel=struct.unpack_from('<I',raw,44)[0]
 sym=struct.unpack_from('<I',raw,8)[0]
 for offset,fmt,value in [(96,'I',0xc0100040),(96,'I',0x40800040),(80,'I',109),(84,'I',1),(92,'I',1),(rel+8,'H',10),(rel+4,'I',0),(rel,'I',7),(105,'i',-1),(105,'i',4),(sym+26,'I',4),(sym+30,'I',3)]:
  b=bytearray(raw);struct.pack_into('<'+fmt,b,offset,value)
  r=run(parser,b);assert r.returncode==1 and not r.stdout,(offset,value,r.returncode)
 for size in range(len(raw)):
  r=run(parser,raw[:size]);assert r.returncode==1 and not r.stdout
 raw=(f/'provider-multi-ro.obj').read_bytes()
 rel=struct.unpack_from('<I',raw,44)[0]
 sym=struct.unpack_from('<I',raw,8)[0]
 for offset,fmt,value in [(12,'I',10),(rel+14,'I',3),(sym+36,'8s',b'cao_ro'),(sym+44,'I',8),(sym+48,'H',3)]:
  b=bytearray(raw);struct.pack_into('<'+fmt,b,offset,value)
  r=run(parser,b);assert r.returncode==1 and not r.stdout
 print('4 native PE/Win64 ABI fixtures passed; 17 invalid fields and',len(raw),'truncations rejected without output')
