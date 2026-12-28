/* SPDX-License-Identifier: MIT
 * Rows contain u16 x/y and thirty packed u64 oracle results.
 * Run real native symbols and check every bit, then call independent provider.
 */
.text
.globl cao_pfn
.type cao_pfn,@function
cao_pfn:
    pushq %rbx
    pushq %rsi
    subq $40,%rsp
    leaq test_vectors(%rip),%rbx
    movl (%rbx),%esi
    addq $4,%rbx
1:
    testl %esi,%esi
    jz 8f
.macro check name,index
    movzwl (%rbx),%ecx
    movzwl 2(%rbx),%edx
    call cao_number_\name
    cmpq (4+8*\index)(%rbx),%rax
    jne 9f
.endm
    check uadd,0
    check usub,1
    check umul,2
    check sadd,3
    check ssub,4
    check smul,5
    check sneg,6
    check sabs,7
    check ucmp,8
    check scmp,9
    check udivmod,10
    check sdivmod,11
    check ugcd,12
    check uisqrt,13
    check uand,14
    check uor,15
    check uxor,16
    check unot,17
    check ushiftl,18
    check ushiftr,19
    check sshiftr,20
    check upopcount,21
    check uclz,22
    check uctz,23
    check urotl,24
    check urotr,25
    check umin,26
    check umax,27
    check smin,28
    check smax,29
    addq $244,%rbx
    decl %esi
    jmp 1b
8:  call test_provider
    jmp 10f
9:  movl $99,%eax
10: addq $40,%rsp
    popq %rsi
    popq %rbx
    ret
.size cao_pfn,.-cao_pfn
