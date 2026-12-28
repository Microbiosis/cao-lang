/* SPDX-License-Identifier: MIT */
.option norelax
.option rvc
.section .text.provider,"ax",@progbits
.p2align 1
    c.nop
.globl provider
.type provider,%function
provider:
#ifdef UPGRADE
    c.addi a0,24
#else
    c.addi a0,23
#endif
    .reloc .,R_RISCV_RVC_JUMP,std_extra
    .2byte 0xa001
.size provider,.-provider

.section .text.provider_extra,"ax",@progbits
.p2align 1
.globl provider_extra
.type provider_extra,%function
provider_extra:
    c.li a2,0
    .reloc .,R_RISCV_RVC_BRANCH,provider_branch_trap
    .2byte 0xe201
    .reloc .,R_RISCV_RVC_BRANCH,std_extra
    .2byte 0xc201
    c.ebreak
.size provider_extra,.-provider_extra

.section .text.provider_branch_trap,"ax",@progbits
.p2align 1
.globl provider_branch_trap
.type provider_branch_trap,%function
provider_branch_trap:
    c.ebreak
.size provider_branch_trap,.-provider_branch_trap
