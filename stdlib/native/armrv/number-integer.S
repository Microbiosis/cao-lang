/* SPDX-License-Identifier: MIT
 * Checked 16-bit standard-library scalar operations.
 * Register 0: low 16 bits of lhs/result; register 1: rhs/status.
 * On arithmetic failure return original lhs and status 6.
 * Development reference; shipped package fragments emit relocatable ELF.
 */
#include "number-uadd.S"
#if defined(__aarch64__)
.macro begin name
.p2align 2
.globl cao_number_\name
.type cao_number_\name,%function
cao_number_\name:
    uxth w0,w0
    uxth w1,w1
.endm
.macro done name
    mov w0,w2
    uxth w0,w0
    mov w1,#0
    ret
1:  mov w1,#6
    ret
.size cao_number_\name,.-cao_number_\name
.endm
begin usub
    cmp w0,w1
    b.lo 1f
    sub w2,w0,w1
done usub
begin umul
    mul w2,w0,w1
    lsr w3,w2,#16
    cbnz w3,1f
done umul
.macro signed_binary name,op
begin \name
    sxth w2,w0
    sxth w3,w1
    \op w2,w2,w3
    sxth w3,w2
    cmp w2,w3
    b.ne 1f
done \name
.endm
signed_binary sadd,add
signed_binary ssub,sub
signed_binary smul,mul
begin sneg
    sxth w2,w0
    neg w2,w2
    sxth w3,w2
    cmp w2,w3
    b.ne 1f
done sneg
begin sabs
    sxth w2,w0
    cmp w2,#0
    cneg w2,w2,lt
    sxth w3,w2
    cmp w2,w3
    b.ne 1f
done sabs
#else
.macro begin name
.p2align 2
.globl cao_number_\name
.type cao_number_\name,%function
cao_number_\name:
    slli a0,a0,48
    srli a0,a0,48
    slli a1,a1,48
    srli a1,a1,48
.endm
.macro done name
    slli a0,t0,48
    srli a0,a0,48
    li a1,0
    ret
1:  li a1,6
    ret
.size cao_number_\name,.-cao_number_\name
.endm
begin usub
    sub t0,a0,a1
    bltu a0,a1,20
done usub
begin umul
    mul t0,a0,a1
    srli t1,t0,16
    bnez t1,20
done umul
.macro signed_binary name,op
begin \name
    slli t0,a0,48
    srai t0,t0,48
    slli t1,a1,48
    srai t1,t1,48
    \op t0,t0,t1
    slli t1,t0,48
    srai t1,t1,48
    bne t0,t1,20
done \name
.endm
signed_binary sadd,add
signed_binary ssub,sub
signed_binary smul,mul
begin sneg
    slli t0,a0,48
    srai t0,t0,48
    neg t0,t0
    slli t1,t0,48
    srai t1,t1,48
    bne t0,t1,20
done sneg
begin sabs
    slli t0,a0,48
    srai t0,t0,48
    bgez t0,8
    neg t0,t0
    slli t1,t0,48
    srai t1,t1,48
    bne t0,t1,20
done sabs
#endif
