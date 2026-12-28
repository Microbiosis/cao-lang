// SPDX-License-Identifier: MIT
// Validate every packed result in the shared independent scalar oracle.
.intel_syntax noprefix
.text
.p2align 4
.globl cao_spark_provider
cao_spark_provider:
    cmp di,43
    jne fail
    cmp si,1
    jne fail
    cmp rcx,3
    jne fail
    cmp byte ptr [rdx],2
    jne fail
    push rbp
    mov rbp,rsp
    push rbx
    push r12
    push r13
    push r14
    push r15
    and rsp,-16
    movzx r12d,word ptr [rdx+1]
    mov r13,r8
    mov r14,r9
    lea rbx,[rip+test_vectors_0]
    call check_shard
    lea rbx,[rip+test_vectors_1]
    call check_shard
    lea rbx,[rip+test_vectors_2]
    call check_shard
    lea rbx,[rip+test_vectors_3]
    call check_shard
    lea rbx,[rip+test_vectors_4]
    call check_shard
    call third_party_bias
    add eax,r12d
    cmp eax,65535
    ja overflow
    mov byte ptr [r13],2
    mov word ptr [r13+1],ax
    mov qword ptr [r14],3
    jmp finish
overflow:
    mov r10,[rbp+16]
    mov word ptr [r10],6
finish:
    lea rsp,[rbp-40]
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbx
    pop rbp
    xor eax,eax
    ret
check_shard:
    push r12
    movzx r15d,byte ptr [rbx]
    inc rbx
row:
    mov r12d,dword ptr [rbx]
    add rbx,4
    .macro check method,rem=0
    lea rax,[rip+cao_number_\method]
    mov r11d,\rem
    call check_one
    .endm
    check uadd
    check usub
    check umul
    check sadd
    check ssub
    check smul
    check sneg
    check sabs
    check ucmp
    check scmp
    check udivmod,1
    check sdivmod,1
    check ugcd
    check uisqrt
    check uand
    check uor
    check uxor
    check unot
    check ushiftl
    check ushiftr
    check sshiftr
    check upopcount
    check uclz
    check uctz
    check urotl
    check urotr
    check umin
    check umax
    check smin
    check smax
    dec r15d
    jne row
    pop r12
    ret
check_one:
    sub rsp,8
    mov dword ptr [rsp],r11d
    movzx edi,r12w
    mov esi,r12d
    shr esi,16
    call rax
    movzx ecx,word ptr [rbx]
    movzx edx,byte ptr [rbx+2]
    shl rdx,16
    or rcx,rdx
    cmp dword ptr [rsp],0
    je no_rem
    movzx edx,word ptr [rbx+3]
    shl rdx,32
    or rcx,rdx
    add rbx,2
no_rem:
    cmp rax,rcx
    jne fail
    add rbx,3
    add rsp,8
    ret
fail:
    mov edi,99
    mov eax,60
    syscall
    ud2
.section .note.GNU-stack,"",@progbits
