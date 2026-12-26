/* SPDX-License-Identifier: MIT */
#if defined(__riscv)
.option norelax
.option norvc
#endif
#ifdef CAO_OPTIONAL_DATA
.section .data.optional,"aw",@progbits
.p2align 2
.globl optional_data
.type optional_data,%object
optional_data: .word 24
.size optional_data,.-optional_data
#else
.section .text.optional,"ax",@progbits
.p2align 2
.globl optional_func
.type optional_func,%function
optional_func:
#if defined(__aarch64__)
    add w0,w0,#1
#else
    addi a0,a0,1
#endif
    ret
.size optional_func,.-optional_func
#endif
