/* SPDX-License-Identifier: MIT */
.text
.globl _start
_start:
    mov w19,#0
next_value:
    mov w20,w19
    mov w21,w19
    mov w22,#0
next_count:
    mov w0,w19
    movk w0,#0xa55a,lsl #16
    mov w1,#0xab00
    movk w1,#0xdead,lsl #16
    orr w1,w1,w22
    bl cao_number_urotl
    cmp w0,w20
    b.ne fail
    cbnz w1,fail
    mov w0,w19
    movk w0,#0xa55a,lsl #16
    mov w1,#0xcd00
    movk w1,#0xbeef,lsl #16
    orr w1,w1,w22
    bl cao_number_urotr
    cmp w0,w21
    b.ne fail
    cbnz w1,fail
    lsr w3,w20,#15
    lsl w20,w20,#1
    uxth w20,w20
    orr w20,w20,w3
    and w3,w21,#1
    lsr w21,w21,#1
    orr w21,w21,w3,lsl #15
    add w22,w22,#1
    cmp w22,#16
    b.lo next_count
    add w19,w19,#1
    cmp w19,#16,lsl #12
    b.lo next_value
    mov x0,#0
    b finish
fail:
    mov x0,#99
finish:
    mov x8,#93
    svc #0
