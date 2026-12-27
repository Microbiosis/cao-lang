/* SPDX-License-Identifier: MIT */
#ifndef CAO_WIDE_COUNT
#define CAO_WIDE_COUNT 48
#endif
.text
.p2align 2
.globl provider
.type provider,%function
provider:
#if defined(__aarch64__)
    adr x9,1f
    ldrsw x10,[x9]
    add x9,x9,x10
    mov w10,#CAO_WIDE_COUNT
2:  ldr x11,[x9],#8
    ldr w11,[x11]
    add w0,w0,w11
    subs w10,w10,#1
    b.ne 2b
    ret
1:  .reloc 1b,R_AARCH64_PREL32,wide_ptrs
#else
    .option norvc
    .option norelax
    auipc t0,0
    addi t0,t0,48
    lw t1,0(t0)
    add t0,t0,t1
    li t1,CAO_WIDE_COUNT
2:  ld t2,0(t0)
    lwu t2,0(t2)
    add a0,a0,t2
    addi t0,t0,8
    addi t1,t1,-1
    bnez t1,-20
    ret
1:  .reloc 1b,R_RISCV_32_PCREL,wide_ptrs
#endif
    .word 0
.size provider,.-provider
.section .rodata,"a",@progbits
.p2align 3
.globl wide_ptrs
.type wide_ptrs,%object
wide_ptrs:
.irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48
.if \n < CAO_WIDE_COUNT
.type wide_data_\n,%object
    .quad wide_data_\n
.endif
.endr
.size wide_ptrs,.-wide_ptrs
