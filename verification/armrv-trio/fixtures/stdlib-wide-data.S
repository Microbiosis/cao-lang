/* SPDX-License-Identifier: MIT */
#ifndef CAO_WIDE_COUNT
#define CAO_WIDE_COUNT 48
#endif
#include "../../../stdlib/native/armrv/number-uadd.S"
.text
.p2align 2
.globl wide_local
.type wide_local,%function
wide_local:
#if defined(__aarch64__)
    adr x9,1f
    ldrsw x10,[x9]
    ldr w0,[x9,x10]
    ret
1:  .reloc 1b,R_AARCH64_PREL32,wide_data_0
#else
    auipc t0,0
    addi t0,t0,24
    lw t1,0(t0)
    add t0,t0,t1
    lwu a0,0(t0)
    ret
1:  .reloc 1b,R_RISCV_32_PCREL,wide_data_0
#endif
    .word 0
.size wide_local,.-wide_local

.section .rodata,"a",@progbits
.p2align 2
.irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48
.if \n < CAO_WIDE_COUNT
.globl wide_data_\n
.type wide_data_\n,%object
wide_data_\n:
#ifdef CAO_WIDE_UPGRADE
    .if \n == 47
    .word 2
    .else
    .word 1
    .endif
#else
    .word 1
#endif
.size wide_data_\n,.-wide_data_\n
.endif
.endr
