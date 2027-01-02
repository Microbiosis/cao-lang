#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Measure identical marker->ELF writers; separate CPU/RSS for each child."""
import argparse,json,os,resource,statistics,struct,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('old',type=Path);p.add_argument('new',type=Path);p.add_argument('--receipt',type=Path,required=True);a=p.parse_args()
# fork+wait4 is used with a minimal isolated child; RSS inherited from
# Python can dominate a very small ELF process, so use exec'ed C launcher.
import subprocess as sp
with tempfile.TemporaryDirectory() as td:
 w=Path(td);c=w/'measure.c';launcher=w/'measure'
 c.write_text('''#include <sys/types.h>
#include <sys/wait.h>
#include <sys/resource.h>
#include <unistd.h>
#include <fcntl.h>
#include <stdio.h>
int main(int argc,char **argv){int o=open("/dev/null",O_WRONLY);if(o<0)return 2;pid_t p=fork();if(p<0)return 2;if(!p){dup2(o,1);dup2(o,2);close(o);char *env[]={"PATH=",0};execve(argv[1],argv+1,env);_exit(127);}int status;struct rusage r;if(wait4(p,&status,0,&r)!=p||!WIFEXITED(status)||WEXITSTATUS(status))return 1;double cpu=1000.0*(r.ru_utime.tv_sec+r.ru_stime.tv_sec)+0.001*(r.ru_utime.tv_usec+r.ru_stime.tv_usec);printf("%.6f %ld\\n",cpu,r.ru_maxrss);return 0;}
''')
 sp.run(['cc','-O2',c,'-o',launcher],check=True)
 results={}
 for n in (8,1025):
  b=w/'base';code=b''.join(b'\x0f\x0b'+(b'CAO-DYN-IMPORT-'+bytes([49+i]) if i<8 else b'CAO-DYN-IMP!'+struct.pack('<I',i)) for i in range(n))
  base=bytearray(4096)+code;base[:16]=b'\x7fELF\x02\x01\x01'+bytes(9)
  struct.pack_into('<HHIQQQI6H',base,16,2,62,1,0x401000,64,0,0,64,56,2,0,0,0)
  struct.pack_into('<II6Q',base,64,1,5,0,0x400000,0x400000,len(base),len(base),4096)
  struct.pack_into('<II6Q',base,120,0x6474e551,6,0,0,0,0,0,16);b.write_bytes(base)
  args=['--imports',*[x for i in range(n) for x in (f'l{i%257}.so',f'f{i}', 'func','-')]]
  choices=[a.old.resolve(),a.new.resolve()] if n==8 else [a.new.resolve()];vals=[[] for _ in choices]
  if n==8:
   assert sp.check_output([choices[0],b,*args],env={'PATH':''})==sp.check_output([choices[1],b,*args],env={'PATH':''})
  for j in range(12):
   order=range(len(choices)) if j%2==0 else reversed(range(len(choices)))
   for k in order:vals[k].append([float(x) for x in sp.check_output([launcher,choices[k],b,*args]).split()])
  results[str(n)]={label:{'median_cpu_ms':statistics.median(v[0] for v in values),'median_peak_KiB':statistics.median(v[1] for v in values)} for label,values in zip(('prior','new') if n==8 else ('new',),vals)}
 a.receipt.write_text(json.dumps(results,indent=2)+'\n');print(results)
