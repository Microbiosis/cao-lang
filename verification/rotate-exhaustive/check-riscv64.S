/* SPDX-License-Identifier: MIT */
.option norelax
.option norvc
.text
.globl _start
_start:
    li s0,0
next_value:
    mv s1,s0
    mv s2,s0
    li s3,0
next_count:
    li a0,0xa55a0000
    or a0,a0,s0
    li a1,0xdeadab00
    or a1,a1,s3
    call cao_number_urotl
    bne a0,s1,fail
    bnez a1,fail
    li a0,0xa55a0000
    or a0,a0,s0
    li a1,0xbeefcd00
    or a1,a1,s3
    call cao_number_urotr
    bne a0,s2,fail
    bnez a1,fail
    srli t1,s1,15
    slli s1,s1,1
    slli s1,s1,48
    srli s1,s1,48
    or s1,s1,t1
    andi t1,s2,1
    slli t1,t1,15
    srli s2,s2,1
    or s2,s2,t1
    addi s3,s3,1
    li t0,16
    bltu s3,t0,next_count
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
