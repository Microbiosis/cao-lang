// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.global _start
.equ CAP,80000
.equ OUT,0x15000
_start:
    cld
    mov r14d,[rsp]
    cmp r14d,1
    je .allocate
    cmp r14d,2
    jne fail
    mov rax,[rsp+16]
    cmp word ptr [rax],0x73
    je .allocate
    cmp word ptr [rax],0x72
    jne fail
    mov r14d,3
.allocate:
    xor edi,edi
    mov esi,0x30000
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
    cmp r14d,3
    jne .size
    cmp rax,10
    jb fail
    dec rax
    cmp byte ptr [r15+rax],0xa8
    jne fail
.size:
    cmp rax,9
    jb fail
    cmp rax,CAP
    ja fail
    cmp dword ptr [r15],0x31524243 # CBR1
    jne fail
    cmp byte ptr [r15+rax-1],0xa7
    jne fail
    movzx r12d,word ptr [r15+4]
    movzx r13d,word ptr [r15+6]
    test r12d,r12d
    jz fail
    cmp r12d,32
    ja fail
    test r13d,r13d
    jz fail
    cmp r13d,512
    ja fail
    imul ecx,r12d,102
    imul edx,r13d,140
    lea edx,[rdx+rcx+9]
    cmp eax,edx
    jne fail
    lea rbx,[r15+8]
    lea rdi,[r15+OUT]
    mov ebp,r12d
.package:
    mov byte ptr [rdi],0xa5
    inc rdi
    lea rsi,[rbx+2]
    movzx ecx,byte ptr [rbx]
    cmp ecx,63
    ja fail
    call string
    lea rsi,[rbx+66]
    movzx ecx,byte ptr [rbx+1]
    cmp ecx,31
    ja fail
    call string
    xor eax,eax
    stosq
    mov eax,[rbx+98]
    stosd
    add rbx,102
    dec ebp
    jnz .package
.binding:
    movzx eax,word ptr [rbx]
    cmp eax,r12d
    jae fail
    imul eax,eax,102
    lea rsi,[r15+rax+8]
    movzx ecx,byte ptr [rsi]
    add rsi,2
    mov byte ptr [rdi],0xa6
    inc rdi
    call string
    movzx ebp,word ptr [rbx+6]
    cmp ebp,32
    ja fail
    cmp word ptr [rbx+2],0
    je fail
    cmp word ptr [rbx+4],0
    je fail
    lea rsi,[rbx+2]
    lea ecx,[rbp*4+10]
    rep movsb
    add rbx,140
    dec r13d
    jnz .binding
    mov ax,0xa8a7
    stosw
    cmp r14d,1
    je .output
    dec rdi
.output:
    lea rsi,[r15+OUT]
    mov rdx,rdi
    sub rdx,rsi
    mov edi,1
    call write_all
    xor edi,edi
    jmp exit_now
string:
    test ecx,ecx
    jz fail
    mov eax,ecx
    stosb
    rep movsb
    ret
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
