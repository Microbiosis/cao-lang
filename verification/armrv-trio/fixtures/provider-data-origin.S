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
#ifdef CAO_FUNCTION_PTR
    bl provider_indirect_std
#else
    bl cao_number_uadd
#endif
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
#ifdef CAO_FUNCTION_PTR
    jal ra,provider_indirect_std
#else
    jal ra,cao_number_uadd
#endif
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
#ifdef CAO_COMMON
#if defined(__aarch64__)
    adrp x9,provider_zero
    add x9,x9,:lo12:provider_zero
    mov w10,#31
    str w10,[x9,#4]
#else
1:  auipc t0,%pcrel_hi(provider_zero)
    addi t0,t0,%pcrel_lo(1b)
    li t1,31
    sw t1,4(t0)
#endif
#endif
    add_data app_const
#if defined(__aarch64__)
    uxth w0,w0
#else
    slli a0,a0,48
    srli a0,a0,48
#endif
    ret
.size provider_extra,.-provider_extra
#ifdef CAO_COMMON
.type provider_zero,%object
#ifndef CAO_COMMON_EXTERNAL
.comm provider_zero,8,4
#endif
#else
.section .bss.provider,"aw",@nobits
.p2align 6
.globl provider_zero
.type provider_zero,%object
provider_zero: .zero 4
.size provider_zero,.-provider_zero
#endif

#ifdef CAO_FUNCTION_PTR
.section .text.indirect_std,"ax",@progbits
.p2align 2
.globl provider_indirect_std
.type provider_indirect_std,%function
provider_indirect_std:
#if defined(__aarch64__)
    adr x9,1f
    ldrsw x10,[x9]
    add x9,x9,x10
#ifdef CAO_ABSOLUTE32
    ldr w9,[x9]
#else
    ldr x9,[x9]
#endif
    br x9
1:  .reloc 1b,R_AARCH64_PREL32,provider_std_ptr
#else
    auipc t0,0
    addi t0,t0,24
    lw t1,0(t0)
    add t0,t0,t1
#ifdef CAO_ABSOLUTE32
    lwu t0,0(t0)
#else
    ld t0,0(t0)
#endif
    jalr zero,0(t0)
1:  .reloc 1b,R_RISCV_32_PCREL,provider_std_ptr
#endif
    .word 0
.size provider_indirect_std,.-provider_indirect_std
.section .data.indirect_std,"aw",@progbits
.p2align 3
.globl provider_std_ptr
.type provider_std_ptr,%object
provider_std_ptr:
#ifdef CAO_ABSOLUTE32
    .word cao_number_uadd
#else
    .quad cao_number_uadd
#endif
.size provider_std_ptr,.-provider_std_ptr
#endif
