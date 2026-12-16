// SPDX-License-Identifier: MIT
// Review reference; only the .cao input is used for SDK reconstruction.
.intel_syntax noprefix
.text
.global _start
# COW2 supplies only eligible imported-package rows. The static-object
# key and object digest come from the same bounded, original lock bytes.
_start:
    cld
    cmp qword ptr [rsp],2
    jne fail
    mov rdi,[rsp+16]
    cmp byte ptr [rdi],47
    jne fail
    sub rsp,8192
    mov r15,rsp
    mov esi,0xa0800
    xor edx,edx
    mov eax,2
    syscall
    test eax,eax
    js fail
    mov edi,eax
    mov r14d,eax
    lea rsi,[r15+5900]
    mov eax,5
    syscall
    test eax,eax
    jne fail
    mov eax,[r15+5924]
    and eax,0xf000
    cmp eax,0x8000
    jne fail
    lea rsi,[r15+5500]
    mov edx,249
    call read_bounded
    mov r13d,eax
    mov edi,r14d
    mov eax,3
    syscall
    test eax,eax
    jne fail
    cmp r13d,154
    jb fail
    lea rdi,[r15+5500]
    lea rsi,[rip+prefix]
    mov ecx,20
    repe cmpsb
    jne fail
    lea r12,[r15+5500+r13]
    mov rsi,rdi
    lea rdi,[r15+6200]
    mov ecx,63
    call field
    lea rdi,[r15+6264]
    mov ecx,31
    call field
    lea rax,[rsi+130]
    cmp rax,r12
    jne fail
    lea rdi,[r15+6296]
    call hex64
    cmp byte ptr [rsi],9
    jne fail
    inc rsi
    lea rdi,[r15+6360]
    call hex64
    cmp byte ptr [rsi],10
    jne fail

    lea rsi,[r15+6200]
    lea rdi,[rip+reserved_unified]
    mov ecx,12
    repe cmpsb
    je fail
    lea rsi,[r15+6200]
    lea rdi,[rip+reserved_lab]
    mov ecx,8
    repe cmpsb
    je fail

    xor edi,edi
    mov rsi,r15
    mov edx,5162
    call read_bounded
    cmp eax,170
    jb fail
    cmp dword ptr [r15],0x32574f43 # COW2
    jne fail
    mov r12d,[r15+4]
    test r12d,r12d
    jz fail
    cmp r12d,32
    ja fail
    imul edx,r12d,161
    add edx,9
    cmp eax,edx
    jne fail
    cmp byte ptr [r15+rax-1],0xa7
    jne fail
    lea rbx,[r15+8]
    xor r13d,r13d
    mov ebp,-1
.row:
    movzx eax,byte ptr [rbx]
    test eax,0xf0
    jnz fail
    cmp eax,1                  # only imported, unreserved, native, unused
    jne .next
    lea rsi,[r15+6200]
    lea rdi,[rbx+1]
    mov ecx,20
    repe cmpsq
    jne .next
    cmp ebp,-1
    jne fail
    mov ebp,r13d
.next:
    add rbx,161
    inc r13d
    cmp r13d,r12d
    jb .row
    cmp ebp,-1
    je fail
    mov eax,ebp
    mov byte ptr [r15],al
    lea rsi,[r15+6360]
    lea rdi,[r15+1]
    mov ecx,64
    rep movsb
    mov byte ptr [r15+65],0xa8
    mov edi,1
    mov rsi,r15
    mov edx,66
    call write_all
    xor edi,edi
    jmp exit_now
# One nonempty printable TAB-terminated identity field, safely padded.
field:
    xor r8d,r8d
.field_byte:
    cmp rsi,r12
    jae fail
    lodsb
    cmp al,9
    je .field_end
    cmp al,33
    jb fail
    cmp al,126
    ja fail
    cmp r8d,ecx
    jae fail
    stosb
    inc r8d
    jmp .field_byte
.field_end:
    test r8d,r8d
    jz fail
    sub ecx,r8d
    inc ecx
    xor eax,eax
    rep stosb
    ret

hex64:
    mov ecx,64
.hex_byte:
    lodsb
    cmp al,48
    jb fail
    cmp al,57
    jbe .hex_ok
    cmp al,97
    jb fail
    cmp al,102
    ja fail
.hex_ok:
    stosb
    loop .hex_byte
    ret
prefix: .ascii "CAO-STATIC-OBJECT\t1\t"
reserved_unified: .asciz "cao-unified"
reserved_lab: .asciz "cao-lab"
fail:
    lea rsi,[rip+fail_msg]
    mov edx,fail_end-fail_msg
    mov edi,2
    mov eax,1
    syscall
    mov edi,1
exit_now:
    mov eax,60
    syscall
fail_msg: .ascii "cao-provider-owner: invalid or ambiguous object lock owner\n"
fail_end:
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
