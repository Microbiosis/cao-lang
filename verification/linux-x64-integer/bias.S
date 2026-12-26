// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.p2align 4
.globl third_party_bias
third_party_bias:
    mov eax,42
    ret
.section .note.GNU-stack,"",@progbits
