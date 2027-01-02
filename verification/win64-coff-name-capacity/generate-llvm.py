#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate genuine AMD64 COFF long section/symbol/aux fixtures with LLVM MC."""
import argparse,subprocess as sp,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('llvm_mc');a=p.parse_args()
out=Path(__file__).resolve().parent/'objects';out.mkdir(exist_ok=True)
sym_a='llvm_symbol_'+'x'*4084+'A';sym_b='llvm_symbol_'+'x'*4084+'B'
sec_a='.text$'+'z'*4090+'A';sec_b='.text$'+'z'*4090+'B'
assert len(sym_a)==len(sym_b)==len(sec_a)==len(sec_b)==4097
sources={
'app':f'''.text
.p2align 0
.globl cao_pfn
.def cao_pfn; .scl 2; .type 32; .endef
cao_pfn:
subq $56,%rsp
callq {sym_a}
movl %eax,32(%rsp)
callq {sym_b}
addl 32(%rsp),%eax
addq $56,%rsp
retq
.def {sym_a}; .scl 2; .type 32; .endef
.def {sym_b}; .scl 2; .type 32; .endef
''',
'provider':f'''.section {sec_b},"xr"
.p2align 0
.globl {sym_b}
.def {sym_b}; .scl 2; .type 32; .endef
{sym_b}:
movl $23,%eax
retq
.section {sec_a},"xr"
.p2align 0
.globl {sym_a}
.def {sym_a}; .scl 2; .type 32; .endef
{sym_a}:
movl $19,%eax
retq
'''
}
with tempfile.TemporaryDirectory() as td:
 for name,src in sources.items():
  path=Path(td)/(name+'.s');path.write_text(src)
  sp.run([a.llvm_mc,'-triple=x86_64-pc-windows-msvc','-filetype=obj',str(path),'-o',str(out/(name+'.obj'))],check=True)
