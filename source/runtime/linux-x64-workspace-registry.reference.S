// SPDX-License-Identifier: MIT
// Development reference. Runtime reconstruction uses the checked-in Cao emitter.
.intel_syntax noprefix
.global _start
.text
_start:
    lea r12,[rip+input]
    xor ebx,ebx
read_more:
    xor eax,eax
    xor edi,edi
    lea rsi,[r12+rbx]
    mov edx,65537
    sub edx,ebx
    jz bad
    syscall
    cmp rax,-4
    je read_more
    test rax,rax
    js bad
    jz parse
    add ebx,eax
    jmp read_more
parse:
    cmp ebx,5
    jb bad
    cmp dword ptr [r12],0x31434143 // CAC1
    je constraints
    cmp ebx,15
    jb bad
    mov rsi,r12
    lea rdi,[rip+header]
    mov ecx,15
    repe cmpsb
    jne bad
    lea r13,[r12+rbx]
    lea rdi,[rip+output]
    xor r14d,r14d
row:
    cmp rsi,r13
    je done
    inc r14d
    cmp r14d,128
    ja bad
    lea rax,[rsi+8]
    cmp rax,r13
    jae bad
    mov rax,0x096567616b636170
    cmp [rsi],rax
    jne bad
    add rsi,8
    mov eax,r14d
    dec eax
    imul eax,24
    lea r12,[rip+row_table]
    add r12,rax
    mov r15d,3
field:
    mov eax,3
    sub eax,r15d
    mov [r12+rax*8],rdi
    xor r8d,r8d
.field_byte:
    cmp rsi,r13
    jae bad
    lodsb
    mov dl,9
    cmp r15d,1
    jne delimiter
    mov dl,10
delimiter:
    cmp al,dl
    je end_field
    cmp al,33
    jb bad
    cmp al,126
    ja bad
    inc r8d
    mov ecx,64
    cmp r15d,1
    jne field_limit
    mov ecx,192
field_limit:
    cmp r8d,ecx
    ja bad
    stosb
    jmp .field_byte
end_field:
    test r8d,r8d
    jz bad
    xor eax,eax
    stosb
    dec r15d
    jnz field
    push rsi
    push rdi
    mov rsi,[r12]
    xor edx,edx
.name_length:
    cmp byte ptr [rsi+rdx],0
    je .check_name
    inc edx
    jmp .name_length
.check_name:
    call component
    jc bad
    mov rsi,[r12+16]
.path_piece:
    xor edx,edx
.path_length:
    mov al,[rsi+rdx]
    test al,al
    jz .check_piece
    cmp al,47
    je .check_piece
    inc edx
    jmp .path_length
.check_piece:
    call component
    jc bad
    cmp byte ptr [rsi+rdx],0
    je .dedup_start
    lea rsi,[rsi+rdx+1]
    jmp .path_piece
.dedup_start:
    lea rbx,[rip+row_table]
.dedup:
    cmp rbx,r12
    je .valid_row
    mov rsi,[rbx+16]
    mov rdi,[r12+16]
    call same_text
    jz bad
    mov rsi,[rbx]
    mov rdi,[r12]
    call same_text
    jnz .next_previous
    mov rsi,[rbx+8]
    mov rdi,[r12+8]
    call same_text
    jz bad
.next_previous:
    add rbx,24
    jmp .dedup
.valid_row:
    pop rdi
    mov rsi,[r12+8]
    call semver
    pop rsi
    jmp row

// Append a 26-byte typed version: 3 little-endian u64 and two raw suffix offsets.
semver:
    mov rbx,rsi
    call .core_number
    cmp byte ptr [rsi],46
    jne bad
    inc rsi
    call .core_number
    cmp byte ptr [rsi],46
    jne bad
    inc rsi
    call .core_number
    mov word ptr [rdi],0
    cmp byte ptr [rsi],45
    jne .maybe_build
    inc rsi
    mov rax,rsi
    sub rax,rbx
    mov [rdi],al
    mov r9d,1
    call .suffix
.maybe_build:
    cmp byte ptr [rsi],43
    jne .end_version
    inc rsi
    mov rax,rsi
    sub rax,rbx
    mov [rdi+1],al
    xor r9d,r9d
    call .suffix
.end_version:
    cmp byte ptr [rsi],0
    jne bad
    add rdi,2
    ret

.core_number:
    xor eax,eax
    movzx ecx,byte ptr [rsi]
    sub ecx,48
    cmp ecx,9
    ja bad
    test ecx,ecx
    jne .digit
    inc rsi
    movzx ecx,byte ptr [rsi]
    sub ecx,48
    cmp ecx,9
    jbe bad
    stosq
    ret
.digit:
    mov r10d,10
    mul r10
    jc bad
    add rax,rcx
    jc bad
    inc rsi
    movzx ecx,byte ptr [rsi]
    sub ecx,48
    cmp ecx,9
    jbe .digit
    stosq
    ret

