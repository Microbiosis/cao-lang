// SPDX-License-Identifier: MIT
// Provider entry runs the shared typed conformance records independently
// of the built-in number/pipe invocation in the ordinary Cao test app.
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
    sub rsp,160
    movzx r12d,word ptr [rdx+1]
    mov r13,r8
    mov r14,r9
    lea rbx,[rip+test_vectors]
loop:
    cmp dword ptr [rbx],-1
    je done
    mov rdi,rsp
    mov ecx,131
    mov al,0xa5
    rep stosb
    mov edi,dword ptr [rbx]
    lea rsi,[rbx+20]
    mov edx,dword ptr [rbx+8]
    mov rcx,rsp
    mov r8d,dword ptr [rbx+4]
    call cao_number_linalg
    cmp eax,dword ptr [rbx+12]
    jne fail
    shr rax,32
    cmp eax,dword ptr [rbx+16]
    jne fail
    mov r15d,eax
    mov eax,dword ptr [rbx+8]
    lea rsi,[rbx+rax+20]
    mov rdi,rsp
    test r15d,r15d
    jz skip_compare
    mov ecx,r15d
    repe cmpsb
    jne fail
skip_compare:
    mov ecx,131
    sub ecx,r15d
    jz next
    mov al,0xa5
    repe scasb
    jne fail
next:
    mov rbx,rsi
    jmp loop
done:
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
fail:
    // Exit the dedicated test process rather than let a bad oracle look OK.
    mov edi,99
    mov eax,60
    syscall
    ud2
.section .note.GNU-stack,"",@progbits
