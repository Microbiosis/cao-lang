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

.type std_counter,%object
#ifdef CAO_COMMON
.type provider_zero,%object
#ifndef CAO_COMMON_EXTERNAL
.comm provider_zero,8,32
#endif
#endif
#ifdef CAO_WEAK_PTR
.weak optional_data
.type optional_data,%object
.weak optional_func
.type optional_func,%function
#elif !defined(CAO_ABS_CONSTANT) && !defined(CAO_COMMON)
.type cao_provider_bias,%object
#endif
.section .text.calc,"ax",@progbits
.p2align 5
.globl app_helper
.type app_helper,%function
app_helper:
#if defined(__aarch64__)
    stp x19,x30,[sp,#-16]!
#ifdef CAO_FUNCTION_PTR
    bl ic_cao_number_uadd
#else
    bl cao_number_uadd
#endif
    ldp x19,x30,[sp],#16
    ret
#else
    addi sp,sp,-16
    sd ra,8(sp)
#ifdef CAO_FUNCTION_PTR
    jal ra,ic_cao_number_uadd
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
#ifdef CAO_FUNCTION_PTR
    bl ic_provider
#else
    bl provider
#endif
#ifdef CAO_FUNCTION_PTR
    bl ic_provider_extra
#else
    bl provider_extra
#endif
#ifdef CAO_FUNCTION_PTR
    bl ic_app_data
#else
    bl app_data
#endif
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
    bne a0,t0,72
    lhu a0,0(sp)
    lhu a1,2(sp)
    jal ra,app_helper
    bnez a1,64
#ifdef CAO_FUNCTION_PTR
    jal ra,ic_provider
#else
    jal ra,provider
#endif
#ifdef CAO_FUNCTION_PTR
    jal ra,ic_provider_extra
#else
    jal ra,provider_extra
#endif
#ifdef CAO_FUNCTION_PTR
    jal ra,ic_app_data
#else
    jal ra,app_data
#endif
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
    add_data app_const
    add_data std_counter
#if defined(__aarch64__)
    adr x9,1f
    ldrsw x10,[x9]
    add x9,x9,x10
#ifdef CAO_ABSOLUTE_PTR
#ifdef CAO_ABSOLUTE32
    ldr w10,[x9]
#else
    ldr x10,[x9]
#endif
#ifdef CAO_WEAK_PTR
    cbz x10,2f
#endif
#ifdef CAO_ABS_CONSTANT
    mov w9,w10
#else
    ldr w9,[x10]
#endif
#else
    ldrsw x10,[x9]
    ldr w9,[x9,x10]
#endif
    add w0,w0,w9
    b 2f
1:  .reloc 1b,R_AARCH64_PREL32,app_ptr
#else
    auipc t0,0
#ifdef CAO_WEAK_PTR
    addi t0,t0,44
#else
    addi t0,t0,40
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
#ifdef CAO_WEAK_PTR
    beqz t0,12
#endif
#ifdef CAO_ABS_CONSTANT
    mv t1,t0
#else
    lwu t1,0(t0)
#endif
    add a0,a0,t1
    jal zero,12
    nop
1:  .reloc 1b,R_RISCV_32_PCREL,app_ptr
#endif
    .word 0
2:
    ret
.size app_data,.-app_data
.section .rodata.app,"a",@progbits
.p2align 5
.globl app_const
.type app_const,%object
app_const: .word 2
.size app_const,.-app_const

#ifdef CAO_ABS_CONSTANT_RW
.section .data.ptr,"aw",@progbits
#else
.section .rodata.ptr,"a",@progbits
#endif
#ifdef CAO_ABSOLUTE_PTR
.p2align 3
#else
.p2align 2
#endif
.globl app_ptr
.type app_ptr,%object
app_ptr:
#ifdef CAO_ABSOLUTE_PTR
#ifdef CAO_WEAK_PTR
#ifdef CAO_ABSOLUTE32
.word optional_data
#else
.quad optional_data
#endif
#elif defined(CAO_ABS_CONSTANT)
#ifdef CAO_ABSOLUTE32
.word cao_constant+3
#else
.quad cao_constant+3
#endif
#elif defined(CAO_COMMON)
#ifdef CAO_ABSOLUTE32
.word provider_zero+4
#else
.quad provider_zero+4
#endif
#elif defined(CAO_ABSOLUTE32)
.word cao_provider_bias+4
#else
.quad cao_provider_bias+4
#endif
#else
#if defined(__aarch64__)
.reloc app_ptr,R_AARCH64_PREL32,cao_provider_bias+4
#else
.reloc app_ptr,R_RISCV_32_PCREL,cao_provider_bias+4
#endif
.word 0
#endif
.size app_ptr,.-app_ptr

#ifdef CAO_FUNCTION_PTR
/* Four actual indirect tail calls: two ABI imports, one ordinary external
   function and one local named function. Both R-- and RW- pointer cells. */
.macro ptr_call name,sym,flags
.section .text.ic,"ax",@progbits
.p2align 2
.globl ic_\name
.type ic_\name,%function
ic_\name:
#if defined(__aarch64__)
    adr x9,1f
    ldrsw x10,[x9]
    add x9,x9,x10
#ifdef CAO_ABSOLUTE32
    ldr w9,[x9]
#else
    ldr x9,[x9]
#endif
#ifdef CAO_WEAK_PTR
    cbz x9,2f
#endif
    br x9
#ifdef CAO_WEAK_PTR
2:  ret
#endif
1:  .reloc 1b,R_AARCH64_PREL32,ptr_\name
#else
    auipc t0,0
#ifdef CAO_WEAK_PTR
    addi t0,t0,32
#else
    addi t0,t0,24
#endif
    lw t1,0(t0)
    add t0,t0,t1
#ifdef CAO_ABSOLUTE32
    lwu t0,0(t0)
#else
    ld t0,0(t0)
#endif
#ifdef CAO_WEAK_PTR
    beqz t0,8
#endif
    jalr zero,0(t0)
#ifdef CAO_WEAK_PTR
    ret
#endif
1:  .reloc 1b,R_RISCV_32_PCREL,ptr_\name
#endif
    .word 0
.size ic_\name,.-ic_\name
.section .ptr.\flags,"\flags",@progbits
.p2align 3
.globl ptr_\name
.type ptr_\name,%object
ptr_\name:
#ifdef CAO_ABSOLUTE32
    .word \sym
#else
    .quad \sym
#endif
.size ptr_\name,.-ptr_\name
.endm
#ifndef CAO_WEAK_PTR
.type provider_extra,%function
#endif
ptr_call cao_number_uadd,cao_number_uadd,a
ptr_call provider,provider,aw
#ifdef CAO_WEAK_PTR
ptr_call provider_extra,optional_func,a
#else
ptr_call provider_extra,provider_extra,a
#endif
ptr_call app_data,app_data,aw
#endif
