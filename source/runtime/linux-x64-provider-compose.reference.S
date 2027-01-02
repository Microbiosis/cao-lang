// SPDX-License-Identifier: MIT
// Instruction-level review only. Cao source emits this executable.
.intel_syntax noprefix
.text
.global _start
.equ SPOOL_BUF,0x1000
.equ RAW_PTR,16
.equ OUT_PTR,24
.equ MARK_PTR,32
.equ OUT,0x170000
.equ MARK,0x280000
.equ CAP,0x160000
.equ SLOT,1048576
_start:
    cld
    cmp qword ptr [rsp],1
    jne usage
    xor edi,edi
    mov esi,0x11000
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
    call read_alloc
    mov [r15+RAW_PTR],rdx
    mov r11,rdx
    cmp rax,85
    jb fail
    cmp dword ptr [r11],0x324f5043 # CPO2: explicit direct format
    je .version
    cmp dword ptr [r11],0x334f5043 # CPO3: raw ELF + CSM1 offsets
    jne fail
    mov byte ptr [r15+1],1
.version:
    cmp byte ptr [r11+rax-1],0xa7
    jne fail
    mov r12d,[r11+4]
    mov r13d,[r11+8]
    cmp r12d,64
    jb fail
    test r13d,r13d
    jz fail
    cmp r13d,0xffffffdf
    ja fail
    movzx r14d,word ptr [r11+12]
    test r14d,r14d
    jz fail
    cmp r14d,0xff00
    jae fail
    cmp word ptr [r11+14],0
    jne fail
    mov ebp,[r11+16]
    mov ecx,r13d
    shr ecx,2
    cmp ebp,ecx
    ja fail
    imul ecx,r14d,16
    cmp byte ptr [r15+1],0
    je .frame_length
    lea rbx,[r11+20]
    cmp dword ptr [rbx],0x464c457f
    jne fail
    cmp word ptr [rbx+4],0x0102
    jne fail
    cmp dword ptr [rbx+16],0x003e0001
    jne fail
    cmp word ptr [rbx+58],64
    jne fail
    cmp word ptr [rbx+60],r14w
    jne fail
    mov rdx,[rbx+40]
    cmp rdx,64
    jb fail
    cmp rdx,r12
    ja fail
    mov ecx,r14d
    shl ecx,6
    add rcx,rdx
    cmp rcx,r12
    ja fail
    add rbx,rdx
    mov [r15+8],rbx
    lea ecx,[r14*4]
.frame_length:
    lea rdx,[r12+rcx+21]
    lea rdx,[rdx+rbp*8]
    cmp rax,rdx
    jne fail
    lea rbx,[r11+r12+20]
    lea rdi,[r13+1]
    call alloc_exact
    mov [r15+OUT_PTR],rax
    mov rdi,r13
    call alloc_exact
    mov [r15+MARK_PTR],rax
.map:
    test r14d,r14d
    jz .patch
    cmp byte ptr [r15+1],0
    jne .raw_map
    mov r8d,[rbx]
    mov r9d,[rbx+4]
    mov r10d,[rbx+8]
    mov eax,[rbx+12]
    jmp .classify
.raw_map:
    mov rsi,[r15+8]
    add qword ptr [r15+8],64
    mov r9d,[rbx]
    mov rax,[rsi+8]
    mov r10,[rsi+32]
    test al,2
    jz .unmapped_raw
    test r10,r10
    jz .unmapped_raw
    cmp r9d,-1
    je fail
    cmp dword ptr [rsi+4],1
    jne fail
    cmp rax,50
    ja fail
    cmp r10,r12
    ja fail
    mov r8,[rsi+24]
    cmp r8,r12
    ja fail
    jmp .classify
.unmapped_raw:
    cmp r9d,-1
    jne fail
    jmp .next_map
.classify:
    test eax,2
    jz .next_map
    test r10d,r10d
    jz .next_map
    cmp eax,6
    jne .nonexec_flags
    mov byte ptr [r15],1
    jmp .map_flags_ok
