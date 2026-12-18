// SPDX-License-Identifier: MIT
.text
.p2align 4
.global cao_test_bias
.type cao_test_bias,@function
cao_test_bias:
    mov mutable_initial(%rip),%r11d
    sub mutable_zero(%rip),%r11d
    cmp $7,%r11d
    jne .bad
    incl mutable_initial(%rip)
    incl mutable_zero(%rip)
    sub $8,%rsp
    call .thunk1
    add $8,%rsp
    jmp .thunk2
.bad:
    ud2
.thunk1:
    .byte 15,11
    .ascii "CAO-DYN-IMPORT-1"
.thunk2:
    .byte 15,11
    .ascii "CAO-DYN-IMPORT-2"
