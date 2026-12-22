/* SPDX-License-Identifier: MIT */
.text
.p2align 2
.globl provider
.type provider,%function
provider:
#if defined(__aarch64__)
    adr x1,1f
    ldrsw x2,[x1]
    ldr w2,[x1,x2]
    add w0,w0,w2
    adr x1,2f
    ldrsw x2,[x1]
    add x1,x1,x2
    ldr w2,[x1]
    add w0,w0,w2
    add w2,w2,#1
    str w2,[x1]
    adr x1,3f
    ldrsw x2,[x1]
    add x1,x1,x2
    ldr w2,[x1]
    add w0,w0,w2
    add w2,w2,#1
    str w2,[x1]
    uxth w0,w0
    ret
#else
    .option norelax
    .option norvc
    auipc t0,0
    addi t0,t0,100
    lw t1,0(t0)
    add t0,t0,t1
    lw t1,0(t0)
    add a0,a0,t1
    auipc t0,0
    addi t0,t0,80
    lw t1,0(t0)
    add t0,t0,t1
    lw t1,0(t0)
    add a0,a0,t1
    addi t1,t1,1
    sw t1,0(t0)
    auipc t0,0
    addi t0,t0,52
    lw t1,0(t0)
    add t0,t0,t1
    lw t1,0(t0)
    add a0,a0,t1
    addi t1,t1,1
    sw t1,0(t0)
    slli a0,a0,48
    srli a0,a0,48
    ret
#endif
.size provider,.-provider
.p2align 2
1:
#if defined(__aarch64__)
.reloc 1b,R_AARCH64_PREL32,cao_provider_fixed
#else
.reloc 1b,R_RISCV_32_PCREL,cao_provider_fixed
#endif
.word 0
2:
#if defined(__aarch64__)
.reloc 2b,R_AARCH64_PREL32,cao_provider_counter
#else
.reloc 2b,R_RISCV_32_PCREL,cao_provider_counter
#endif
.word 0
3:
#if defined(__aarch64__)
.reloc 3b,R_AARCH64_PREL32,cao_provider_zero
#else
.reloc 3b,R_RISCV_32_PCREL,cao_provider_zero
#endif
.word 0
.section .rodata,"a",@progbits
.p2align 2
.globl cao_provider_fixed
.type cao_provider_fixed,%object
cao_provider_fixed:
.word 7
.size cao_provider_fixed,.-cao_provider_fixed
.data
.p2align 2
.globl cao_provider_counter
.type cao_provider_counter,%object
cao_provider_counter:
.word 23
.size cao_provider_counter,.-cao_provider_counter
.bss
.p2align 5
.space 4092
.globl cao_provider_zero
.type cao_provider_zero,%object
cao_provider_zero:
.zero 4
.size cao_provider_zero,.-cao_provider_zero
