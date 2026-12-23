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
