// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.global _start
.equ CAP,786435
.equ OUT,0xd0000
_start:
    cld
    cmp qword ptr [rsp],1
    jne fail
    xor edi,edi
    mov esi,0x1a0000
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r15,rax
    xor edi,edi
    mov rsi,r15
    mov edx,CAP+1
    call read_bounded
    cmp rax,2
    jb fail
    cmp rax,CAP
    ja fail
    cmp byte ptr [r15],0xa6
    jne fail
    lea r12,[r15+1]
    lea r13,[r15+rax]
    lea rdi,[r15+OUT]
    mov al,0xc9
    stosb
    xor ebp,ebp               # open word
    xor ebx,ebx               # tokens on current row
.token:
    cmp r12,r13
    jae fail
    mov al,[r12]
    inc r12
    cmp al,0xb0
    je .byte
    cmp al,0xb1
    je .word
    cmp al,0xb2
    je .row
    cmp al,0xa8
    jne fail
    cmp r12,r13
    jne fail
    or ebp,ebx
    jnz fail
    stosb
    lea rsi,[r15+OUT]
    mov rdx,rdi
    sub rdx,rsi
    mov edi,1
    call write_all
    xor edi,edi
    jmp exit_now
.byte:
    cmp r12,r13
    jae fail
    mov al,[r12]
    inc r12
    test al,al
    jz fail
    cmp al,0xff
    je fail
    stosb
    mov ebp,1
    jmp .token
.word:
    test ebp,ebp
    jz fail
    xor ebp,ebp
    inc ebx
    cmp ebx,48
    ja fail
    xor eax,eax
    stosb
    jmp .token
.row:
    test ebp,ebp
    jnz fail
    xor ebx,ebx
    xor eax,eax
    stosb
    jmp .token
fail:
    mov edi,1
exit_now:
    mov eax,60
    syscall
read_bounded:
    mov r8,rsi
    mov r9,rdx
.rb:
    test rdx,rdx
    jz fail
    xor eax,eax
    syscall
    cmp rax,-4
    je .rb
    test rax,rax
    js fail
    jz .rdone
    add rsi,rax
    sub rdx,rax
    jmp .rb
.rdone:
    mov rax,r9
    sub rax,rdx
    ret
write_all:
    test rdx,rdx
    jz .wdone
    mov eax,1
    syscall
    cmp rax,-4
    je write_all
    test rax,rax
    jle fail
    add rsi,rax
    sub rdx,rax
    jmp write_all
.wdone:
    ret
