/* SPDX-License-Identifier: MIT */
.text
.p2align 2
.globl _start
.type _start,%function
_start:
#if defined(__aarch64__)
    sub sp,sp,#320
    mov x0,#0
    mov x1,sp
    mov x2,#137
    mov x8,#63
    svc #0
    cmp x0,#2
    b.ge 1f
    mov x0,#1
    mov x8,#93
    svc #0
1:  sub w2,w0,#2
    mov w5,#131
    add x3,sp,#176
    mov w6,#165
2:  subs w5,w5,#1
    strb w6,[x3,w5,uxtw]
    b.ne 2b
    ldrb w0,[sp]
    ldrb w4,[sp,#1]
    add x1,sp,#2
    bl cao_number_linalg
    str x0,[sp,#160]
    mov w0,#2
    mov w1,#3
    bl cao_number_uadd
    strh w0,[sp,#168]
    strh w1,[sp,#170]
    mov w0,#5
    bl provider
    strh w0,[sp,#172]
    strh wzr,[sp,#174]
    mov x0,#1
    add x1,sp,#160
    mov x2,#147
    mov x8,#64
    svc #0
    cmp x0,#147
    cset w0,ne
    mov x8,#93
    svc #0
#else
    .option norelax
    .option norvc
    addi sp,sp,-320
    li a0,0
    mv a1,sp
    li a2,137
    li a7,63
    ecall
    li t0,2
    bge a0,t0,16
    li a0,1
    li a7,93
    ecall
    addi a2,a0,-2
    li t0,131
    addi a3,sp,176
    li t1,165
    add t2,a3,t0
    addi t2,t2,-1
    sb t1,0(t2)
    addi t0,t0,-1
    bnez t0,-12
    lbu a0,0(sp)
    lbu a4,1(sp)
    addi a1,sp,2
    jal ra,cao_number_linalg
    sd a0,160(sp)
    li a0,2
    li a1,3
    jal ra,cao_number_uadd
    sh a0,168(sp)
    sh a1,170(sp)
    li a0,5
    jal ra,provider
    sh a0,172(sp)
    sh zero,174(sp)
    li a0,1
    addi a1,sp,160
    li a2,147
    li a7,64
    ecall
    li t0,147
    xor a0,a0,t0
    snez a0,a0
    li a7,93
    ecall
#endif
.size _start,.-_start
