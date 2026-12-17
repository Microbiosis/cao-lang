/* SPDX-License-Identifier: MIT */
#if !defined(__aarch64__)
.option norelax
.option norvc
#endif
.text
.p2align 5
.globl provider
.type provider,%function
provider:
#if defined(__aarch64__)
    add w0,w0,#23
    uxth w0,w0
    ret
#else
    addi a0,a0,23
    slli a0,a0,48
    srli a0,a0,48
    ret
#endif
.size provider,.-provider
