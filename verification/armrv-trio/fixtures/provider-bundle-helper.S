/* SPDX-License-Identifier: MIT */
#if defined(__riscv)
.option norelax
.option norvc
#endif

.macro add_data sym, offset=0
#if defined(__aarch64__)
    adr x9,1f
    ldrsw x10,[x9]
    ldr w9,[x9,x10]
    add w0,w0,w9
    b 2f
1:  .reloc 1b,R_AARCH64_PREL32,\sym+\offset
#else
    auipc t0,0
    addi t0,t0,28
    lw t1,0(t0)
    add t0,t0,t1
    lwu t1,0(t0)
    add a0,a0,t1
    jal zero,8
1:  .reloc 1b,R_RISCV_32_PCREL,\sym+\offset
#endif
    .word 0
2:
.endm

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
.word 23,3
.size cao_provider_bias,.-cao_provider_bias
