/* SPDX-License-Identifier: MIT */
.option norelax
.option norvc
.text
.globl _start
_start:
    li s0,0
next_value:
    li s1,0
next_case:
    li s2,0
    beqz s1,selected
    li s2,32767
    li t0,1
    beq s1,t0,selected
    li s2,32768
    li t0,2
    beq s1,t0,selected
    li s2,65535
    li t0,3
    beq s1,t0,selected
    mv s2,s0
    li t0,4
    beq s1,t0,selected
    addi s2,s0,1
    slli s2,s2,48
    srli s2,s2,48
    li t0,5
    beq s1,t0,selected
    addi s2,s0,-1
    slli s2,s2,48
    srli s2,s2,48
    li t0,6
    beq s1,t0,selected
    li t0,65535
    xor s2,s0,t0
selected:
.macro check method,kind,max
    mv s3,s0
    mv t0,s0
    mv t1,s2
.if \kind
    li t2,32768
    xor t0,t0,t2
    xor t1,t1,t2
.endif
.if \max
    bgeu t0,t1,1f
.else
    bleu t0,t1,1f
.endif
    mv s3,s2
1:
    li a0,0xa55a0000
    or a0,a0,s0
    li a1,0xdead0000
    or a1,a1,s2
    call cao_number_\method
    bne a0,s3,fail
    bnez a1,fail
.endm
    check umin,0,0
    check umax,0,1
    check smin,1,0
    check smax,1,1
    addi s1,s1,1
    li t0,8
    bltu s1,t0,next_case
    addi s0,s0,1
    li t0,65536
    bltu s0,t0,next_value
    li a0,0
    j finish
fail:
    li a0,99
finish:
    li a7,93
    ecall
