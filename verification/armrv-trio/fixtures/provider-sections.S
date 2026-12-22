/* SPDX-License-Identifier: MIT */
/* Multiple -fdata-sections style input sections in each permission pool.
   The first read uses a nonzero PREL32 addend into a two-word array. */
.text
.p2align 2
.globl provider
.type provider,%function
provider:
#if defined(__aarch64__)
.macro read_ptr p, mutate=0
    adr x1,\p
    ldrsw x2,[x1]
    add x1,x1,x2
    ldr w2,[x1]
    add w0,w0,w2
.if \mutate
    add w2,w2,#1
    str w2,[x1]
.endif
.endm
    read_ptr .Lptr1
    read_ptr .Lptr2
    read_ptr .Lptr3,1
    read_ptr .Lptr4,1
    read_ptr .Lptr5,1
    read_ptr .Lptr6,1
    uxth w0,w0
    ret
#else
    .option norelax
    .option norvc
.macro read_ptr off, mutate=0
    auipc t0,0
    addi t0,t0,\off
    lw t1,0(t0)
    add t0,t0,t1
    lw t1,0(t0)
    add a0,a0,t1
.if \mutate
    addi t1,t1,1
    sw t1,0(t0)
.endif
.endm
    read_ptr 188
    read_ptr 168
    read_ptr 148,1
    read_ptr 120,1
    read_ptr 92,1
    read_ptr 64,1
    slli a0,a0,48
    srli a0,a0,48
    ret
#endif
.size provider,.-provider
.p2align 2
.macro pointer label, sym
\label:
#if defined(__aarch64__)
.reloc \label,R_AARCH64_PREL32,\sym
#else
.reloc \label,R_RISCV_32_PCREL,\sym
#endif
.word 0
.endm
pointer .Lptr1,ro_a+4
pointer .Lptr2,ro_b
pointer .Lptr3,rw_a
pointer .Lptr4,rw_b
pointer .Lptr5,bss_a
pointer .Lptr6,bss_b
.section .rodata.ro_a,"a",@progbits
.p2align 2
.globl ro_a
.type ro_a,%object
ro_a:
.word 11,7
.size ro_a,.-ro_a
.section .rodata.ro_b,"a",@progbits
.p2align 4
.globl ro_b
.type ro_b,%object
ro_b:
.word 5
.size ro_b,.-ro_b
.section .data.rw_a,"aw",@progbits
.p2align 2
.globl rw_a
.type rw_a,%object
rw_a:
.word 23
.size rw_a,.-rw_a
.section .data.rw_b,"aw",@progbits
.p2align 5
.globl rw_b
.type rw_b,%object
rw_b:
.word 3
.size rw_b,.-rw_b
.section .bss.bss_a,"aw",@nobits
.p2align 3
.globl bss_a
.type bss_a,%object
bss_a:
.zero 4
.size bss_a,.-bss_a
.section .bss.bss_b,"aw",@nobits
.p2align 6
.globl bss_b
.type bss_b,%object
bss_b:
.zero 4
.size bss_b,.-bss_b
