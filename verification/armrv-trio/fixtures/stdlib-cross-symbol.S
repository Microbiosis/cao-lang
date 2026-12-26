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
#if defined(CAO_CONDITIONAL_BRANCH)
#if defined(__aarch64__)
    cmp wzr,wzr
    b.ne stdlib_branch_trap
    b.eq std_helper
    brk #0
#else
    .reloc ., R_RISCV_BRANCH, stdlib_branch_trap
    .word 0x00001063
    .reloc ., R_RISCV_BRANCH, std_helper
    .word 0x00000063
    .word 0
#endif
#elif defined(CAO_TAIL_BRANCH)
#if defined(__aarch64__)
    b std_helper
#else
    tail std_helper
#endif
#elif defined(__aarch64__)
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
    ret
#else
    addi a0,a0,5
    ret
#endif
.size std_extra,.-std_extra

#ifdef CAO_CONDITIONAL_BRANCH
.section .text.stdlib_branch_trap,"ax",@progbits
.p2align 2
.globl stdlib_branch_trap
.type stdlib_branch_trap,%function
stdlib_branch_trap:
#if defined(__aarch64__)
    brk #0
#else
    .word 0
#endif
.size stdlib_branch_trap,.-stdlib_branch_trap
#endif
