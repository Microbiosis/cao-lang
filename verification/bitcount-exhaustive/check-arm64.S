/* SPDX-License-Identifier: MIT */
.text
.globl _start
_start:
    mov w19,#0
next_value:
    mov w20,#16
    mov w21,w19
clz_loop:
    cbz w21,clz_done
    lsr w21,w21,#1
    sub w20,w20,#1
    b clz_loop
clz_done:
    mov w0,w19
    movk w0,#0xa55a,lsl #16
    mov w1,#0xbeef
    bl cao_number_uclz
    cmp w0,w20
    b.ne fail
    cbnz w1,fail
    mov w20,#16
    cbz w19,ctz_done
    mov w20,#0
    mov w21,w19
ctz_loop:
    tbnz w21,#0,ctz_done
    lsr w21,w21,#1
    add w20,w20,#1
    b ctz_loop
ctz_done:
    mov w0,w19
    movk w0,#0x5aa5,lsl #16
    mov w1,#0x5678
    bl cao_number_uctz
    cmp w0,w20
    b.ne fail
    cbnz w1,fail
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
