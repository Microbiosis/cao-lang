#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate genuine AMD64 COFF BigObj from LLVM MC; no header rewriting."""
import argparse,subprocess as sp
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('llvm_mc');p.add_argument('output',type=Path);p.add_argument('--sections',type=int,default=65538);a=p.parse_args()
a.output.mkdir(parents=True,exist_ok=True)
# 3 defaults + 65530 filler sections + 5 live sections:
# exercise 65534/65535/65536 and high section auxiliary references.
n=a.sections
src=a.output/'bigobj.s'
with src.open('w') as f:
 for i in range(n-8,0,-1):
  f.write(f'.section .text$part{i:05d},"xr"\n.p2align 0\n.long {i}\n')
 f.write('.section .text$tail,"xr"\n.p2align 0\n.globl a_tail\n.def a_tail; .scl 2; .type 32; .endef\na_tail:\nmovl $42,%eax\nretq\n')
 f.write('.section .data$last,"dw"\n.p2align 0\n.globl rw_tail\nrw_tail:\n.long 7\n')
 f.write('.section .text$zlast,"xr"\n.p2align 0\n.globl b_tail\n.def b_tail; .scl 2; .type 32; .endef\nb_tail:\nmovl $13,%eax\nretq\n')
 f.write('.section .data$top,"dw"\n.p2align 0\n.globl top_data\ntop_data:\n.long 9\n')
 f.write('.section .text$highest,"xr"\n.p2align 0\n.globl high_fn\n.def high_fn; .scl 2; .type 32; .endef\nhigh_fn:\nmovl top_data(%rip),%eax\naddl $8,%eax\nretq\n')
sp.run([a.llvm_mc,'-triple=x86_64-pc-windows-msvc','-filetype=obj',str(src),'-o',str(a.output/'bigobj.obj')],check=True)
