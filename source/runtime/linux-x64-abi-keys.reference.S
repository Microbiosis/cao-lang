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
    jne uniqueness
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
# u ROWS [ROWS]. Each input is a nonempty list of fixed 72 byte rows
# from the native extractor followed by exactly A8. Merge at most 512.
uniqueness:
    mov r12,rsp
    mov eax,[r12]
    cmp eax,3
    jb fail
    cmp eax,4
    ja fail
    mov rdi,[r12+16]
    cmp word ptr [rdi],0x0075
    jne fail
    xor edi,edi
    mov esi,0x15000
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r15,rax
    mov r14,r15                  # end of collected rows
    mov rdi,[r12+24]
    call add_key_file
    cmp qword ptr [r12],4
    jne .check
    mov rdi,[r12+32]
    call add_key_file
.check:
    mov r12,r15
.outer_key:
    cmp r12,r14
    je .good
    lea r13,[r12+WIDTH]
.inner_key:
    cmp r13,r14
    je .next_key
    mov rax,[r12]
    cmp rax,[r13]
    je fail
    movzx ecx,byte ptr [r12+8]
    cmp cl,[r13+8]
    jne .different
    lea rsi,[r12+9]
    lea rdi,[r13+9]
    repe cmpsb
    je fail
.different:
    add r13,WIDTH
    jmp .inner_key
.next_key:
    add r12,WIDTH
    jmp .outer_key
.good:
    xor edi,edi
    jmp done

add_key_file:
    mov esi,0xa0800              # bounded read, no symlink traversal at final component
    xor edx,edx
    mov eax,2
    syscall
    test rax,rax
    js fail
    mov ebx,eax
    mov edi,ebx
    lea rsi,[r15+0x12000]
    mov eax,5
    syscall
    test eax,eax
    jnz fail
    mov eax,[r15+0x12000+24]
    and eax,0xf000
    cmp eax,0x8000
    jne fail
    lea rbp,[r15+0x9000]
    xor r13d,r13d
.copy_keys:
    mov edi,ebx
    lea rsi,[rbp+r13]
    mov edx,36866
    sub rdx,r13
    jbe fail
    xor eax,eax
    syscall
    cmp rax,-4
    je .copy_keys
    test rax,rax
    js fail
    jz .keys_done
    add r13,rax
    jmp .copy_keys
.keys_done:
    mov edi,ebx
    mov eax,3
    syscall
    cmp r13,73
    jb fail
    cmp r13,36865
    ja fail
    dec r13
    cmp byte ptr [rbp+r13],0xa8
    jne fail
    mov rax,r13
    xor edx,edx
    mov ecx,WIDTH
    div rcx
    test rdx,rdx
    jnz fail
    lea rax,[r14+r13]
    lea rcx,[r15+36864]
    cmp rax,rcx
    ja fail
    lea r10,[rbp+r13]
.key_row:
    mov r11,rbp
    lea rcx,[rbp+8]
.route_word:
    movzx eax,byte ptr [r11]
    sub eax,1
    cmp eax,15
    ja fail
    inc r11
    cmp r11,rcx
    jb .route_word
    movzx ecx,byte ptr [rbp+8]
    cmp ecx,1
    jb fail
    cmp ecx,63
    ja fail
    lea r11,[rbp+9]
.name_chars:
    cmp byte ptr [r11],0
    je fail
    inc r11
    dec ecx
    jnz .name_chars
    lea rcx,[rbp+WIDTH]
.padding:
    cmp r11,rcx
    jae .append
    cmp byte ptr [r11],0
    jne fail
    inc r11
    jmp .padding
.append:
    mov rsi,rbp
    mov rdi,r14
    mov ecx,WIDTH
    rep movsb
    mov r14,rdi
    add rbp,WIDTH
    cmp rbp,r10
    jb .key_row
    ret

fail:
    mov edi,1
done:
    mov eax,60
    syscall
