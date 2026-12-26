/* SPDX-License-Identifier: MIT */
#if defined(__riscv)
.option norelax
.option norvc
#endif
.section .text.calc,"ax",@progbits
.p2align 5
.globl app_helper
.type app_helper,%function
app_helper:
#if defined(CAO_CONDITIONAL_BRANCH)
#if defined(__aarch64__)
    cbnz wzr,app_branch_trap
    cbz wzr,cao_number_uadd
    brk #0
#else
    .reloc ., R_RISCV_BRANCH, app_branch_trap
    .word 0x00001063
    .reloc ., R_RISCV_BRANCH, cao_number_uadd
    .word 0x00000063
    .word 0
#endif
#elif defined(CAO_TAIL_BRANCH)
#if defined(__aarch64__)
    b cao_number_uadd
#else
    jal zero,cao_number_uadd
#endif
#elif defined(__aarch64__)
    stp x19,x30,[sp,#-16]!
    bl cao_number_uadd
    ldp x19,x30,[sp],#16
    ret
#else
    addi sp,sp,-16
    sd ra,8(sp)
    jal ra,cao_number_uadd
    ld ra,8(sp)
    addi sp,sp,16
    ret
#endif
.size app_helper,.-app_helper
.section .text.entry,"ax",@progbits
.p2align 4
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
    bl app_helper
    cbnz w1,2f
    bl provider
    bl provider_extra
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
    bne a0,t0,68
    lhu a0,0(sp)
    lhu a1,2(sp)
    jal ra,app_helper
    bnez a1,60
    jal ra,provider
    jal ra,provider_extra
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

#ifdef CAO_CONDITIONAL_BRANCH
.section .text.app_branch_trap,"ax",@progbits
.p2align 2
.globl app_branch_trap
.type app_branch_trap,%function
app_branch_trap:
#if defined(__aarch64__)
    brk #0
#else
    .word 0
#endif
.size app_branch_trap,.-app_branch_trap
#endif
