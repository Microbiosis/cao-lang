// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.global _start
.equ CAP,0x102000
.equ OUT,0x110000
.equ QLEFT,0x100100
.equ NC,0x100104
.equ CP,0x100108
_start:
    cld
    cmp qword ptr [rsp],1
    jne fail
    xor edi,edi
    mov esi,0x2300000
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
    cmp rax,9
    jb fail
    cmp rax,CAP
    ja fail
    cmp byte ptr [r15+rax-1],0xa7
    jne fail
    cmp dword ptr [r15],0x31515443 # CTQ1
    je type_query
    cmp dword ptr [r15],0x31504943 # CIP1
    je image
    cmp dword ptr [r15],0x31515143 # CQQ1
    jne fail
    movzx r8d,word ptr [r15+4]
    movzx r9d,word ptr [r15+6]
    test r8d,r8d
    jz fail
    cmp r8d,512
    ja fail
    test r9d,r9d
    jz fail
    cmp r9d,512
    ja fail
    lea ecx,[r8+r9]
    imul ecx,100
    add ecx,9
    cmp rax,rcx
    jne fail
    mov [r15+QLEFT],r8d
    mov [r15+NC],r9d
    imul ecx,r8d,100
    lea rax,[r15+rcx+8]
    mov [r15+CP],rax
    lea rbx,[r15+8]
    lea rdi,[r15+OUT]
    mov al,0xa6
    stosb
.query:
    movzx r13d,byte ptr [rbx]
    cmp r13d,63
    ja .long_key
    jmp .key_width
.long_key:
    cmp dword ptr [r15+QLEFT],32
    ja fail
    cmp dword ptr [r15+NC],32
    ja fail
    cmp byte ptr [rbx+1],0
    je fail
.key_width:
    test r13d,r13d
    jz fail
    cmp r13d,95
    ja fail
    movzx eax,byte ptr [rbx+1]
    cmp eax,r13d
    jae fail
    mov al,0xb0
    stosb
    mov r12,[r15+CP]
    xor r14d,r14d
.candidate:
    cmp byte ptr [r12+2],0
    je .next
    mov ax,[r12]
    cmp ax,[rbx]
    jne .next
    mov al,0xb2
    stosb
    mov eax,r14d
    stosw
    mov eax,r13d
    stosb
    xor ecx,ecx
.zip:
    mov al,[rbx+3+rcx]
    stosb
    mov al,[r12+3+rcx]
    stosb
    inc ecx
    cmp ecx,r13d
    jb .zip
.next:
    add r12,100
    inc r14d
    cmp r14d,[r15+NC]
    jb .candidate
    mov al,0xb1
    stosb
    add rbx,100
    dec dword ptr [r15+QLEFT]
    jnz .query
    mov ax,0xa8a7
    stosw
    lea rsi,[r15+OUT]
    mov rdx,rdi
    sub rdx,rsi
    jmp emit
type_query:
    movzx ebp,word ptr [r15+4]
    test ebp,ebp
    jz fail
    cmp ebp,512
    ja fail
    lea r14,[r15+rax-1]
    lea rbx,[r15+6]
    lea rdi,[r15+OUT]
    mov al,0xa6
    stosb
.type_row:
    lea rax,[rbx+3]
    cmp rax,r14
    ja fail
    movzx r12d,byte ptr [rbx]
    cmp r12d,32
    ja fail
    movzx r9d,byte ptr [rbx+1] # result kind
    cmp r9d,6
    ja fail
    movzx r13d,byte ptr [rbx+2]
    test r13d,r13d
    jz fail
    cmp r13d,33
    ja fail
    lea r11,[rbx+3]
    lea rbx,[r11+r12]
    cmp rbx,r14
    ja fail
    mov al,0xb0
    stosb
    mov eax,r12d
    stosb
    mov eax,r9d
    stosb
    cmp r9d,1
    je .result_bytes
    call type_token
    cmp edx,1
    jne fail
    cmp byte ptr [rsi],45
    jne fail
    mov eax,65535
    jmp .put_result
.result_bytes:
    call type_width
.put_result:
    stosw
    xor r10d,r10d
