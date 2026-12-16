// SPDX-License-Identifier: MIT
// Review reference; only the .cao input is used for SDK reconstruction.
.intel_syntax noprefix
.text
.global _start
_start:
    cld
    cmp qword ptr [rsp],1
    jne fail
    sub rsp,8192
    mov r15,rsp
    xor edi,edi
    mov rsi,r15
    mov edx,5322
    call read_bounded
    cmp rax,13
    jb fail
    cmp rax,5321
    ja fail
    cmp dword ptr [r15],0x314f5343 # CSO1
    je service
    cmp rax,330
    jb fail
    cmp dword ptr [r15],0x31574f43 # COW1
    jne fail
    mov r12d,[r15+4]
    test r12d,r12d
    jz fail
    cmp r12d,32
    ja fail
    imul edx,r12d,161
    add edx,169
    cmp eax,edx
    jne fail
    cmp byte ptr [r15+rax-1],0xa7
    jne fail
    lea rbx,[r15+168]
    xor r13d,r13d
    mov ebp,-1
.row:
    movzx eax,byte ptr [rbx]
    test eax,0xf0
    jnz fail
    cmp eax,1                  # only imported, unreserved, native, unused
    jne .next
    lea rsi,[r15+8]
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
    mov byte ptr [r15+1],0xa8
    mov edi,1
    mov rsi,r15
    mov edx,2
    call write_all
    xor edi,edi
    jmp exit_now
service:
    cmp byte ptr [r15+rax-1],0xa7
    jne fail
    movzx r8d,word ptr [r15+4]    # package slot count
    test r8d,r8d
    jz fail
    cmp r8d,32
    ja fail
    movzx r9d,word ptr [r15+6]    # route count
    cmp r9d,512
    ja fail
    movzx r10d,word ptr [r15+8]   # chosen owner
    cmp r10d,r8d
    jae fail
    movzx r11d,word ptr [r15+10]  # lab imported
    cmp r11d,1
    ja fail
    lea rdx,[r9*4+13]
    lea rdx,[rdx+r8*2]
    cmp rax,rdx
    jne fail
    lea rbx,[r15+12+r8*2]
    xor ebp,ebp
.service_row:
    test r9d,r9d
    jz .service_check
    movzx eax,word ptr [rbx]
    cmp eax,r8d
    jae fail
    cmp eax,r10d
    jne .service_next
    movzx eax,word ptr [rbx+2]
    cmp eax,11
    jbe fail
    test ebp,ebp
    jz .service_selected
    cmp eax,ebp
    jne fail
.service_selected:
    mov ebp,eax
.service_next:
    add rbx,4
    dec r9d
    jmp .service_row
.service_check:
    test ebp,ebp
    jz fail
    cmp ebp,42
    jne .service_slots
    test r11d,r11d
    jnz fail
.service_slots:
    xor ecx,ecx
.service_slot:
    cmp ecx,r10d
    je .service_skip
    movzx eax,word ptr [r15+12+rcx*2]
    cmp eax,ebp
    je fail
.service_skip:
    inc ecx
    cmp ecx,r8d
    jb .service_slot
    mov eax,ebp
    mov [r15],ax
    mov byte ptr [r15+2],0xa8
    mov edi,1
    mov rsi,r15
    mov edx,3
    call write_all
    xor edi,edi
    jmp exit_now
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
