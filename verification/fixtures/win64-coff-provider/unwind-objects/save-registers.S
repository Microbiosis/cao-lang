// SPDX-License-Identifier: MIT
.text
.globl cao_pfn
.def cao_pfn; .scl 2; .type 32; .endef
.seh_proc cao_pfn
cao_pfn:
    subq $56,%rsp
    .seh_stackalloc 56
    movq %rbx,32(%rsp)
    .seh_savereg %rbx,32
    movaps %xmm6,16(%rsp)
    .seh_savexmm %xmm6,16
    .seh_endprologue
    movl %ecx,%ebx
    leal (%rbx,%rdx),%eax
    movaps 16(%rsp),%xmm6
    movq 32(%rsp),%rbx
    addq $56,%rsp
    retq
.seh_endproc
