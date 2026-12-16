// SPDX-License-Identifier: MIT
// Instruction-level review only; runtime executable emitted from .cao input.
.intel_syntax noprefix
.text
.global _start
.equ INPUT,4096
.equ CAP,0x210000
.equ SECS,0
.equ ENAME,8
.equ REST,16
.equ STRS,24
.equ NSTR,32
.equ NSECS,36
.equ NLEN,40
.equ FOUND,44
.equ ANSWER,48
_start:
    cld
    cmp qword ptr [rsp],1
    jne fail
    xor edi,edi
    mov esi,0x220000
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
    lea rsi,[r15+INPUT]
    mov edx,CAP+1
    call read_bounded
    cmp rax,20
    jb fail
    cmp rax,CAP
    ja fail
    lea rbx,[r15+INPUT]
    cmp dword ptr [rbx],0x33455343 # CSE3
    jne fail
    cmp byte ptr [rbx+rax-1],0xa7
    jne fail
    mov [r15+56],rax             # frame length
    mov r12d,[rbx+4]             # entire raw object length
    cmp r12d,64
    jb fail
    cmp r12d,1048576
    ja fail
    lea rdx,[r12+21]
    cmp rax,rdx
    jb fail
    lea rbp,[rbx+20]             # raw ELF object
    cmp dword ptr [rbp],0x464c457f
    jne fail
    cmp word ptr [rbp+4],0x0102
    jne fail
    cmp dword ptr [rbp+16],0x003e0001
    jne fail
    cmp word ptr [rbp+58],64
    jne fail
    mov r10d,[rbx+12]
    cmp r10d,4
    jb fail
    cmp r10d,256
    ja fail
    cmp r10w,[rbp+60]
    jne fail
    mov rsi,[rbp+40]
    cmp rsi,64
    jb fail
    cmp rsi,r12
    ja fail
    mov eax,r10d
    shl eax,6
    add rax,rsi
    cmp rax,r12
    ja fail
    add rsi,rbp
    cmp dword ptr [rbx+8],0
    jne fail
    xor edi,edi
    mov ecx,1
.scan_symtab:
    mov eax,ecx
    shl eax,6
    cmp dword ptr [rsi+rax+4],2
    jne .scan_next
    test rdi,rdi
    jnz fail
    lea rdi,[rsi+rax]
    mov [r15+ANSWER+4],ecx
.scan_next:
    inc ecx
    cmp ecx,r10d
    jb .scan_symtab
    test rdi,rdi
    jz fail
    cmp qword ptr [rdi+56],24
    jne fail
    mov rax,[rdi+24]
    cmp rax,r12
    ja fail
    mov rcx,r12
    sub rcx,rax
    mov rax,[rdi+32]
    cmp rax,rcx
    ja fail
    xor edx,edx
    mov ecx,24
    div rcx
    test edx,edx
    jnz fail
    cmp eax,2
    jb fail
    cmp eax,43690
    ja fail
    cmp [rdi+44],eax
    ja fail
    mov r9d,eax
    mov eax,[rdi+40]             # sh_link is read here, not by host C
    test eax,eax
    jz fail
    cmp eax,r10d
    jae fail
    shl eax,6
    add rsi,rax
    cmp dword ptr [rsi+4],3
    jne fail
    mov rax,[rsi+24]
    cmp rax,r12
    ja fail
    mov rcx,r12
    sub rcx,rax
    mov r8,[rsi+32]
    test r8,r8
    jz fail
    cmp r8,rcx
    ja fail
    lea r14,[rbp+rax]
    mov [r15+STRS],r14
    cmp byte ptr [r14],0
    jne fail
    cmp byte ptr [r14+r8-1],0
    jne fail
    lea r14,[rbp+r12]            # name follows entire raw object
    mov rax,[r15+56]
    mov r11d,[rbx+16]             # entry name bytes (not NUL terminated)
    test r11d,r11d
    jz fail
    cmp r11d,1024
    ja fail
    mov [r15+NSTR],r8d
    mov [r15+NSECS],r10d
    mov [r15+NLEN],r11d
    mov [r15+REST],r9d
    imul r12d,r10d,12
    imul r13d,r9d,23
    mov rdx,r14
    sub rdx,rbx
    lea rdx,[rdx+r11+1]
    add rdx,r12
    add rdx,r13
    cmp rax,rdx
    jne fail
    mov [r15+ENAME],r14
    mov rdi,r14
    mov ecx,r11d
    xor eax,eax
    repne scasb
    je fail
    lea r14,[r14+r11]
    mov [r15+SECS],r14
    # Every normalized section fits in the same 1 MiB image.
    xor ecx,ecx
.check_section:
    mov eax,[r14]
    mov edx,[r14+4]
    mov esi,[r14+8]
    test esi,esi
    jnz .mapped_section
    or eax,edx
    jnz fail
    jmp .next_section
.mapped_section:
    test ecx,ecx
    jz fail
    lea edi,[rsi-1]
    cmp edi,2
    jae fail
    test eax,eax
    jz fail
    add rax,rdx
    cmp rax,1048544
    ja fail
.next_section:
    add r14,12
    inc ecx
    cmp ecx,[r15+NSECS]
    jb .check_section
    mov rbx,r14                  # first symbol
    mov rax,[rbx]
    or rax,[rbx+8]
    or rax,[rbx+15]
    jnz fail
    add rbx,23
    dec dword ptr [r15+REST]
.symbol:
    movzx r8d,word ptr [rbx]
    test r8d,r8d
    jz fail
    movzx r9d,byte ptr [rbx+3]
    cmp r9d,3
    ja fail
    mov r10d,[rbx+4]
    and r10d,0xffffff
    cmp r10d,[r15+NSTR]
    jae fail
    mov r12,[rbx+7]
    mov r13,[rbx+15]
    xor r14d,r14d
    cmp r8d,[r15+NSECS]
    jb .section
    cmp r8d,0xfff1
    jne fail
    jmp .name
.section:
    imul eax,r8d,12
    mov r14,[r15+SECS]
    add r14,rax
    cmp dword ptr [r14+8],0
    je .name
    mov eax,[r14]
    cmp r12,rax
    ja fail
    sub rax,r12
    cmp r13,rax
    ja fail
.name:
    mov eax,[r15+NSTR]
    sub eax,r10d
    mov ecx,[r15+NLEN]
    cmp eax,ecx
    jbe .next_symbol
    mov rsi,[r15+STRS]
    add rsi,r10
    cmp byte ptr [rsi+rcx],0
    jne .next_symbol
    mov rdi,[r15+ENAME]
    repe cmpsb
    jne .next_symbol
    cmp dword ptr [r15+FOUND],0
    jne fail
    test r14,r14
    jz fail
    cmp dword ptr [r14+8],2
    jne fail
    cmp byte ptr [rbx+2],0x12
    jne fail
    test r9d,r9d
    jnz fail
    test r13,r13
    jz fail
    mov eax,[r14+4]
    add eax,r12d
    mov [r15+ANSWER],eax
    mov byte ptr [r15+ANSWER+8],0xa8
    inc dword ptr [r15+FOUND]
.next_symbol:
    add rbx,23
    dec dword ptr [r15+REST]
    jnz .symbol
    cmp dword ptr [r15+FOUND],1
    jne fail
    mov edi,1
    lea rsi,[r15+ANSWER]
    mov edx,9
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
fail_msg: .ascii "cao-provider-entry: invalid ELF symbols or missing/duplicate entry\n"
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
