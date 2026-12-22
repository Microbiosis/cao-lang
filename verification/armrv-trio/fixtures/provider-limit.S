/* SPDX-License-Identifier: MIT */
#ifndef CAO_CALL_COUNT
#define CAO_CALL_COUNT 16
#endif
.text
.p2align 2
.globl provider
.type provider,%function
provider:
#if defined(__aarch64__)
    str x30,[sp,#-16]!
    .rept CAO_CALL_COUNT
    mov w1,#1
    bl cao_number_uadd
    .endr
    ldr x30,[sp],#16
    ret
#else
    .option norvc
    .option norelax
    addi sp,sp,-16
    sd ra,8(sp)
    .rept CAO_CALL_COUNT
    li a1,1
    jal ra,cao_number_uadd
    .endr
    ld ra,8(sp)
    addi sp,sp,16
    ret
#endif
.size provider,.-provider
