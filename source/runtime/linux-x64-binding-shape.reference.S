// SPDX-License-Identifier: MIT
// Instruction-level review reference for the Cao executable emitter.
.intel_syntax noprefix
.text
.global _start
.equ CAP,786435
.equ OUT,0xc8000
_start:
    cld
    cmp qword ptr [rsp],1
    jne fail
    xor edi,edi
    mov esi,0x190000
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
    xor eax,eax
    xor edi,edi
    lea rsi,[r15+rbx]
    mov edx,CAP+1
    sub rdx,rbx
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
    cmp ebx,2
    jb fail
    cmp byte ptr [r15],0xc9
    jne fail
    lea r12,[r15+1]
    lea r13,[r15+rbx]
    lea r14,[r15+OUT+1]
    mov byte ptr [r14-1],0xc9
    xor ebp,ebp
    xor r10d,r10d
    xor r11d,r11d
.next:
    cmp r12,r13
    jae fail
    lea rax,[r12+1]
    cmp rax,r13
    je .finish
    cmp byte ptr [r12],0
    je .blank
    mov [r15+OUT+CAP+8],r12
    test ebp,ebp
    jz .magic
    mov rsi,r12
    call get_word
    cmp ecx,6
    jne .bind
    cmp dword ptr [rsi],0x6f706d69
    jne fail
    cmp word ptr [rsi+4],0x7472
    jne fail
    test r11d,r11d
    jnz fail
    inc r10d
    cmp r10d,32
    ja fail
    call name_word
    call get_word
    cmp ecx,31
    ja fail
    xor eax,eax
    xor edx,edx
.ver:
    movzx edi,byte ptr [rsi]
    inc rsi
    cmp edi,46
    je .period
    sub edi,48
    cmp edi,9
    ja fail
    mov eax,1
    jmp .ver_tail
.period:
    test eax,eax
    jz fail
    inc edx
    xor eax,eax
.ver_tail:
    dec ecx
    jnz .ver
    cmp edx,2
    jne fail
    test eax,eax
    jz fail
    jmp .copy
.bind:
    cmp ecx,4
    jne fail
    cmp dword ptr [rsi],0x646e6962
    jne fail
    test r10d,r10d
    jz fail
    inc r11d
    cmp r11d,512
    ja fail
    call name_word
    call get_word
    cmp ecx,1
    jne .result_num
    cmp byte ptr [rsi],45
    je .args
.result_num:
    call width_word
.args:
    xor ebx,ebx
.arg:
    cmp r12,r13
    jae fail
    cmp byte ptr [r12],0
    je .copy
    inc ebx
    cmp ebx,32
    ja fail
    call get_word
    call width_word
    jmp .arg
.magic:
    call get_word
    cmp ecx,15
    jne fail
    lea rdi,[rip+magic]
    repe cmpsb
    jne fail
    call get_word
    cmp ecx,1
    jne fail
    cmp byte ptr [rsi],49
    jne fail
    call get_word
    cmp ecx,64
    jne fail
.hex:
    movzx eax,byte ptr [rsi]
    inc rsi
    sub eax,48
    cmp eax,9
    jbe .hex_next
    sub eax,49
    cmp eax,5
    ja fail
.hex_next:
    dec ecx
    jnz .hex
    inc ebp
.copy:
    cmp r12,r13
    jae fail
    cmp byte ptr [r12],0
    jne fail
    inc r12
    mov rsi,[r15+OUT+CAP+8]
    mov rcx,r12
    sub rcx,rsi
    mov rdi,r14
    rep movsb
    mov r14,rdi
    jmp .next
.blank:
    mov byte ptr [r14],0
    inc r14
    inc r12
    jmp .next
.finish:
    cmp byte ptr [r12],0xa8
    jne fail
    test ebp,ebp
    jz fail
    test r11d,r11d
    jz fail
    mov byte ptr [r14],0xa8
    lea rsi,[r15+OUT]
    lea rdx,[r14+1]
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
    jmp .exit
// read a nonempty NUL-ended word; return address in RSI, length ECX.
get_word:
    mov rsi,r12
    xor ecx,ecx
.word_next:
    cmp r12,r13
    jae fail
    movzx eax,byte ptr [r12]
    inc r12
    test eax,eax
    jz .word_end
    inc ecx
    jmp .word_next
.word_end:
    test ecx,ecx
    jz fail
    ret
name_word:
    call get_word
    cmp ecx,63
    ja fail
    xor edx,edx
.character:
    movzx eax,byte ptr [rsi]
    inc rsi
    cmp eax,45
    je .name_sep
    cmp eax,46
    je .name_sep
    cmp eax,95
    je .name_start
    sub eax,97
    cmp eax,25
    jbe .name_start
    add eax,49
    cmp eax,9
    ja fail
    test edx,edx
    jz fail
.name_start:
    mov edx,1
    jmp .name_next
.name_sep:
    test edx,edx
    jz fail
    xor edx,edx
.name_next:
    dec ecx
    jnz .character
    test edx,edx
    jz fail
    ret
width_word:
    xor edx,edx
.width:
    movzx eax,byte ptr [rsi]
    inc rsi
    sub eax,48
    cmp eax,9
    ja fail
    imul edx,edx,10
    add edx,eax
    cmp edx,16384
    ja fail
    dec ecx
    jnz .width
    ret
fail:
    mov edi,1
.exit:
    mov eax,60
    syscall
magic: .ascii "CAO-SOURCE-BIND"
