/* SPDX-License-Identifier: MIT */
.option norelax
.option rvc
.section .text.add_impl,"ax",@progbits
.p2align 1
    c.nop
.globl std_helper
.type std_helper,%function
std_helper:
.option norvc
    slli a0,a0,48
    srli a0,a0,48
    slli a1,a1,48
    srli a1,a1,48
    add t0,a0,a1
    srli t1,t0,16
    bnez t1,16
    mv a0,t0
    li a1,0
    ret
1:  li a1,6
    ret
.size std_helper,.-std_helper

.option rvc
.section .text.add_entry,"ax",@progbits
.p2align 1
    c.nop
.globl cao_number_uadd
.type cao_number_uadd,%function
cao_number_uadd:
    .reloc .,R_RISCV_RVC_JUMP,std_helper
    .2byte 0xa001 /* c.j to local halfword-aligned function */
.size cao_number_uadd,.-cao_number_uadd

.section .text.std_extra,"ax",@progbits
.p2align 1
    c.nop
.globl std_extra
.type std_extra,%function
std_extra:
    c.addi a0,5
    c.jr ra
.size std_extra,.-std_extra
