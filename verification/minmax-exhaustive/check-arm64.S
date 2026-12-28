/* SPDX-License-Identifier: MIT */
.text
.globl _start
_start:
    mov w19,#0
next_value:
    mov w20,#0
next_case:
    mov w21,#0
    cmp w20,#0
    b.eq selected
    mov w21,#32767
    cmp w20,#1
    b.eq selected
    mov w21,#32768
    cmp w20,#2
    b.eq selected
    mov w21,#65535
    cmp w20,#3
    b.eq selected
    mov w21,w19
    cmp w20,#4
    b.eq selected
    add w21,w19,#1
    uxth w21,w21
    cmp w20,#5
    b.eq selected
    sub w21,w19,#1
    uxth w21,w21
    cmp w20,#6
    b.eq selected
    eor w21,w19,#65535
selected:
.macro check method,kind,max
    mov w22,w19
    mov w3,w19
    mov w4,w21
.if \kind
    eor w3,w3,#32768
    eor w4,w4,#32768
.endif
    cmp w3,w4
.if \max
    b.hs 1f
.else
    b.ls 1f
.endif
    mov w22,w21
1:
    mov w0,w19
    movk w0,#0xa55a,lsl #16
    mov w1,w21
    movk w1,#0xdead,lsl #16
    bl cao_number_\method
    cmp w0,w22
    b.ne fail
    cbnz w1,fail
.endm
    check umin,0,0
    check umax,0,1
    check smin,1,0
    check smax,1,1
    add w20,w20,#1
    cmp w20,#8
    b.lo next_case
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
