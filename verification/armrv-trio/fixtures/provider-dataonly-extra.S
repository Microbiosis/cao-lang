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

.type app_const,%object
.type provider_zero,%object
.type provider_ptr,%object
.section .text.provider_extra,"ax",@progbits
.p2align 4
.globl provider_extra
.type provider_extra,%function

provider_extra:
#if defined(__aarch64__)
    add w0,w0,#7
#else
    addi a0,a0,7
#endif
    add_data provider_zero
    add_data app_const
#if defined(__aarch64__)
    adr x9,1f
    ldrsw x10,[x9]
    add x9,x9,x10
    ldrsw x10,[x9]
    ldr w9,[x9,x10]
    add w0,w0,w9
    b 2f
1:  .reloc 1b,R_AARCH64_PREL32,provider_ptr
#else
    auipc t0,0
    addi t0,t0,40
    lw t1,0(t0)
    add t0,t0,t1
    lw t1,0(t0)
    add t0,t0,t1
    lwu t1,0(t0)
    add a0,a0,t1
    jal zero,12
    nop
1:  .reloc 1b,R_RISCV_32_PCREL,provider_ptr
#endif
    .word 0
2:
#if defined(__aarch64__)
    uxth w0,w0
#else
    slli a0,a0,48
    srli a0,a0,48
#endif
    ret
.size provider_extra,.-provider_extra
