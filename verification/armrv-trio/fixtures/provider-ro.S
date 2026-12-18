/* SPDX-License-Identifier: MIT */
.text
.p2align 2
.globl provider
.type provider,%function
provider:
#if defined(__aarch64__)
    adr x1,1f
    ldrsw x2,[x1]
    ldr w1,[x1,x2]
    add w0,w0,w1
    uxth w0,w0
    ret
#else
    .option norelax
    .option norvc
    auipc t0,0
    addi t0,t0,36
    lw t1,0(t0)
    add t0,t0,t1
    lw t1,0(t0)
    add a0,a0,t1
    slli a0,a0,48
    srli a0,a0,48
    ret
#endif
.size provider,.-provider
.p2align 2
1:
#if defined(__aarch64__)
.reloc 1b,R_AARCH64_PREL32,cao_provider_bias
#else
.reloc 1b,R_RISCV_32_PCREL,cao_provider_bias
#endif
.word 0
.section .rodata,"a",@progbits
.p2align 2
.globl cao_provider_bias
.type cao_provider_bias,%object
cao_provider_bias:
.word 23
.size cao_provider_bias,.-cao_provider_bias