// SemVer dot-separated identifiers. Numeric prefixes may have leading
// zeros in build metadata, but not in entirely numeric prerelease IDs.
.suffix:
.segment:
    mov r11,rsi
    xor r8d,r8d
.char_next:
    movzx eax,byte ptr [rsi]
    cmp al,46
    je .close_segment
    test al,al
    jz .close_segment
    cmp al,43
    je .close_segment
    sub al,48
    cmp al,9
    jbe .suffix_byte
    add al,48
    cmp al,45
    je .not_numeric
    or al,32
    sub al,97
    cmp al,25
    ja bad
.not_numeric:
    mov r8d,1
.suffix_byte:
    inc rsi
    jmp .char_next
.close_segment:
    cmp rsi,r11
    je bad
    test r9d,r9d
    jz .segment_end
    test r8d,r8d
    jnz .segment_end
    cmp byte ptr [r11],48
    jne .segment_end
    lea rax,[r11+1]
    cmp rsi,rax
    jne bad
.segment_end:
    cmp byte ptr [rsi],46
    jne .end_suffix
    inc rsi
    jmp .segment
.end_suffix:
    ret

// Nonempty lowercase ASCII component with reserved DOS names rejected.
component:
    lea eax,[rdx-1]
    cmp eax,63
    ja .invalid_component
    mov al,[rsi]
    sub al,97
    cmp al,25
    ja .invalid_component
    mov ecx,1
.check_char:
    cmp ecx,edx
    je .check_reserved
    mov al,[rsi+rcx]
    cmp al,45
    je .next_char
    sub al,48
    cmp al,9
    jbe .next_char
    sub al,49
    cmp al,25
    ja .invalid_component
.next_char:
    inc ecx
    jmp .check_char
.check_reserved:
    cmp edx,3
    je .three
    cmp edx,4
    jne .valid_component
    mov al,[rsi+3]
    sub al,48
    cmp al,9
    ja .valid_component
    mov eax,[rsi]
    and eax,0xffffff
    cmp eax,0x6d6f63 // com
    je .invalid_component
    cmp eax,0x74706c // lpt
    je .invalid_component
    jmp .valid_component
.three:
    mov eax,[rsi]
    and eax,0xffffff
    cmp eax,0x6e6f63 // con
    je .invalid_component
    cmp eax,0x6e7270 // prn
    je .invalid_component
    cmp eax,0x787561 // aux
    je .invalid_component
    cmp eax,0x6c756e // nul
    je .invalid_component
.valid_component:
    clc
    ret
.invalid_component:
    stc
    ret
same_text:
    mov al,[rsi]
    cmp al,[rdi]
    jne .text_end
    inc rsi
    inc rdi
    test al,al
    jnz same_text
.text_end:
    ret
constraints:
    cmp byte ptr [r12+4],10
    jne bad
    lea r13,[r12+rbx]
    lea rsi,[r12+5]
    lea r12,[rip+constraint_text]
    lea rdi,[rip+output]
    xor r14d,r14d
.constraint_loop:
    cmp rsi,r13
    je .constraint_done
    inc r14d
    cmp r14d,128
    ja bad
    xor r15d,r15d
    cmp byte ptr [rsi],94 // caret
    jne .check_tilde
    mov r15d,1
    inc rsi
    jmp .copy_start
.check_tilde:
    cmp byte ptr [rsi],126
    jne .copy_start
    mov r15d,2
    inc rsi
.copy_start:
    xor ecx,ecx
.copy_version:
    cmp rsi,r13
    jae bad
    lodsb
    cmp al,10
    je .constraint_row
    cmp al,33
    jb bad
    cmp al,126
    ja bad
    cmp ecx,64
    jae bad
    mov [r12+rcx],al
    inc ecx
    jmp .copy_version
.constraint_row:
    mov byte ptr [r12+rcx],0
    mov eax,r15d
    stosb
    push rsi
    mov rsi,r12
    call semver
    pop rsi
    test r15d,r15d
    jz .constraint_loop
    cmp word ptr [rdi-2],0
    jne bad
    jmp .constraint_loop
.constraint_done:
    mov al,0xaa
    jmp write_receipt
done:
    mov al,0xa9
write_receipt:
    stosb
    lea rsi,[rip+output]
    mov rdx,rdi
    sub rdx,rsi
    mov edi,1
write_more:
    mov eax,1
    syscall
    cmp rax,-4
    je write_more
    test rax,rax
    jle bad
    add rsi,rax
    sub rdx,rax
    jnz write_more
    xor edi,edi
    jmp exit
bad:
    mov edi,1
exit:
    mov eax,60
    syscall
.section .rodata
header: .ascii "CAO-REGISTRY\t1\n"
.bss
input: .skip 65537
output: .skip 68865
.balign 8
row_table: .skip 3072
constraint_text: .skip 65
.section .note.GNU-stack,"",@progbits
