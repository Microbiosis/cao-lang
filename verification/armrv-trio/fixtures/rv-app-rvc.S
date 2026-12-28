/* SPDX-License-Identifier: MIT */
.option norelax
.option rvc
.section .text.calc,"ax",@progbits
.p2align 1
.globl app_helper
.type app_helper,%function
app_helper:
    c.li a2,0
    .reloc ., R_RISCV_RVC_BRANCH, app_branch_trap
    .2byte 0xe201 /* c.bnez a2 (not taken) */
    .reloc ., R_RISCV_RVC_BRANCH, cao_number_uadd
    .2byte 0xc201 /* c.beqz a2 (taken) */
    c.ebreak
.size app_helper,.-app_helper

.section .text.entry,"ax",@progbits
.p2align 1
    c.nop
.globl _start
.type _start,%function
_start:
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
.size _start,.-_start

.option rvc
.section .text.app_branch_trap,"ax",@progbits
.p2align 1
.globl app_branch_trap
.type app_branch_trap,%function
app_branch_trap:
    c.ebreak
.size app_branch_trap,.-app_branch_trap