.type_arg:
    cmp r10d,r12d
    jae .type_end
    movzx eax,byte ptr [r11+r10]
    test eax,eax
    jz fail
    cmp eax,2
    je fail
    cmp eax,6
    ja fail
    stosb
    cmp eax,1
    je .arg_bytes
    mov eax,65535
    jmp .put_arg
.arg_bytes:
    call type_width
.put_arg:
    stosw
    inc r10d
    jmp .type_arg
.type_end:
    test r13d,r13d
    jnz fail
    mov al,0xb1
    stosb
    dec ebp
    jnz .type_row
    cmp rbx,r14
    jne fail
    mov ax,0xa8a7
    stosw
    lea rsi,[r15+OUT]
    mov rdx,rdi
    sub rdx,rsi
    jmp emit
type_width:
    call type_token
    xor eax,eax
.width_digit:
    movzx ecx,byte ptr [rsi]
    inc rsi
    sub ecx,48
    cmp ecx,9
    ja fail
    imul eax,eax,10
    add eax,ecx
    cmp eax,16384
    ja fail
    dec edx
    jnz .width_digit
    ret
type_token:
    test r13d,r13d
    jz fail
    dec r13d
    lea rsi,[rbx+4]
    cmp rsi,r14
    ja fail
    mov edx,[rbx]
    test edx,edx
    jz fail
    lea rbx,[rsi+rdx]
    cmp rbx,r14
    ja fail
    ret
image:
    cmp rax,21
    jb fail
    mov r8d,[r15+4]             # code length
    mov r9d,[r15+8]             # provider span
    mov r10d,[r15+12]           # entry
    movzx r12d,word ptr [r15+16]
    movzx r13d,byte ptr [r15+18]
    movzx r14d,byte ptr [r15+19]
    cmp r8d,13
    jb fail
    cmp r8d,1048576
    ja fail
    cmp r9d,1048576
    ja fail
    test r12d,r12d
    jz fail
    cmp r12d,512
    ja fail
    test r13d,r13d
    jz fail
    cmp r13d,32
    ja fail
    test r9d,r9d
    jz .no_provider
    cmp r10d,r9d
    jae fail
    cmp r14d,r13d
    jae fail
    mov ecx,15
    jmp .budget
.no_provider:
    test r10d,r10d
    jnz fail
    cmp r14d,255
    jne fail
    xor ecx,ecx
.budget:
    imul edx,r12d,202
    imul esi,r13d,108
    add edx,esi
    add edx,ecx
    lea edx,[rdx+r8+32]
    add edx,r9d
    cmp edx,1048576
    ja fail
    lea ecx,[r12+r12*4+20]
    lea rdx,[rcx+r8+1]
    add rdx,r9
    cmp rax,rdx
    jne fail
    lea rbx,[r15+20]
    mov ebp,r12d
.route:
    cmp byte ptr [rbx+4],1
    ja fail
    jne .route_ok
    movzx eax,word ptr [rbx]
    movzx edx,word ptr [rbx+2]
    test eax,eax
    jz fail
    cmp eax,11
    ja fail
    cmp eax,2
    je .number2
    test edx,edx
    jz fail
    lea rsi,[rip+highest]
    cmp dl,[rsi+rax]
    ja fail
    cmp edx,255
    ja fail
    jmp .route_ok
.number2:
    cmp edx,64
    jb fail
    cmp edx,69
    jbe .route_ok
    cmp edx,72
    jb fail
    cmp edx,74
    jbe .route_ok
    cmp edx,80
    je .route_ok
    cmp edx,88
    jne fail
.route_ok:
    add rbx,5
    dec ebp
    jnz .route
    lea rdi,[r15+OUT]
    mov rax,0x0031444c424f4143
    stosq
    mov eax,r8d
    stosd
    mov eax,r9d
    stosd
    mov eax,r10d
    stosd
    mov eax,r12d
    stosw
    mov eax,r13d
    stosb
    mov eax,r14d
    stosb
    mov rsi,rbx
    lea ecx,[r8+r9]
    rep movsb
    mov al,0xa8
    stosb
    lea rsi,[r15+OUT]
    mov rdx,rdi
    sub rdx,rsi
emit:
    mov edi,1
    call write_all
    xor edi,edi
    jmp exit_now
highest: .byte 0,36,0,4,1,1,1,1,3,7,7,5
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
