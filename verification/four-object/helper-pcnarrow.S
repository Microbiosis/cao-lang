// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.global cao_test_bias
.p2align 4
cao_test_bias:
    lea r11,[rip+.Lro]
    movsx r10,word ptr [r11]
    add r11,r10
    dec r11
    test r11b,15
    jnz .Lbad
    add eax,dword ptr [r11]
    lea r11,[rip+.Lback]
    movsx r10,byte ptr [r11]
    add r11,r10
    inc r11
    lea rsi,[rip+cao_bias_core]
    cmp r11,rsi
    jne .Lbad
    jmp cao_post_bias
.Lbad:
    ud2
.Lro:
    .word cao_ro_bias - . + 1
.Lback:
    .byte cao_bias_core - . - 1
