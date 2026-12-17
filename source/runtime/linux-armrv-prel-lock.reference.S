/* SPDX-License-Identifier: MIT
 * Optional reference ingress appended to the original native composer.
 */
.section .text.entry,"ax"
.globl _start
_start:
#if defined(__aarch64__)
    mov x0,sp
    bl locked_ingress
    cbnz x0,1f
    movz x16,#0xb0
    movk x16,#0x40,lsl #16
    br x16
1:  and x0,x0,#1
    mov x8,#93
    svc #0
#else
    mv a0,sp
    call locked_ingress
    bnez a0,1f
    li t0,0x4000b0
    jr t0
1:  andi a0,a0,1
    li a7,93
    ecall
#endif
