#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""File-boundary and raw-stream semantics for the actual native compiler."""
import argparse,hashlib,json,os,select,subprocess as sp,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('prior',type=Path);p.add_argument('candidate',type=Path);p.add_argument('runtime',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args();env={'PATH':'/nonexistent'};old=a.prior.resolve();new=a.candidate.resolve();runtime=a.runtime.read_bytes();rows=[]
with tempfile.TemporaryDirectory() as td:
 d=Path(td)
 def compile(src,label,exe,ok):
    f=d/(label+'.cao');f.write_bytes(src);o=d/(label+'.elf');r=sp.run([exe,f,o],env=env,capture_output=True,timeout=120);assert (r.returncode==0)==ok,(label,r.returncode,r.stderr);assert o.exists()==ok
    return o.read_bytes() if ok else None
 for k in (0,1,4094,4095,4096,4097,8191,8192,8193,16384):
    # UTF-8 glyph pairs may span buffer boundaries; ASCII white space is
    # only accepted outside complete pairs.
    src=b' '*k+'操？·艹'.encode()
    x=compile(src,f'valid-{k}-old',old,True);y=compile(src,f'valid-{k}-new',new,True)
    assert x[:256]==y[:256] and x[5632:]==y[5632:] and y[256:5632]==runtime
    out=d/f'valid-{k}-new.elf';assert sp.check_output([out],env=env,timeout=10)==b'\x01'
    for tag,bad in [('nul',b' '*k+b'\0'+b' '),('truncated',b' '*k+'草'.encode()),('split',b' '*k+'草 ·'.encode())]:
      for label,exe in [('old',old),('new',new)]:compile(bad,f'{tag}-{k}-{label}',exe,False)
    rows.append({'padding_bytes':k,'valid_sha256':hashlib.sha256(y).hexdigest(),'negative_each_generation':3})
 # Raw guest input must still return immediately after receiving one byte
 # without requiring stream EOF or a full buffer.
 for exe in (old,new):
    src='·草·艹·草？艹'.encode();name='raw-'+('old' if exe==old else 'new');compile(src,name,exe,True)
    q=sp.Popen([d/(name+'.elf')],stdin=sp.PIPE,stdout=sp.PIPE,env=env)
    try:
      q.stdin.write(b'A');q.stdin.flush();assert select.select([q.stdout],[],[],3)[0];assert os.read(q.stdout.fileno(),1)==b'A'
      q.stdin.write(b'B');q.stdin.flush();q.stdin.close();assert q.stdout.read()==b'66\n';assert q.wait(timeout=3)==0
    finally:
      if q.poll() is None:q.kill();q.wait()
 # Raw source compiler streaming format also remains byte-for-byte except
 # the intentional x64 runtime; its first byte selects target.
 x=sp.check_output([old],input=b'\x02'+'操？·艹'.encode()+b'\0',env=env,timeout=30)
 y=sp.check_output([new],input=b'\x02'+'操？·艹'.encode()+b'\0',env=env,timeout=30)
 assert x[:256]==y[:256] and x[5632:]==y[5632:] and y[256:5632]==runtime
a.receipt.write_text(json.dumps({'schema':'cao-x64-file-buffer-boundary-v1','rows':rows,'interactive_raw_io_exact':True,'raw_compilation_exact_except_runtime':True,'path_empty':True},indent=2)+'\n')
