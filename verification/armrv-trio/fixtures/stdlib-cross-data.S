/* SPDX-License-Identifier: MIT
 * number.uadd (service 1, method 27), checked u16+u16.
 * Register 0 is the result cell; register 1 is the Cao status.
 * On overflow preserve input/result cell 0 and set status 6. */
#if !defined(__aarch64__)
.option norelax
.option norvc
#endif
.section .text.add_impl,"ax",@progbits
.p2align 5
.globl std_helper
.type std_helper,%function
std_helper:
#if defined(__aarch64__)
    uxth w0,w0
    uxth w1,w1
    add w2,w0,w1
    lsr w3,w2,#16
    cbnz w3,1f
    mov w0,w2
    mov w1,#0
    ret
1:  mov w1,#6
    ret
#else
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
#endif
.size std_helper,.-std_helper

.section .text.add_entry,"ax",@progbits
.p2align 4
.globl cao_number_uadd
.type cao_number_uadd,%function
cao_number_uadd:
#if defined(__aarch64__)
    stp x19,x30,[sp,#-16]!
#ifdef CAO_GOT_ADDRESS
    adrp x9,:got:std_helper
    ldr x9,[x9,:got_lo12:std_helper]
    blr x9
#elif defined(CAO_ADR_ADDRESS)
    adr x9,std_helper
    blr x9
#else
    bl std_helper
#endif
    ldp x19,x30,[sp],#16
    ret
#else
    addi sp,sp,-16
    sd ra,8(sp)
#ifdef CAO_GOT_ADDRESS
1:  auipc t0,%got_pcrel_hi(std_helper)
    ld t0,%pcrel_lo(1b)(t0)
    jalr ra,t0,0
#else
    jal ra,std_helper
#endif
    ld ra,8(sp)
    addi sp,sp,16
    ret
#endif
.size cao_number_uadd,.-cao_number_uadd

.section .text.std_extra,"ax",@progbits
.p2align 4
.globl std_extra
.type std_extra,%function
std_extra:
#if defined(__aarch64__)
    add w0,w0,#5
#ifdef CAO_LITERAL_ADDRESS
    ldr w10,std_counter
    add w10,w10,#1
    adrp x9,std_counter
    str w10,[x9,:lo12:std_counter]
    add w0,w0,w10
    mov w11,#1
    adrp x9,provider_zero
    str w11,[x9,:lo12:provider_zero]
    ret
#elif defined(CAO_SIMD_ADDRESS)
    adrp x9,std_counter
    ldr s9,[x9,:lo12:std_counter]
    fmov w10,s9
    add w10,w10,#1
    fmov s9,w10
    str s9,[x9,:lo12:std_counter]
    ldr d9,[x9,:lo12:std_counter]
    str d9,[x9,:lo12:std_counter]
    ldr q9,[x9,:lo12:std_counter]
    str q9,[x9,:lo12:std_counter]
    ldr h9,[x9,:lo12:std_counter]
    str h9,[x9,:lo12:std_counter]
    ldr b9,[x9,:lo12:std_counter]
    str b9,[x9,:lo12:std_counter]
    umov w10,v9.b[0]
    add w0,w0,w10
    mov w11,#1
    fmov s9,w11
    adrp x9,provider_zero
    str q9,[x9,:lo12:provider_zero]
    ret
#elif defined(CAO_NARROW_ADDRESS)
    adrp x9,std_counter
    ldrh w10,[x9,:lo12:std_counter]
    add w10,w10,#1
    strh w10,[x9,:lo12:std_counter]
    sub w10,w10,#8,lsl #12
    add w0,w0,w10
    mov w11,#1
    adrp x9,provider_zero
    strb w11,[x9,:lo12:provider_zero]
    ret
#elif defined(CAO_MEMORY_ADDRESS)
    adrp x9,std_counter
#ifdef CAO_INTERLEAVED_ADDRESS
    nop
#endif
    ldr x10,[x9,:lo12:std_counter]
    add x10,x10,#1
    mov x11,#1
    add x10,x10,x11,lsl #32
#ifndef CAO_SHARED_HIGH
    adrp x9,std_counter
#endif
#ifdef CAO_INTERLEAVED_ADDRESS
    nop
#endif
    str x10,[x9,:lo12:std_counter]
    add w0,w0,w10
    mov w11,#1
    /* Keep the relocation pair adjacent. */
    adrp x9,provider_zero
#ifdef CAO_INTERLEAVED_ADDRESS
    nop
#endif
    str w11,[x9,:lo12:provider_zero]
    ret
#else
#if defined(CAO_GOT_ADDRESS)
    adrp x9,:got:std_counter
    ldr x9,[x9,:got_lo12:std_counter]
#elif defined(CAO_ADR_ADDRESS)
    adr x9,std_counter
#elif defined(CAO_PAGE_ADDRESS)
    adrp x9,std_counter
    add x9,x9,:lo12:std_counter
#else
    adr x9,1f
    ldrsw x10,[x9]
    add x9,x9,x10
#endif
    ldr w10,[x9]
    add w10,w10,#1
    str w10,[x9]
    add w0,w0,w10
#if defined(CAO_GOT_ADDRESS)
    adrp x9,:got:provider_zero
    ldr x9,[x9,:got_lo12:provider_zero]
#elif defined(CAO_ADR_ADDRESS)
    adr x9,provider_zero
    mov w11,#1
    str w11,[x9]
    ret
#elif defined(CAO_PAGE_ADDRESS)
    adrp x9,provider_zero
    add x9,x9,:lo12:provider_zero
    mov w11,#1
    str w11,[x9]
    ret
#else
    b 2f
1:  .reloc 1b,R_AARCH64_PREL32,std_counter
    .word 0
2:  adr x9,3f
    ldrsw x10,[x9]
    mov w11,#1
    str w11,[x9,x10]
    b 4f
3:  .reloc 3b,R_AARCH64_PREL32,provider_zero
    .word 0
4:  ret
#endif
#endif
#else
    addi a0,a0,5
#ifdef CAO_NARROW_ADDRESS
1:  auipc t0,%pcrel_hi(std_counter)
    lhu t1,%pcrel_lo(1b)(t0)
    addi t1,t1,1
    sh t1,%pcrel_lo(1b)(t0)
    li t2,32768
    sub t1,t1,t2
    add a0,a0,t1
    li t1,1
2:  auipc t0,%pcrel_hi(provider_zero)
    sb t1,%pcrel_lo(2b)(t0)
    ret
#elif defined(CAO_RV_FP_ADDRESS)
1:  auipc t0,%pcrel_hi(std_counter)
    fld f5,%pcrel_lo(1b)(t0)
    fmv.x.d t1,f5
    addi t1,t1,1
    li t2,1
    slli t2,t2,32
    add t1,t1,t2
    fmv.d.x f5,t1
    fsd f5,%pcrel_lo(1b)(t0)
    flw f5,%pcrel_lo(1b)(t0)
    fmv.x.w t1,f5
    fsw f5,%pcrel_lo(1b)(t0)
    add a0,a0,t1
    li t1,1
    fmv.w.x f5,t1
2:  auipc t0,%pcrel_hi(provider_zero)
    fsw f5,%pcrel_lo(2b)(t0)
    ret
#elif defined(CAO_MEMORY_ADDRESS)
#ifdef CAO_RELAX_HINTS
    .option push
    .option relax
#endif
1:  auipc t0,%pcrel_hi(std_counter)
#ifdef CAO_INTERLEAVED_ADDRESS
    nop
#endif
    ld t1,%pcrel_lo(1b)(t0)
    addi t1,t1,1
    li t2,1
    slli t2,t2,32
    add t1,t1,t2
#ifndef CAO_SHARED_HIGH
2:  auipc t0,%pcrel_hi(std_counter)
#endif
#ifdef CAO_INTERLEAVED_ADDRESS
    nop
#endif
#ifdef CAO_SHARED_HIGH
    sd t1,%pcrel_lo(1b)(t0)
#else
    sd t1,%pcrel_lo(2b)(t0)
#endif
    slli t1,t1,32
    srli t1,t1,32
    add a0,a0,t1
    li t1,1
3:  auipc t0,%pcrel_hi(provider_zero)
#ifdef CAO_INTERLEAVED_ADDRESS
    nop
#endif
    sw t1,%pcrel_lo(3b)(t0)
#ifdef CAO_RELAX_HINTS
    .option pop
#endif
    ret
#elif defined(CAO_GOT_ADDRESS)
1:  auipc t0,%got_pcrel_hi(std_counter)
    ld t0,%pcrel_lo(1b)(t0)
    lwu t1,0(t0)
    addi t1,t1,1
    sw t1,0(t0)
    add a0,a0,t1
2:  auipc t0,%got_pcrel_hi(provider_zero)
    ld t0,%pcrel_lo(2b)(t0)
    li t1,1
    sw t1,0(t0)
    ret
#elif defined(CAO_PAGE_ADDRESS)
1:  auipc t0,%pcrel_hi(std_counter)
    addi t0,t0,%pcrel_lo(1b)
    lwu t1,0(t0)
    addi t1,t1,1
    sw t1,0(t0)
    add a0,a0,t1
2:  auipc t0,%pcrel_hi(provider_zero)
    addi t0,t0,%pcrel_lo(2b)
    li t1,1
    sw t1,0(t0)
    ret
#else
    auipc t0,0
    addi t0,t0,36
    lw t1,0(t0)
    add t0,t0,t1
    lwu t1,0(t0)
    addi t1,t1,1
    sw t1,0(t0)
    add a0,a0,t1
    jal zero,8
1:  .reloc 1b,R_RISCV_32_PCREL,std_counter
    .word 0
    auipc t0,0
    addi t0,t0,28
    lw t1,0(t0)
    add t0,t0,t1
    li t1,1
    sw t1,0(t0)
    jal zero,8
3:  .reloc 3b,R_RISCV_32_PCREL,provider_zero
    .word 0
    ret
#endif
#endif
.size std_extra,.-std_extra
.type provider_zero,%object
.section .data.std,"aw",@progbits
#ifdef CAO_NARROW_ADDRESS
.p2align 1
#else
.p2align 4
#endif
.globl std_counter
.type std_counter,%object
std_counter:
#ifdef CAO_NARROW_ADDRESS
    .hword 0x8007
#else
    .word 7
#ifdef CAO_SIMD_ADDRESS
    .word 0,0,0
#elif defined(CAO_MEMORY_ADDRESS)
    .word 1
#endif
#endif
.size std_counter,.-std_counter
