/* SPDX-License-Identifier: MIT */
.option norelax
.option norvc
.text
.globl _start
_start:
    li s0,0
next_value:
    li s1,16
    mv s2,s0
clz_loop:
    beqz s2,clz_done
    srli s2,s2,1
    addi s1,s1,-1
    j clz_loop
clz_done:
    li a0,0xa55a0000
    or a0,a0,s0
    li a1,0xbeef
    call cao_number_uclz
    bne a0,s1,fail
    bnez a1,fail
    li s1,16
    beqz s0,ctz_done
    li s1,0
    mv s2,s0
ctz_loop:
    andi t0,s2,1
    bnez t0,ctz_done
    srli s2,s2,1
    addi s1,s1,1
    j ctz_loop
ctz_done:
    li a0,0x5aa50000
    or a0,a0,s0
    li a1,0x5678
    call cao_number_uctz
    bne a0,s1,fail
    bnez a1,fail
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
