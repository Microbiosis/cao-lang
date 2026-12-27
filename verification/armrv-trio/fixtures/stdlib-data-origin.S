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
    bl std_helper
    ldp x19,x30,[sp],#16
    ret
#else
    addi sp,sp,-16
    sd ra,8(sp)
    jal ra,std_helper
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
    adr x9,1f
    ldrsw x10,[x9]
    add x9,x9,x10
#ifdef CAO_LOCAL_DATA_PTR
#ifdef CAO_ABSOLUTE_PTR
#ifdef CAO_ABSOLUTE32
    ldr w9,[x9]
#else
    ldr x9,[x9]
#endif
    nop
#else
    ldrsw x10,[x9]
    add x9,x9,x10
#endif
#endif
    ldr w10,[x9]
    add w10,w10,#1
    str w10,[x9]
    add w0,w0,w10
    b 2f
#ifdef CAO_LOCAL_DATA_PTR
1:  .reloc 1b,R_AARCH64_PREL32,std_local_ptr
#else
1:  .reloc 1b,R_AARCH64_PREL32,std_counter
#endif
    .word 0
2:  adr x9,3f
    ldrsw x10,[x9]
    add x9,x9,x10
#ifdef CAO_ABSOLUTE_PTR
#ifdef CAO_ABSOLUTE32
    ldr w10,[x9]
#else
    ldr x10,[x9]
#endif
#ifdef CAO_COMMON
    ldr w11,[x10]
    add w0,w0,w11
#endif
    mov w11,#1
    str w11,[x10]
#else
    ldrsw x10,[x9]
    mov w11,#1
    str w11,[x9,x10]
#endif
    b 4f
3:  .reloc 3b,R_AARCH64_PREL32,std_ptr
    .word 0
4:  ret
#else
    addi a0,a0,5
    auipc t0,0
#ifdef CAO_LOCAL_DATA_PTR
    addi t0,t0,44
#else
    addi t0,t0,36
#endif
    lw t1,0(t0)
    add t0,t0,t1
#ifdef CAO_LOCAL_DATA_PTR
#ifdef CAO_ABSOLUTE_PTR
#ifdef CAO_ABSOLUTE32
    lwu t0,0(t0)
#else
    ld t0,0(t0)
#endif
    nop
#else
    lw t1,0(t0)
    add t0,t0,t1
#endif
#endif
    lwu t1,0(t0)
    addi t1,t1,1
    sw t1,0(t0)
    add a0,a0,t1
    jal zero,8
#ifdef CAO_LOCAL_DATA_PTR
1:  .reloc 1b,R_RISCV_32_PCREL,std_local_ptr
#else
1:  .reloc 1b,R_RISCV_32_PCREL,std_counter
#endif
    .word 0
    auipc t0,0
#ifdef CAO_COMMON
    addi t0,t0,44
#else
    addi t0,t0,36
#endif
    lw t1,0(t0)
    add t0,t0,t1
#ifdef CAO_ABSOLUTE_PTR
#ifdef CAO_ABSOLUTE32
    lwu t0,0(t0)
#else
    ld t0,0(t0)
#endif
    nop
#else
    lw t1,0(t0)
    add t0,t0,t1
#endif
#ifdef CAO_COMMON
    lwu t1,0(t0)
    add a0,a0,t1
#endif
    li t1,1
    sw t1,0(t0)
    jal zero,8
3:  .reloc 3b,R_RISCV_32_PCREL,std_ptr
    .word 0
    ret
#endif
.size std_extra,.-std_extra
.type provider_zero,%object
.section .data.std,"aw",@progbits
.p2align 4
.globl std_counter
.type std_counter,%object
std_counter: .word 7
.size std_counter,.-std_counter

.section .data.ptr,"aw",@progbits
#ifdef CAO_ABSOLUTE_PTR
.p2align 3
#else
.p2align 2
#endif
.globl std_ptr
.type std_ptr,%object
std_ptr:
#ifdef CAO_ABSOLUTE_PTR
#ifdef CAO_ABSOLUTE32
.word provider_zero
#else
.quad provider_zero
#endif
#else
#if defined(__aarch64__)
.reloc std_ptr,R_AARCH64_PREL32,provider_zero
#else
.reloc std_ptr,R_RISCV_32_PCREL,provider_zero
#endif
.word 0
#endif
.size std_ptr,.-std_ptr

#ifdef CAO_LOCAL_DATA_PTR
.section .data.localptr,"aw",@progbits
#ifdef CAO_ABSOLUTE_PTR
.p2align 3
#else
.p2align 2
#endif
.globl std_local_ptr
.type std_local_ptr,%object
std_local_ptr:
#ifdef CAO_ABSOLUTE_PTR
#ifdef CAO_ABSOLUTE32
.word std_counter
#else
.quad std_counter
#endif
#else
#if defined(__aarch64__)
.reloc std_local_ptr,R_AARCH64_PREL32,std_counter
#else
.reloc std_local_ptr,R_RISCV_32_PCREL,std_counter
#endif
.word 0
#endif
.size std_local_ptr,.-std_local_ptr
#endif
