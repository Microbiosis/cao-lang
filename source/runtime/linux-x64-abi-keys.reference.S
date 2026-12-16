// SPDX-License-Identifier: MIT
// Instruction reference for linux-x64-abi-keys.cao.
.intel_syntax noprefix
.text
.global _start
.equ CAP, 1068040
.equ OUT, 0x106000
.equ WIDTH, 72
_start:
    cld
    cmp qword ptr [rsp],1
    jne fail
    xor edi,edi
    mov esi,0x110000
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r15,rax
    xor ebx,ebx
.read:
    xor edi,edi
    lea rsi,[r15+rbx]
    mov edx,CAP+1
    sub rdx,rbx
    xor eax,eax
    syscall
    cmp rax,-4
    je .read
    test rax,rax
    js fail
    jz .header
    add rbx,rax
    cmp rbx,CAP
    jbe .read
    jmp fail
.header:
    cmp rbx,16
    jb fail
    cmp dword ptr [r15],0x34424143
    jne fail
    mov eax,[r15+4]
    test eax,eax
    jz fail
    cmp eax,262144
    ja fail
    mov ecx,[r15+8]
    cmp ecx,2
    jb fail
    cmp ecx,786435
    ja fail
    mov edx,[r15+12]
    cmp edx,39
    jb fail
    cmp edx,19457
    ja fail
    lea r13,[r15+rax+16]
    lea r14,[r13+rcx]
    mov rsi,rbx
    mov rbx,r14
    lea r12,[r14+rdx-1]
    lea rcx,[r15+rsi-1]
    cmp r12,rcx
    jne fail
    cmp byte ptr [r12],0xa8
    jne fail
    cmp byte ptr [r13],0xc9
    jne fail
    inc r13
    lea r8,[r15+OUT]
    xor ebp,ebp
    mov r9d,1
.row:
    cmp r13,r14
    jae fail
    lea rax,[r13+1]
    cmp rax,r14
    je .finish
    cmp byte ptr [r13],0
    je .blank
    mov r10,r13
    mov r11d,5
.field:
    mov rdx,r13
.scan:
    cmp r13,r14
    jae fail
    movzx eax,byte ptr [r13]
    inc r13
    test eax,eax
    jnz .scan
    lea rcx,[rdx+1]
    cmp r13,rcx
    je fail
    dec r11d
    jnz .field
    cmp r13,r14
    jae fail
    cmp byte ptr [r13],0
    jne fail
    inc r13
    test r9d,r9d
    jnz .first
    lea rax,[rbx+38]
    cmp rax,r12
    ja fail
    cmp ebp,512
    jae fail
    movzx eax,word ptr [rbx]
    test eax,eax
    jz fail
    shl eax,16
    movzx ecx,word ptr [rbx+2]
    test ecx,ecx
    jz fail
    or eax,ecx
    mov ecx,8
.route:
    mov edx,eax
    and dl,15
    inc dl
    mov byte ptr [r8],dl
    inc r8
    shr eax,4
    dec ecx
    jnz .route
    xor eax,eax
.name:
    mov dl,[r10+rax]
    test dl,dl
    jz .named
    cmp eax,63
    jae fail
    mov byte ptr [r8+rax+1],dl
    inc eax
    jmp .name
.named:
    mov [r8],al
    add r8,64
    add rbx,38
    inc ebp
    jmp .row
.first:
    xor r9d,r9d
    jmp .row
.blank:
    test r9d,r9d
    jnz fail
    inc r13
    jmp .row
.finish:
    cmp byte ptr [r13],0xa8
    jne fail
    cmp rbx,r12
    jne fail
    test ebp,ebp
    jz fail
    mov byte ptr [r8],0xa8
    lea rsi,[r15+OUT]
    lea rdx,[r8+1]
    sub rdx,rsi
.write:
    mov eax,1
    mov edi,1
    syscall
    cmp rax,-4
    je .write
    test rax,rax
    jle fail
    add rsi,rax
    sub rdx,rax
    jnz .write
    xor edi,edi
    jmp done
fail:
    mov edi,1
done:
    mov eax,60
    syscall
