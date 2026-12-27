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
    str x30,[sp,#-16]!
#else
    .option norvc
    .option norelax
    addi sp,sp,-16
    sd ra,8(sp)
#endif
.irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48
.if \n < CAO_WIDE_COUNT
#if defined(__aarch64__)
    bl wide_call_\n
#else
    jal ra,wide_call_\n
#endif
.endif
.endr
#if defined(__aarch64__)
    ldr x30,[sp],#16
    ret
#else
    ld ra,8(sp)
    addi sp,sp,16
    ret
#endif
.size provider,.-provider
