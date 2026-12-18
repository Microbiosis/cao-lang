// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.global _start
.text
_start:
    cmp qword ptr [rsp],3
    jne .bad
    mov rsi,[rsp+16]
    lea rdi,[rip+image+0x221]
    call name
    mov rsi,[rsp+24]
    lea rdi,[rip+image+0x261]
    call name
    lea rsi,[rip+image]
    mov edx,image_end-image
.write:
    mov eax,1
    mov edi,1
    syscall
    cmp rax,-4
    je .write
    test rax,rax
    jle .bad
    add rsi,rax
    sub rdx,rax
    jne .write
    xor edi,edi
    jmp .done
.bad:
    mov edi,1
.done:
    mov eax,60
    syscall

// Strict ASCII, max 63 bytes; first byte alphanumeric or underscore.
name:
    mov ecx,63
.next:
    lodsb
    test al,al
    jz .end
    cmp al,'0'
    jb .other
    cmp al,'9'
    jbe .save
    cmp al,'A'
    jb .other
    cmp al,'Z'
    jbe .save
    cmp al,'a'
    jb .other
    cmp al,'z'
    jbe .save
.other:
    cmp al,'_'
    je .save
    cmp ecx,63
    je .bad
    cmp al,'.'
    je .save
    cmp al,'-'
    jne .bad
.save:
    test ecx,ecx
    jz .bad
    stosb
    dec ecx
    jmp .next
.end:
    cmp ecx,63
    je .bad
    ret
.data
image:
    .incbin "layout.bin"
image_end:
.section .note.GNU-stack,"",@progbits
