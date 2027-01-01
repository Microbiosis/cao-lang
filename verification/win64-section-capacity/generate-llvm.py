#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Reproduce independent ordinary AMD64 COFF sections with LLVM MC 19."""
import argparse,subprocess as sp,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('llvm_mc');a=p.parse_args()
out=Path(__file__).parent/'objects'
def source(n):
 # LLVM adds .text/.data/.bss. Reverse input order exercises sorting.
 rows=[]
 for i in range(n-4,0,-1):
  rows.extend([f'.section .text$part{i:05d},"xr"', '.p2align 0', f'.long {i}'])
 rows.extend(['.section .text$tail,"xr"','.p2align 0','.globl a_tail','.def a_tail; .scl 2; .type 32; .endef','a_tail:','movl $42,%eax','retq',
              '.section .data$last,"dw"','.p2align 0','.globl rw_tail','rw_tail:','.long 7'])
 return '\n'.join(rows)+'\n'
with tempfile.TemporaryDirectory() as d:
 for n in (15,16,17,1025,4097,32767):
  # Three defaults + n-5 filler + two live contributions.
  path=Path(d)/'input.s';path.write_text(source(n-1))
  sp.run([a.llvm_mc,'-triple=x86_64-pc-windows-msvc','-filetype=obj',str(path),'-o',str(out/f'sections-{n}.obj')],check=True)
