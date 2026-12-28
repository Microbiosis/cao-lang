/* SPDX-License-Identifier: MIT */
.intel_syntax noprefix
.text
#ifdef WIN64
.globl cao_pfn
.def cao_pfn; .scl 2; .type 32; .endef
cao_pfn:
    push r12
    push r13
    push r14
    push r15
    push rbx
    sub rsp,32
#else
.globl _start
.type _start,@function
_start:
#endif
    xor r12d,r12d
next_value:
    xor r14d,r14d
next_case:
    xor r13d,r13d
    cmp r14d,0
    je selected
    mov r13d,32767
    cmp r14d,1
    je selected
    mov r13d,32768
    cmp r14d,2
    je selected
    mov r13d,65535
    cmp r14d,3
    je selected
    mov r13d,r12d
    cmp r14d,4
    je selected
    inc r13w
    cmp r14d,5
    je selected
    sub r13w,2
    cmp r14d,6
    je selected
    mov r13d,r12d
    xor r13d,65535
selected:
.macro args
#ifdef WIN64
    mov ecx,r12d
    or ecx,0xa55a0000
    mov edx,r13d
    or edx,0xdead0000
#else
    mov edi,r12d
    or edi,0xa55a0000
    mov esi,r13d
    or esi,0xdead0000
#endif
.endm
.macro check method,kind
    mov r15d,r12d
    mov ebx,r13d
    mov eax,r12d
    mov edx,r13d
.if \kind
    xor eax,32768
    xor edx,32768
.endif
    cmp eax,edx
    jbe 1f
    xchg r15d,ebx
1:
    args
    call cao_number_\method
    cmp rax,r15
    jne fail
.endm
.macro check_max method,kind
    mov r15d,r12d
    mov ebx,r13d
    mov eax,r12d
    mov edx,r13d
.if \kind
    xor eax,32768
    xor edx,32768
.endif
    cmp eax,edx
    jae 1f
    xchg r15d,ebx
1:
    args
    call cao_number_\method
    cmp rax,r15
    jne fail
.endm
    check umin,0
    check_max umax,0
    check smin,1
    check_max smax,1
    inc r14d
    cmp r14d,8
    jb next_case
    inc r12d
    cmp r12d,65536
    jb next_value
    xor eax,eax
    jmp finish
fail:
    mov eax,99
finish:
#ifdef WIN64
    add rsp,32
    pop rbx
    pop r15
    pop r14
    pop r13
    pop r12
    ret
#else
    mov edi,eax
    mov eax,60
    syscall
#endif
