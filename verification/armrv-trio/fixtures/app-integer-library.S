/* SPDX-License-Identifier: MIT */
.text
.p2align 2
.globl _start
.type _start,%function
_start:
#if defined(__aarch64__)
    sub sp,sp,#144
    mov x0,#0
    mov x1,sp
    mov x2,#4
    mov x8,#63
    svc #0
    cmp x0,#4
    b.eq 1f
    mov x0,#1
    mov x8,#93
    svc #0
1:
.macro check name,off
    ldrh w0,[sp]
    ldrh w1,[sp,#2]
    bl cao_number_\name
    strh w0,[sp,#\off]
    strh w1,[sp,#(\off+2)]
.endm
#else
    .option norelax
    .option norvc
    addi sp,sp,-144
    li a0,0
    mv a1,sp
    li a2,4
    li a7,63
    ecall
    li t0,4
    beq a0,t0,16
    li a0,1
    li a7,93
    ecall
.macro check name,off
    lhu a0,0(sp)
    lhu a1,2(sp)
    jal ra,cao_number_\name
    sh a0,\off(sp)
    sh a1,(\off+2)(sp)
.endm
#endif
    check uadd,4
    check usub,8
    check umul,12
    check sadd,16
    check ssub,20
    check smul,24
    check sneg,28
    check sabs,32
    check ucmp,36
    check scmp,40
    check udivmod,44
#if defined(__aarch64__)
    strh w2,[sp,#48]
#else
    sh a2,48(sp)
#endif
    check sdivmod,50
#if defined(__aarch64__)
    strh w2,[sp,#54]
#else
    sh a2,54(sp)
#endif
    check ugcd,56
    check uisqrt,60
    check uand,64
    check uor,68
    check uxor,72
    check unot,76
    check ushiftl,80
    check ushiftr,84
    check sshiftr,88
    check upopcount,92
    check uclz,96
    check uctz,100
    check urotl,104
    check urotr,108
    check umin,112
    check umax,116
    check smin,120
    check smax,124
#if defined(__aarch64__)
    ldrh w0,[sp]
    bl provider
    strh w0,[sp,#128]
    mov x0,#1
    add x1,sp,#4
    mov x2,#126
    mov x8,#64
    svc #0
    cmp x0,#126
    cset w0,ne
    mov x8,#93
    svc #0
#else
    lhu a0,0(sp)
    jal ra,provider
    sh a0,128(sp)
    li a0,1
    addi a1,sp,4
    li a2,126
    li a7,64
    ecall
    li t0,126
    xor a0,a0,t0
    snez a0,a0
    li a7,93
    ecall
#endif
.size _start,.-_start
