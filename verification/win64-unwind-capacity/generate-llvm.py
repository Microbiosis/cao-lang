#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate original AMD64 COFF objects using the named LLVM assembler."""
import sys,subprocess as sp
from pathlib import Path
mc,output,n,name,value=sys.argv[1:];n=int(n);val=int(value)
lines=['.text']
for i in range(n):
 label=name if i==n-1 else f'.Lfunc{i}'
 if i==n-1: lines += [f'.globl {name}',f'.def {name}; .scl 2; .type 32; .endef']
 lines += [f'.seh_proc {label}',label+':','subq $40,%rsp','.seh_stackalloc 40','.seh_endprologue',f'movl ${val if i==n-1 else 1},%eax','addq $40,%rsp','retq','.seh_endproc']
data=('\n'.join(lines)+'\n').encode()
sp.run([mc,'-triple=x86_64-pc-windows-msvc','-filetype=obj','-o',output],input=data,check=True)
