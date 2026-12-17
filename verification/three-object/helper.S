// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.global cao_test_bias
.p2align 4
cao_test_bias:
.Lhelper:
    lea r11,[rip+.Lhelper]
    test r11b,15
    jnz bad_alignment
    lea r11,[rip+cao_ro_bias]
    test r11b,15
    jnz bad_alignment
    add eax,dword ptr [rip+cao_ro_bias]
    jmp cao_post_bias
bad_alignment:
    ud2
