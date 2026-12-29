/* SPDX-License-Identifier: MIT */
#if defined(__riscv)
.option norelax
.option norvc
#endif

.macro add_data sym, offset=0
#if defined(CAO_RELAX_HINTS) && defined(__riscv)
    .option push
    .option relax
#endif
#if defined(__aarch64__) && defined(CAO_GOT_ADDRESS)
    adrp x9,:got:\sym
    ldr x9,[x9,:got_lo12:\sym]
    ldr w9,[x9,#\offset]
    add w0,w0,w9
#elif defined(__aarch64__) && defined(CAO_ADR_ADDRESS)
    adr x9,\sym+\offset
    ldr w9,[x9]
    add w0,w0,w9
#elif defined(__riscv) && defined(CAO_GOT_ADDRESS)
1:  auipc t0,%got_pcrel_hi(\sym)
    ld t0,%pcrel_lo(1b)(t0)
    lwu t1,\offset(t0)
    add a0,a0,t1
#elif defined(__aarch64__) && defined(CAO_LITERAL_ADDRESS)
    ldr w9,\sym+\offset
    add w0,w0,w9
#elif defined(__aarch64__) && defined(CAO_SIMD_ADDRESS)
    adrp x9,\sym+\offset
    ldr s9,[x9,:lo12:\sym+\offset]
    fmov w9,s9
    add w0,w0,w9
#elif defined(__aarch64__) && defined(CAO_MEMORY_ADDRESS)
    adrp x9,\sym+\offset
#ifdef CAO_INTERLEAVED_ADDRESS
    nop
#endif
    ldr w9,[x9,:lo12:\sym+\offset]
    add w0,w0,w9
#elif defined(__aarch64__) && defined(CAO_PAGE_ADDRESS)
    adrp x9,\sym+\offset
    add x9,x9,:lo12:\sym+\offset
    ldr w9,[x9]
    add w0,w0,w9
#elif defined(__aarch64__)
    adr x9,1f
    ldrsw x10,[x9]
    ldr w9,[x9,x10]
    add w0,w0,w9
    b 2f
1:  .reloc 1b,R_AARCH64_PREL32,\sym+\offset
#elif defined(CAO_RV_FP_ADDRESS)
1:  auipc t0,%pcrel_hi(\sym+\offset)
    flw f5,%pcrel_lo(1b)(t0)
    fmv.x.w t1,f5
    add a0,a0,t1
#elif defined(CAO_MEMORY_ADDRESS)
1:  auipc t0,%pcrel_hi(\sym+\offset)
#ifdef CAO_INTERLEAVED_ADDRESS
    nop
#endif
    lw t1,%pcrel_lo(1b)(t0)
    add a0,a0,t1
#elif defined(CAO_PAGE_ADDRESS)
1:  auipc t0,%pcrel_hi(\sym+\offset)
    addi t0,t0,%pcrel_lo(1b)
    lwu t1,0(t0)
    add a0,a0,t1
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
#if !defined(CAO_PAGE_ADDRESS) && !defined(CAO_MEMORY_ADDRESS) && !defined(CAO_ADR_ADDRESS) && !defined(CAO_SIMD_ADDRESS) && !defined(CAO_LITERAL_ADDRESS)
    .word 0
2:
#endif
#if defined(CAO_RELAX_HINTS) && defined(__riscv)
    .option pop
#endif
.endm

.type app_const,%object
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
#ifdef CAO_RELAX_HINTS
    .option push
    .option relax
#endif
    call cao_number_uadd
#ifdef CAO_RELAX_HINTS
    .option pop
#endif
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
#ifdef CAO_NARROW_ADDRESS
.byte 0,3,0,0
#else
.word 3
#endif
.size cao_provider_bias,.-cao_provider_bias

.section .text.provider,"ax",@progbits
.p2align 4
.globl provider
.type provider,%function
provider:
#if defined(__aarch64__)
    stp x19,x30,[sp,#-16]!
#ifdef CAO_GOT_ADDRESS
    adrp x9,:got:provider_helper
    ldr x9,[x9,:got_lo12:provider_helper]
    blr x9
    adrp x9,:got:std_extra
    ldr x9,[x9,:got_lo12:std_extra]
    blr x9
#elif defined(CAO_ADR_ADDRESS)
    adr x9,provider_helper
    blr x9
    adr x9,std_extra
    blr x9
#else
    bl provider_helper
    bl std_extra
#endif
    uxth w0,w0
    ldp x19,x30,[sp],#16
    ret
#else
    addi sp,sp,-16
    sd ra,8(sp)
#ifdef CAO_GOT_ADDRESS
1:  auipc t0,%got_pcrel_hi(provider_helper)
    ld t0,%pcrel_lo(1b)(t0)
    jalr ra,t0,0
1:  auipc t0,%got_pcrel_hi(std_extra)
    ld t0,%pcrel_lo(1b)(t0)
    jalr ra,t0,0
#else
    jal ra,provider_helper
    jal ra,std_extra
#endif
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
#if defined(__aarch64__)
    add w0,w0,#7
#else
    addi a0,a0,7
#endif
#if defined(CAO_NARROW_ADDRESS) && defined(__aarch64__)
    adrp x9,provider_zero
    ldrb w10,[x9,:lo12:provider_zero]
    add w0,w0,w10
    adrp x9,app_const
    ldrsb x10,[x9,:lo12:app_const]
    add w0,w0,w10
    add w0,w0,#4
#elif defined(CAO_NARROW_ADDRESS)
1:  auipc t0,%pcrel_hi(provider_zero)
    lbu t1,%pcrel_lo(1b)(t0)
    add a0,a0,t1
2:  auipc t0,%pcrel_hi(app_const)
    lb t1,%pcrel_lo(2b)(t0)
    add a0,a0,t1
    addi a0,a0,4
#else
    add_data provider_zero
#if defined(__aarch64__) && defined(CAO_MEMORY_ADDRESS)
    adrp x9,app_const
#ifdef CAO_INTERLEAVED_ADDRESS
    nop
#endif
    ldr x9,[x9,:lo12:app_const]
    lsr x10,x9,#32
    sub w9,w9,w10
    add w0,w0,w9
#elif defined(CAO_MEMORY_ADDRESS)
1:  auipc t0,%pcrel_hi(app_const)
#ifdef CAO_INTERLEAVED_ADDRESS
    nop
#endif
#ifdef CAO_RV_FP_ADDRESS
    fld f5,%pcrel_lo(1b)(t0)
    flw f6,%pcrel_lo(1b)(t0)
    fmv.x.d t1,f5
    fmv.x.w t2,f6
    slli t1,t1,32
    srli t1,t1,32
    sub t2,t2,t1
    add a0,a0,t2
    fmv.x.d t1,f5
#else
    ld t1,%pcrel_lo(1b)(t0)
#endif
    srli t2,t1,32
    slli t1,t1,32
    srli t1,t1,32
    sub t1,t1,t2
    add a0,a0,t1
#else
    add_data app_const
#endif
#endif
#if defined(__aarch64__)
    uxth w0,w0
#else
    slli a0,a0,48
    srli a0,a0,48
#endif
    ret
.size provider_extra,.-provider_extra
.section .bss.provider,"aw",@nobits
#ifndef CAO_NARROW_ADDRESS
.p2align 6
#endif
.globl provider_zero
.type provider_zero,%object
provider_zero:
#ifdef CAO_NARROW_ADDRESS
.zero 1
#elif defined(CAO_SIMD_ADDRESS)
.zero 16
#else
.zero 4
#endif
.size provider_zero,.-provider_zero
