/* SPDX-License-Identifier: MIT
 * Checked 16-bit standard-library scalar operations.
 * Register 0: low 16 bits of lhs/result; register 1: rhs/status.
 * On arithmetic failure return original lhs and status 6.
 * Division additionally returns remainder in register 2 (zero on failure).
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

begin ucmp
    cmp w0,w1
    cset w2,hi
    cset w3,lo
    sub w2,w2,w3
done ucmp
begin scmp
    sxth w2,w0
    sxth w3,w1
    cmp w2,w3
    cset w2,gt
    cset w3,lt
    sub w2,w2,w3
done scmp
begin udivmod
    cbz w1,1f
    udiv w3,w0,w1
    msub w2,w3,w1,w0
    mov w0,w3
    mov w1,#0
    ret
1:  mov w2,#0
    mov w1,#6
    ret
.size cao_number_udivmod,.-cao_number_udivmod
begin sdivmod
    cbz w1,1f
    sxth w3,w0
    sxth w4,w1
    sdiv w5,w3,w4
    sxth w6,w5
    cmp w5,w6
    b.ne 1f
    msub w2,w5,w4,w3
    uxth w2,w2
    uxth w0,w5
    mov w1,#0
    ret
1:  mov w2,#0
    mov w1,#6
    ret
.size cao_number_sdivmod,.-cao_number_sdivmod
begin ugcd
    mov w2,w0
    mov w3,w1
2:  cbz w3,3f
    udiv w4,w2,w3
    msub w4,w4,w3,w2
    mov w2,w3
    mov w3,w4
    b 2b
3:
done ugcd
begin uisqrt
    mov w2,#0
2:  add w3,w2,#1
    mul w4,w3,w3
    cmp w4,w0
    b.hi 3f
    mov w2,w3
    b 2b
3:
done uisqrt
begin uand
    and w2,w0,w1
done uand
begin uor
    orr w2,w0,w1
done uor
begin uxor
    eor w2,w0,w1
done uxor

begin unot
    mvn w2,w0
done unot
begin ushiftl
    cmp w1,#15
    b.hi 1f
    lsl w2,w0,w1
done ushiftl
begin ushiftr
    cmp w1,#15
    b.hi 1f
    lsr w2,w0,w1
done ushiftr
begin sshiftr
    cmp w1,#15
    b.hi 1f
    sxth w2,w0
    asr w2,w2,w1
done sshiftr
begin upopcount
    mov w2,#0
    mov w3,w0
2:  cbz w3,3f
    sub w4,w3,#1
    and w3,w3,w4
    add w2,w2,#1
    b 2b
3:
done upopcount
begin uclz
    clz w2,w0
    sub w2,w2,#16
done uclz
begin uctz
    rbit w2,w0
    clz w2,w2
    mov w3,#16
    cmp w2,w3
    csel w2,w2,w3,lo
done uctz
begin urotl
    orr w2,w0,w0,lsl #16
    neg w1,w1
    ror w2,w2,w1
done urotl
begin urotr
    orr w2,w0,w0,lsl #16
    ror w2,w2,w1
done urotr

begin umin
    cmp w0,w1
    csel w2,w0,w1,ls
done umin
begin umax
    cmp w0,w1
    csel w2,w0,w1,hs
done umax
begin smin
    sxth w2,w0
    sxth w3,w1
    cmp w2,w3
    csel w2,w0,w1,le
done smin
begin smax
    sxth w2,w0
    sxth w3,w1
    cmp w2,w3
    csel w2,w0,w1,ge
done smax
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

begin ucmp
    sltu t0,a1,a0
    sltu t1,a0,a1
    sub t0,t0,t1
done ucmp
begin scmp
    slli t0,a0,48
    srai t0,t0,48
    slli t1,a1,48
    srai t1,t1,48
    slt t2,t1,t0
    slt t1,t0,t1
    sub t0,t2,t1
done scmp
begin udivmod
    beqz a1,24
    divu t0,a0,a1
    remu a2,a0,a1
    mv a0,t0
    li a1,0
    ret
    li a2,0
    li a1,6
    ret
.size cao_number_udivmod,.-cao_number_udivmod
begin sdivmod
    beqz a1,64
    slli t0,a0,48
    srai t0,t0,48
    slli t1,a1,48
    srai t1,t1,48
    div t2,t0,t1
    slli t3,t2,48
    srai t3,t3,48
    bne t2,t3,32
    rem a2,t0,t1
    slli a2,a2,48
    srli a2,a2,48
    slli a0,t2,48
    srli a0,a0,48
    li a1,0
    ret
    li a2,0
    li a1,6
    ret
.size cao_number_sdivmod,.-cao_number_sdivmod
begin ugcd
    mv t0,a0
    mv t1,a1
    beqz t1,20
    remu t2,t0,t1
    mv t0,t1
    mv t1,t2
    j -16
done ugcd
begin uisqrt
    li t0,0
    addi t1,t0,1
    mul t2,t1,t1
    bgtu t2,a0,12
    mv t0,t1
    j -16
done uisqrt
begin uand
    and t0,a0,a1
done uand
begin uor
    or t0,a0,a1
done uor
begin uxor
    xor t0,a0,a1
done uxor

begin unot
    not t0,a0
done unot
begin ushiftl
    li t1,16
    bgeu a1,t1,24
    sll t0,a0,a1
done ushiftl
begin ushiftr
    li t1,16
    bgeu a1,t1,24
    srl t0,a0,a1
done ushiftr
begin sshiftr
    li t1,16
    bgeu a1,t1,32
    slli t0,a0,48
    srai t0,t0,48
    sra t0,t0,a1
done sshiftr
begin upopcount
    mv t1,a0
    li t0,0
    beqz t1,20
    addi t2,t1,-1
    and t1,t1,t2
    addi t0,t0,1
    j -16
done upopcount
begin uclz
    li t0,16
    mv t1,a0
    beqz t1,16
    addi t0,t0,-1
    srli t1,t1,1
    j -12
done uclz
begin uctz
    li t0,16
    beqz a0,32
    li t0,0
    mv t1,a0
    andi t2,t1,1
    bnez t2,16
    srli t1,t1,1
    addi t0,t0,1
    j -16
done uctz
begin urotl
    andi t1,a1,15
    neg t2,t1
    andi t2,t2,15
    sll t0,a0,t1
    srl t3,a0,t2
    or t0,t0,t3
done urotl
begin urotr
    andi t1,a1,15
    neg t2,t1
    andi t2,t2,15
    srl t0,a0,t1
    sll t3,a0,t2
    or t0,t0,t3
done urotr


/* Selection returns an already zero-extended input: no arithmetic failure
 * or second normalization is necessary. Keep the bounded object source
 * compact without changing the calling convention. */
.macro select_done name
    li a1,0
    ret
.size cao_number_\name,.-cao_number_\name
.endm
begin umin
    bleu a0,a1,8
    mv a0,a1
select_done umin
begin umax
    bgeu a0,a1,8
    mv a0,a1
select_done umax
begin smin
    slli t1,a0,48
    srai t1,t1,48
    slli t2,a1,48
    srai t2,t2,48
    ble t1,t2,8
    mv a0,a1
select_done smin
begin smax
    slli t1,a0,48
    srai t1,t1,48
    slli t2,a1,48
    srai t2,t2,48
    bge t1,t2,8
    mv a0,a1
select_done smax
#endif
