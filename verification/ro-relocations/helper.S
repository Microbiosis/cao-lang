// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.p2align 4
.global cao_test_bias
cao_test_bias:
    lea r11,[rip+.Lbias_ref]
    movsxd r10,dword ptr [r11]
    add r11,r10
    add eax,dword ptr [r11]
    lea r11,[rip+.Ldispatch_ref]
    add r11,qword ptr [r11]
    jmp r11

.section .rodata,"a",@progbits
.p2align 4
.Lbias_ref:
    .long cao_ro_bias - .
    .zero 4
.Ldispatch_ref:
    .quad cao_post_bias - .
