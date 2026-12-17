// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.global cao_test_bias
.p2align 4
cao_test_bias:
    lea r11,[rip+.Lro]
    add r11,qword ptr [r11]
    dec r11
    test r11b,15
    jnz .Lbad
    add eax,dword ptr [r11]
    lea r11,[rip+.Lback]
    add r11,qword ptr [r11]
    inc r11
    lea rsi,[rip+cao_bias_core]
    cmp r11,rsi
    jne .Lbad
    jmp cao_post_bias
.Lbad:
    ud2
.Lro:
    .quad cao_ro_bias - . + 1
.Lback:
    .quad cao_bias_core - . - 1
