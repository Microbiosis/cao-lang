/* SPDX-License-Identifier: MIT
 * Run variable-length test records against the real Win64 ABI function.
 * Each row: method, cap, input size, expected status, expected size (u32)
 * followed by input and expected output. All unwritten bytes must be A5.
 */
.text
.globl cao_pfn
.def cao_pfn; .scl 2; .type 32; .endef
.def cao_number_linalg; .scl 2; .type 32; .endef
.def test_provider; .scl 2; .type 32; .endef
 cao_pfn:
    pushq %rbx
    pushq %rsi
    pushq %rdi
    pushq %r12
    pushq %r13
    pushq %r14
    subq $184,%rsp
    leaq test_vectors(%rip),%rbx
1:
    cmpl $-1,(%rbx)
    je 8f
    leaq 48(%rsp),%rdi
    movl $131,%ecx
    movb $0xa5,%al
    rep stosb
    movl (%rbx),%ecx
    leaq 20(%rbx),%rdx
    movl 8(%rbx),%r8d
    leaq 48(%rsp),%r9
    movl 4(%rbx),%eax
    movl %eax,32(%rsp)
    call cao_number_linalg
    cmpl 12(%rbx),%eax
    jne 9f
    shrq $32,%rax
    cmpl 16(%rbx),%eax
    jne 9f
    movl 8(%rbx),%r12d
    leaq 20(%rbx,%r12),%rsi
    movl 16(%rbx),%r13d
    leaq 48(%rsp),%rdi
    movl %r13d,%ecx
    repe cmpsb
    jne 9f
    movl $131,%ecx
    subl %r13d,%ecx
    jz 2f
    movb $0xa5,%al
    repe scasb
    jne 9f
2:
    leaq (%rsi),%rbx
    jmp 1b
8:
    call test_provider
    jmp 10f
9:
    movl $99,%eax
10:
    addq $184,%rsp
    popq %r14
    popq %r13
    popq %r12
    popq %rdi
    popq %rsi
    popq %rbx
    ret
