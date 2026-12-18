// SPDX-License-Identifier: MIT
    mov r11d,dword ptr [rip+mutable_zero]
    lea r10d,[r11+7]
    cmp dword ptr [rip+mutable_initial],r10d
    jne bad_alignment
    inc dword ptr [rip+mutable_initial]
    inc dword ptr [rip+mutable_zero]
    inc r10d
    inc r11d
    cmp dword ptr [rip+mutable_initial],r10d
    jne bad_alignment
    cmp dword ptr [rip+mutable_zero],r11d
    jne bad_alignment
