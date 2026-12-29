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
    lwu t1,%pcrel_lo(1b)(t0)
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

.type std_counter,%object
.type cao_provider_bias,%object
.section .text.calc,"ax",@progbits
.p2align 5
.globl app_helper
.type app_helper,%function
app_helper:
#if defined(__aarch64__)
    stp x19,x30,[sp,#-16]!
#ifdef CAO_GOT_ADDRESS
    adrp x9,:got:cao_number_uadd
    ldr x9,[x9,:got_lo12:cao_number_uadd]
    blr x9
#elif defined(CAO_ADR_ADDRESS)
    adr x9,cao_number_uadd
    blr x9
#else
    bl cao_number_uadd
#endif
    ldp x19,x30,[sp],#16
    ret
#else
    addi sp,sp,-16
    sd ra,8(sp)
#ifdef CAO_GOT_ADDRESS
1:  auipc t0,%got_pcrel_hi(cao_number_uadd)
    ld t0,%pcrel_lo(1b)(t0)
    jalr ra,t0,0
#else
    jal ra,cao_number_uadd
#endif
    ld ra,8(sp)
    addi sp,sp,16
    ret
#endif
.size app_helper,.-app_helper
.section .text.entry,"ax",@progbits
.p2align 4
.globl _start
.type _start,%function
_start:
#if defined(__aarch64__)
    sub sp,sp,#16
    mov x0,#0
    mov x1,sp
    mov x2,#4
    mov x8,#63
    svc #0
    cmp x0,#4
    b.ne 1f
    ldrh w0,[sp]
    ldrh w1,[sp,#2]
    bl app_helper
    cbnz w1,2f
#ifdef CAO_GOT_ADDRESS
    adrp x9,:got:provider
    ldr x9,[x9,:got_lo12:provider]
    blr x9
    adrp x9,:got:provider_extra
    ldr x9,[x9,:got_lo12:provider_extra]
    blr x9
#elif defined(CAO_ADR_ADDRESS)
    adr x9,provider
    blr x9
    adr x9,provider_extra
    blr x9
#else
    bl provider
    bl provider_extra
#endif
    bl app_data
    strh w0,[sp]
    mov x0,#1
    mov x1,sp
    mov x2,#2
    mov x8,#64
    svc #0
    cmp x0,#2
    b.ne 1f
    mov x0,#0
    b 3f
1:  mov x0,#1
    b 3f
2:  mov x0,x1
3:  mov x8,#93
    svc #0
#else
    .option norelax
    .option norvc
    addi sp,sp,-16
    li a0,0
    mv a1,sp
    li a2,4
    li a7,63
    ecall
    li t0,4
#ifdef CAO_GOT_ADDRESS
    bne a0,t0,88
#else
    bne a0,t0,72
#endif
    lhu a0,0(sp)
    lhu a1,2(sp)
    jal ra,app_helper
#ifdef CAO_GOT_ADDRESS
    bnez a1,80
1:  auipc t0,%got_pcrel_hi(provider)
    ld t0,%pcrel_lo(1b)(t0)
    jalr ra,t0,0
1:  auipc t0,%got_pcrel_hi(provider_extra)
    ld t0,%pcrel_lo(1b)(t0)
    jalr ra,t0,0
#else
    bnez a1,64
    jal ra,provider
    jal ra,provider_extra
#endif
    jal ra,app_data
    sh a0,0(sp)
    li a0,1
    mv a1,sp
    li a2,2
    li a7,64
    ecall
    li t0,2
    bne a0,t0,12
    li a0,0
    jal zero,16
1:  li a0,1
    jal zero,8
2:  mv a0,a1
3:  li a7,93
    ecall
#endif
.size _start,.-_start

.section .text.app_data,"ax",@progbits
.p2align 4
.globl app_data
.type app_data,%function
app_data:
#if defined(CAO_LITERAL_ADDRESS) && defined(__aarch64__)
    ldr w9,app_const
    ldr x10,app_const
    ldr s11,app_const
    ldr d12,app_const
    ldr q31,app_const+16
    ldrsw x14,app_const+4
    fmov w11,s11
    fmov x12,d12
    umov w13,v31.s[0]
    add w0,w0,w9
    add w0,w0,w10
    add w0,w0,w11
    add w0,w0,w12
    add w0,w0,w13
    sub w0,w0,#11
    asr x14,x14,#32
    add x14,x14,#1
    add w0,w0,w14
    add_data std_counter
#elif defined(CAO_SIMD_ADDRESS) && defined(__aarch64__)
    /* A single ADRP serves SIMD register 9 and integer register 9
       without aliasing. Distinct load widths exercise the scale. */
    adrp x9,app_const
    ldr q9,[x9,:lo12:app_const]
    ldr d10,[x9,:lo12:app_const]
    ldr s11,[x9,:lo12:app_const]
    ldr h12,[x9,:lo12:app_const]
    ldr b13,[x9,:lo12:app_const]
    ldrsw x14,[x9,:lo12:app_const]
    umov w15,v9.s[0]
    fmov x10,d10
    fmov w11,s11
    umov w12,v12.h[0]
    umov w13,v13.b[0]
    add w0,w0,w15
    add w0,w0,w10
    add w0,w0,w11
    add w0,w0,w12
    add w0,w0,w13
    add w0,w0,w14
    sub w0,w0,#10
    /* Distinct nonzero Q addend, signed word sign extension. */
    adrp x16,app_const+16
    ldr q16,[x16,:lo12:app_const+16]
    umov w15,v16.s[0]
    sub w15,w15,#5
    add w0,w0,w15
    adrp x16,app_const+4
    ldrsw x14,[x16,:lo12:app_const+4]
    asr x14,x14,#32
    add x14,x14,#1
    add w0,w0,w14
    add_data std_counter
#elif defined(CAO_NARROW_ADDRESS) && defined(__aarch64__)
    adrp x9,app_const
    adrp x11,std_counter
    ldrsb x10,[x9,:lo12:app_const]
    ldrsh x12,[x11,:lo12:std_counter]
    ldrb w13,[x9,:lo12:app_const]
    ldrh w14,[x11,:lo12:std_counter]
    add w0,w0,w10
    add w0,w0,#4
    add w0,w0,w12
    add w0,w0,#8,lsl #12
    sub w13,w13,#254
    sub w14,w14,#8,lsl #12
    sub w14,w14,#8
    add w0,w0,w13
    add w0,w0,w14
#elif defined(CAO_NARROW_ADDRESS)
1:  auipc t0,%pcrel_hi(app_const)
2:  auipc t3,%pcrel_hi(std_counter)
    lb t1,%pcrel_lo(1b)(t0)
    lh t4,%pcrel_lo(2b)(t3)
    lbu t2,%pcrel_lo(1b)(t0)
    lhu t5,%pcrel_lo(2b)(t3)
    add a0,a0,t1
    addi a0,a0,4
    add a0,a0,t4
    li t6,32768
    add a0,a0,t6
    addi t2,t2,-254
    sub t5,t5,t6
    addi t5,t5,-8
    add a0,a0,t2
    add a0,a0,t5
#elif defined(CAO_INTERLEAVED_ADDRESS) && defined(__aarch64__)
    adrp x9,app_const
    adrp x11,std_counter
#ifdef CAO_SHARED_HIGH
    add x12,x9,:lo12:app_const
    add x13,x11,:lo12:std_counter
#endif
    ldr x9,[x9,:lo12:app_const]
    ldr x11,[x11,:lo12:std_counter]
#ifdef CAO_SHARED_HIGH
    ldr x12,[x12]
    ldr x13,[x13]
    sub x12,x12,x9
    sub x13,x13,x11
    add w0,w0,w12
    add w0,w0,w13
#endif
    lsr x10,x9,#32
    sub w9,w9,w10
    add w0,w0,w9
    lsr x10,x11,#32
    sub w11,w11,w10
    add w0,w0,w11
    add w0,w0,#2
#elif defined(CAO_INTERLEAVED_ADDRESS) && defined(__riscv)
1:  auipc t0,%pcrel_hi(app_const)
2:  auipc t3,%pcrel_hi(std_counter)
#ifdef CAO_SHARED_HIGH
    addi t2,t0,%pcrel_lo(1b)
    addi t5,t3,%pcrel_lo(2b)
#endif
    ld t1,%pcrel_lo(1b)(t0)
    ld t4,%pcrel_lo(2b)(t3)
#ifdef CAO_SHARED_HIGH
    ld t2,0(t2)
    ld t5,0(t5)
    sub t2,t2,t1
    sub t5,t5,t4
    add a0,a0,t2
    add a0,a0,t5
#endif
    srli t2,t1,32
    slli t1,t1,32
    srli t1,t1,32
    sub t1,t1,t2
    add a0,a0,t1
    srli t2,t4,32
    slli t4,t4,32
    srli t4,t4,32
    sub t4,t4,t2
    add a0,a0,t4
    addi a0,a0,2
#else
#if defined(__aarch64__) && defined(CAO_MEMORY_ADDRESS)
    adrp x9,app_const
    ldr x9,[x9,:lo12:app_const]
    lsr x10,x9,#32
    sub w9,w9,w10
    add w0,w0,w9
#elif defined(CAO_MEMORY_ADDRESS)
1:  auipc t0,%pcrel_hi(app_const)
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
#if defined(__aarch64__) && defined(CAO_MEMORY_ADDRESS)
    adrp x9,std_counter
    ldr x9,[x9,:lo12:std_counter]
    lsr x10,x9,#32
    sub w9,w9,w10
    add w0,w0,w9
    add w0,w0,#2
#elif defined(CAO_MEMORY_ADDRESS)
1:  auipc t0,%pcrel_hi(std_counter)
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
    addi a0,a0,2
#else
    add_data std_counter
#endif
#endif
#if defined(CAO_NARROW_ADDRESS) && defined(__aarch64__)
    adrp x9,cao_provider_bias+5
    ldrb w10,[x9,:lo12:cao_provider_bias+5]
    add w0,w0,w10
#elif defined(CAO_NARROW_ADDRESS)
1:  auipc t0,%pcrel_hi(cao_provider_bias+5)
    lbu t1,%pcrel_lo(1b)(t0)
    add a0,a0,t1
#else
    add_data cao_provider_bias,4
#ifdef CAO_ADR_ADDRESS
    adr x9,cao_provider_bias+5
    ldrb w10,[x9]
    add w0,w0,w10
#endif
#endif
#if defined(CAO_BYTE_POINTER) && defined(__aarch64__)
    adrp x9,app_const
    add x9,x9,:lo12:app_const
    ldrb w10,[x9]
    sub w10,w10,#254
    add w0,w0,w10
    adrp x9,cao_provider_bias+5
    add x9,x9,:lo12:cao_provider_bias+5
    adrp x10,app_byte_ptrs
    ldr x10,[x10,:lo12:app_byte_ptrs]
    sub x10,x10,x9
    add w0,w0,w10
    ldrb w10,[x9]
    sub w10,w10,#3
    add w0,w0,w10
    adrp x9,app_byte_ptrs+8
    ldr x9,[x9,:lo12:app_byte_ptrs+8]
    ldrb w10,[x9]
    sub w10,w10,#254
    add w0,w0,w10
    adrp x9,app_byte_ptrs+16
    ldr x9,[x9,:lo12:app_byte_ptrs+16]
    ldrb w10,[x9]
    sub w10,w10,#128
    add w0,w0,w10
#elif defined(CAO_BYTE_POINTER)
1:  auipc t0,%pcrel_hi(app_const)
    addi t0,t0,%pcrel_lo(1b)
    lbu t1,0(t0)
    addi t1,t1,-254
    add a0,a0,t1
1:  auipc t0,%pcrel_hi(cao_provider_bias+5)
    addi t0,t0,%pcrel_lo(1b)
2:  auipc t1,%pcrel_hi(app_byte_ptrs)
    ld t1,%pcrel_lo(2b)(t1)
    sub t1,t1,t0
    add a0,a0,t1
    lbu t1,0(t0)
    addi t1,t1,-3
    add a0,a0,t1
1:  auipc t0,%pcrel_hi(app_byte_ptrs+8)
    ld t0,%pcrel_lo(1b)(t0)
    lbu t1,0(t0)
    addi t1,t1,-254
    add a0,a0,t1
1:  auipc t0,%pcrel_hi(app_byte_ptrs+16)
    ld t0,%pcrel_lo(1b)(t0)
    lbu t1,0(t0)
    addi t1,t1,-128
    add a0,a0,t1
#endif
    ret
.size app_data,.-app_data
.section .rodata.app,"a",@progbits
#ifndef CAO_NARROW_ADDRESS
.p2align 5
#endif
.globl app_const
.type app_const,%object
app_const:
#ifdef CAO_NARROW_ADDRESS
    .byte 254
#elif defined(CAO_SIMD_ADDRESS) || defined(CAO_LITERAL_ADDRESS)
    .word 2,-2,0,0,5,0,0,0
#elif defined(CAO_MEMORY_ADDRESS)
    .word 3,1
#else
    .word 2
#endif
.size app_const,.-app_const

#ifdef CAO_BYTE_POINTER
.section .rodata.ptrs,"a",@progbits
.p2align 3
.globl app_byte_ptrs
.type app_byte_ptrs,%object
app_byte_ptrs:
.quad cao_provider_bias+5
.quad app_const
.quad std_counter+1
.size app_byte_ptrs,.-app_byte_ptrs
#endif