.nonexec_flags:
    cmp eax,2
    je .map_flags_ok
    cmp eax,18
    je .map_flags_ok
    cmp eax,50
    jne fail
.map_flags_ok:
    cmp r8d,64
    jb fail
    lea rax,[r8+r10]
    cmp rax,r12
    ja fail
    lea rax,[r9+r10]
    cmp rax,r13
    ja fail
    mov rdi,[r15+MARK_PTR]
    add rdi,r9
    mov ecx,r10d
.mark:
    cmp byte ptr [rdi],0
    jne fail
    mov byte ptr [rdi],1
    inc rdi
    loop .mark
    mov rsi,[r15+RAW_PTR]
    lea rsi,[rsi+r8+20]
    mov rdi,[r15+OUT_PTR]
    add rdi,r9
    mov ecx,r10d
    rep movsb
 .next_map:
    cmp byte ptr [r15+1],0
    jne .move_raw
    add rbx,12
.move_raw:
    add rbx,4
    dec r14d
    jmp .map
.patch:
    cmp byte ptr [r15],1
    jne fail
    test ebp,ebp
    jz .finish
    mov eax,[rbx]
    lea rdx,[rax+4]
    cmp rdx,r13
    ja fail
    mov rdx,[r15+MARK_PTR]
    cmp dword ptr [rdx+rax],0x01010101
    jne fail
    mov dword ptr [rdx+rax],0x02020202
    mov edx,[rbx+4]
    mov rsi,[r15+OUT_PTR]
    mov [rsi+rax],edx
    add rbx,8
    dec ebp
    jmp .patch
.finish:
    mov rsi,[r15+OUT_PTR]
    mov byte ptr [rsi+r13],0xa8
    mov edi,1
    mov rsi,[r15+OUT_PTR]
    lea rdx,[r13+1]
    call write_all
    xor edi,edi
    jmp exit_now
usage:
    lea rsi,[rip+usage_msg]
    mov edx,usage_end-usage_msg
    mov edi,2
    mov eax,1
    syscall
    mov edi,2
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

fail_msg: .ascii "cao-provider-compose: invalid or overlapping provider layout\n"
fail_end:
usage_msg: .ascii "usage: cao-provider-compose < CPO2 > IMAGE_AND_A8\n"
usage_end:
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

alloc_exact:
    test rdi,rdi
    jz fail
    push rdi
    push rsi
    push rdx
    push rcx
    push r8
    push r9
    push r10
    push r11
    mov rsi,rdi
    xor edi,edi
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    pop r11
    pop r10
    pop r9
    pop r8
    pop rcx
    pop rdx
    pop rsi
    pop rdi
    ret

read_alloc:
    push rbx
    push r12
    push r13
    push r14
    mov r12d,edi
    lea rdi,[rip+spool_name]
    mov esi,1
    mov eax,319
    syscall
    test rax,rax
    js fail
    mov r13d,eax
    xor ebx,ebx
.spool_read:
    mov edi,r12d
    lea rsi,[r15+SPOOL_BUF]
    mov edx,65536
    xor eax,eax
    syscall
    cmp rax,-4
    je .spool_read
    test rax,rax
    js fail
    jz .spool_done
    add rbx,rax
    movabs rdx,0xffffffff
    cmp rbx,rdx
    ja fail
    mov rdx,rax
    mov edi,r13d
    lea rsi,[r15+SPOOL_BUF]
    call write_all
    jmp .spool_read
.spool_done:
    test rbx,rbx
    jz fail
    xor edi,edi
    mov rsi,rbx
    mov edx,1
    mov r10d,2
    mov r8d,r13d
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r14,rax
    mov edi,r13d
    mov eax,3
    syscall
    test rax,rax
    jne fail
    mov rax,rbx
    mov rdx,r14
    pop r14
    pop r13
    pop r12
    pop rbx
    ret
spool_name: .asciz "cao-provider-frame"
