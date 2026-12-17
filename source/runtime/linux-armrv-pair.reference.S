/* SPDX-License-Identifier: MIT */
.section .text.entry,"ax"
.globl _start
_start:
#if defined(__aarch64__)
    mov x0,sp
    bl pair_main
    mov x8,#93
    svc #0
#else
    mv a0,sp
    call pair_main
    li a7,93
    ecall
#endif
.section .note.GNU-stack,"",@progbits
