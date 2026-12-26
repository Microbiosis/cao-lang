/* SPDX-License-Identifier: MIT */
#if defined(__riscv)
.option norelax
.option norvc
#endif
.section .text.helper,"ax",@progbits
.p2align 5
.globl provider_helper
.type provider_helper,%function
provider_helper:
#if defined(__aarch64__)
    stp x19,x30,[sp,#-16]!
    adr x1,2f
    ldrsw x2,[x1]
    ldr w19,[x1,x2]
    mov w1,w19
    bl cao_number_uadd
    cbz w1,1f
    add w0,w0,w19
    uxth w0,w0
1:
    ldp x19,x30,[sp],#16
    ret
#else
    .option norvc
    .option norelax
    addi sp,sp,-16
    sd ra,8(sp)
    auipc t0,0
#ifdef CAO_LONG_CALL
    addi t0,t0,64
#else
    addi t0,t0,60
#endif
    lw t1,0(t0)
    add t0,t0,t1
    lwu a1,0(t0)
    sw a1,0(sp)
#ifdef CAO_LONG_CALL
    call cao_number_uadd
#else
    jal ra,cao_number_uadd
#endif
    beqz a1,20
    lwu t0,0(sp)
    add a0,a0,t0
    slli a0,a0,48
    srli a0,a0,48
    ld ra,8(sp)
    addi sp,sp,16
    ret
#endif
.size provider_helper,.-provider_helper
.p2align 2
2:
#if defined(__aarch64__)
.reloc 2b,R_AARCH64_PREL32,cao_provider_bias
#else
.reloc 2b,R_RISCV_32_PCREL,cao_provider_bias
#endif
.word 0
.section .rodata,"a",@progbits
.p2align 2
.globl cao_provider_bias
.type cao_provider_bias,%object
cao_provider_bias:
.word 23
.size cao_provider_bias,.-cao_provider_bias

.section .text.provider,"ax",@progbits
.p2align 4
.globl provider
.type provider,%function
provider:
#if defined(__aarch64__)
    stp x19,x30,[sp,#-16]!
    bl provider_helper
    bl std_extra
    uxth w0,w0
    ldp x19,x30,[sp],#16
    ret
#else
    addi sp,sp,-16
    sd ra,8(sp)
    jal ra,provider_helper
    jal ra,std_extra
    slli a0,a0,48
    srli a0,a0,48
    ld ra,8(sp)
    addi sp,sp,16
    ret
#endif
.size provider,.-provider

.section .text.provider_extra,"ax",@progbits
.p2align 4
.globl provider_extra
.type provider_extra,%function
provider_extra:
#if defined(CAO_CONDITIONAL_BRANCH)
#if defined(__aarch64__)
    tbnz wzr,#0,provider_branch_trap
    tbz wzr,#0,std_extra
    brk #0
#else
    .reloc ., R_RISCV_BRANCH, provider_branch_trap
    .word 0x00001063
    .reloc ., R_RISCV_BRANCH, std_extra
    .word 0x00000063
    .word 0
#endif
#elif defined(CAO_TAIL_BRANCH)
#if defined(__aarch64__)
    b std_extra
#else
    tail std_extra
#endif
#elif defined(__aarch64__)
    add w0,w0,#7
    uxth w0,w0
    ret
#else
    addi a0,a0,7
    slli a0,a0,48
    srli a0,a0,48
    ret
#endif
.size provider_extra,.-provider_extra

#ifdef CAO_CONDITIONAL_BRANCH
.section .text.provider_branch_trap,"ax",@progbits
.p2align 2
.globl provider_branch_trap
.type provider_branch_trap,%function
provider_branch_trap:
#if defined(__aarch64__)
    brk #0
#else
    .word 0
#endif
.size provider_branch_trap,.-provider_branch_trap
#endif
