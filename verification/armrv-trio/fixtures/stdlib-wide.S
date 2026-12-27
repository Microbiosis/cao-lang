/* SPDX-License-Identifier: MIT */
#ifndef CAO_WIDE_COUNT
#define CAO_WIDE_COUNT 48
#endif
#include "../../../stdlib/native/armrv/number-uadd.S"
#ifdef CAO_WIDE_UPGRADE
.equ defined_upgrade,1
#else
.equ defined_upgrade,0
#endif
.text
.p2align 2
.irp n,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48
.if \n < CAO_WIDE_COUNT
.globl wide_call_\n
.type wide_call_\n,%function
wide_call_\n:
#if defined(__aarch64__)
    .if \n == 47 && defined_upgrade
    add w0,w0,#2
    .else
    add w0,w0,#1
    .endif
    ret
#else
    .if \n == 47 && defined_upgrade
    addi a0,a0,2
    .else
    addi a0,a0,1
    .endif
    ret
#endif
.size wide_call_\n,.-wide_call_\n
.endif
.endr
