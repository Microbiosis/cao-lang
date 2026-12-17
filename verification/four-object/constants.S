// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.p2align 4
.global cao_post_bias
cao_post_bias:
    jmp cao_return_core
.section .rodata,"a",@progbits
.p2align 4
.global cao_ro_bias
cao_ro_bias:
    .long 3
