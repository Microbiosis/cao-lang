// SPDX-License-Identifier: MIT
    lea r10,[rip+dispatch_pc64]
    add r10,qword ptr [r10]
    lea r11,[rip+cao_test_bias]
    cmp r10,r11
    jne bad_alignment
    lea r10,[rip+dispatch_pc32]
    movsxd r11,dword ptr [r10]
    add r10,r11
    cmp dword ptr [r10],3
    jne bad_alignment
