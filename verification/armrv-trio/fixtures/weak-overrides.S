/* SPDX-License-Identifier: MIT */
#if defined(__riscv)
.option norvc
.option norelax
#endif
#ifdef CAO_WEAK_DATA
.section .rodata.weak_override,"a",@progbits
.p2align 2
.globl cao_provider_bias
.type cao_provider_bias,%object
cao_provider_bias: .word 24,3
.size cao_provider_bias,.-cao_provider_bias
#else
.section .text.weak_override,"ax",@progbits
.p2align 2
.globl provider_helper
.type provider_helper,%function
provider_helper:
#if defined(__aarch64__)
    add w0,w0,#1
#else
    addi a0,a0,1
#endif
    ret
.size provider_helper,.-provider_helper
#endif
