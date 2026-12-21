/* SPDX-License-Identifier: MIT */
.text
.p2align 2
.globl _start
.type _start,%function
_start:
#if defined(__aarch64__)
    sub sp,sp,#16
    mov x0,#0
    mov x1,sp
    mov x2,#4
    mov x8,#63
    svc #0
    cmp x0,#4
    b.ne 1f
    ldrh w0,[sp]
    ldrh w1,[sp,#2]
    bl cao_number_uadd
    cbnz w1,2f
    bl provider
    bl provider
    strh w0,[sp]
    mov x0,#1
    mov x1,sp
    mov x2,#2
    mov x8,#64
    svc #0
    cmp x0,#2
    b.ne 1f
    mov x0,#0
    b 3f
1:  mov x0,#1
    b 3f
2:  mov x0,x1
3:  mov x8,#93
    svc #0
#else
    .option norelax
    .option norvc
    addi sp,sp,-16
    li a0,0
    mv a1,sp
    li a2,4
    li a7,63
    ecall
    li t0,4
    bne a0,t0,80
    lhu a0,0(sp)
    lhu a1,2(sp)
    call cao_number_uadd
    bnez a1,68
    call provider
    call provider
    sh a0,0(sp)
    li a0,1
    mv a1,sp
    li a2,2
    li a7,64
    ecall
    li t0,2
    bne a0,t0,12
    li a0,0
    jal zero,16
1:  li a0,1
    jal zero,8
2:  mv a0,a1
3:  li a7,93
    ecall
#endif
.size _start,.-_start
