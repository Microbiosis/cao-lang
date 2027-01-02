// SPDX-License-Identifier: MIT
// Instruction-level review only; executable emitted from .cao source.
.intel_syntax noprefix
.text
.global _start
.equ SPOOL_BUF,0x1000
.equ CAP,0x220000
.equ OUT,72
.equ MARK_PTR,64
.equ ROWS,80
.equ NSECS,0
.equ NSYMS,4
.equ REST,8
.equ USED,12
.equ SECS,16
.equ SYMS,24
_start:
    cld
    cmp qword ptr [rsp],1
    jne fail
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
    cmp rax,29
    jb fail
    mov rbx,rdx
    cmp dword ptr [rbx],0x35505243 # CRP5: explicit map / 24-byte symbols
    je .frame_version
    cmp dword ptr [rbx],0x34505243 # CRP4: compact offsets / 24-byte symbols
    jne fail
    mov byte ptr [r15+56],1
.frame_version:
    cmp byte ptr [rbx+rax-1],0xa7
    jne fail
    mov r8d,[rbx+4]
    cmp r8d,4
    jb fail
    cmp r8d,0xff00
    jae fail
    mov r9d,[rbx+8]
    cmp r9d,2
    jb fail
    mov r10d,[rbx+12]
    mov r11d,[rbx+16]
    test r11d,r11d
    jz fail
    cmp r11d,0xffffffdf
    ja fail
    # Each validated patch occupies four distinct image bytes.
    mov ecx,r11d
    shr ecx,2
    cmp r10d,ecx
    ja fail
    mov [r15+NSECS],r8d
    mov [r15+NSYMS],r9d
    mov [r15+REST],r10d
    mov [r15+USED],r11d
    push rax
    mov edi,r11d
    call alloc_exact
    mov [r15+MARK_PTR],rax
    pop rax
    imul r12d,r8d,12
    cmp byte ptr [r15+56],0
    je .packet_size
    lea r12d,[r8*4]
.packet_size:
    imul r13,r9,24
    mov r14d,[rbx+20]
    cmp r14d,64
    jb fail
    lea rdx,[r12+r13+29]
    add rdx,r14
    cmp rax,rdx
    jne fail
    mov [r15+32],r14d
    mov eax,[rbx+24]
    test eax,eax
    jz fail
    cmp eax,r8d
    jae fail
    mov [r15+36],eax
    lea rdx,[rbx+28]
    mov [r15+40],rdx
    cmp dword ptr [rdx],0x464c457f
    jne fail
    cmp word ptr [rdx+4],0x0102
    jne fail
    cmp dword ptr [rdx+16],0x003e0001
    jne fail
    cmp word ptr [rdx+58],64
    jne fail
    cmp [rdx+60],r8w
    jne fail
    mov rax,[rdx+40]
    cmp rax,64
    jb fail
    cmp rax,r14
    ja fail
    mov ecx,r8d
    shl ecx,6
    add rcx,rax
    cmp rcx,r14
    ja fail
    add rax,rdx
    mov [r15+48],rax
    lea r14,[rdx+r14]
    cmp byte ptr [r15+56],0
    je .direct_map
    mov rsi,r14
    mov rdi,[r15+48]
    imul edi,dword ptr [r15+NSECS],12
    call alloc_exact
    mov [r15+SECS],rax
    mov rdx,rax
    mov rdi,[r15+48]
    mov ecx,[r15+NSECS]
    mov r8d,[r15+USED]
    call materialize_map
    mov r14,rsi
    jmp .symbol_head
.direct_map:
    mov [r15+SECS],r14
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
    cmp esi,2
    ja fail
    test eax,eax
    jz fail
    add eax,edx
    jc fail
    cmp eax,[r15+USED]
    ja fail
.next_section:
    add r14,12
    inc ecx
    cmp ecx,[r15+NSECS]
    jb .check_section
.symbol_head:
    mov [r15+SYMS],r14
    mov eax,[r15+REST]
    imul rdi,rax,24
    mov edx,[r15+32]
    cmp rdi,rdx
    ja fail
    # A 20-byte raw row retains the full U32 symbol index.
    imul rdi,rax,20
    inc rdi
    call alloc_exact
    mov [r15+ROWS],rax
    mov eax,[r15+REST]
    lea rdi,[rax*8+1]
    call alloc_exact
    mov [r15+OUT],rax
    mov rbp,[r15+ROWS]
    xor r11d,r11d
    mov r8d,1
.raw_section:
    cmp r8d,[r15+NSECS]
    jae .raw_done
    mov eax,r8d
    shl eax,6
    mov rdi,[r15+48]
    add rdi,rax
    cmp dword ptr [rdi+4],4
    jne .raw_next
    mov eax,[rdi+40]
    cmp eax,[r15+36]
    jne fail
    cmp qword ptr [rdi+56],24
    jne fail
    mov r9d,[rdi+44]
    test r9d,r9d
    jz fail
    cmp r9d,[r15+NSECS]
    jae fail
    imul eax,r9d,12
    mov rdx,[r15+SECS]
    cmp dword ptr [rdx+rax+8],0
    je fail
    mov rsi,[rdi+24]
    mov edx,[r15+32]
    cmp rsi,rdx
    ja fail
    sub rdx,rsi
    mov r10,[rdi+32]
    cmp r10,rdx
    ja fail
    add rsi,[r15+40]
.raw_row:
    test r10,r10
    jz .raw_next
    cmp r10,24
    jb fail
    cmp r11d,[r15+REST]
    jae fail
    mov rax,[rsi]
    mov edx,-1
    cmp rax,rdx
    ja fail
    mov [rbp],r9d
    mov [rbp+4],eax
    mov eax,[rsi+8]
    cmp eax,255
    ja fail
    mov [rbp+8],eax
    mov eax,[rsi+12]
    mov [rbp+12],eax
    movsxd rax,dword ptr [rsi+16]
    cmp rax,[rsi+16]
    jne fail
    mov [rbp+16],eax
    inc r11d
    add rbp,20
    add rsi,24
    sub r10,24
    jmp .raw_row
.raw_next:
    inc r8d
    jmp .raw_section
.raw_done:
    cmp r11d,[r15+REST]
    jne fail
    mov rbx,[r15+ROWS]
    mov rbp,[r15+OUT]
.reloc:
    cmp dword ptr [r15+REST],0
    je .finish
    mov eax,[rbx]                # patch section index
    test eax,eax
    jz fail
    cmp eax,[r15+NSECS]
    jae fail
    imul eax,eax,12
    mov rsi,[r15+SECS]
    add rsi,rax
    cmp dword ptr [rsi+8],0
    je fail
    mov r8d,[rbx+4]              # full offset u32
    mov r9d,[rbx+8]
    lea rdx,[r8+4]
    mov eax,[rsi]
    cmp rdx,rax
    ja fail
    add r8d,[rsi+4]
    jc fail              # P, checked in patch section
    cmp r9d,2
    je .type_ok
    cmp r9d,4
    jne fail
.type_ok:
    mov eax,[rbx+12]   # symbol index
    test eax,eax
    jz fail
    cmp eax,[r15+NSYMS]
    jae fail
    imul eax,eax,24
    mov rdi,[r15+SYMS]
    add rdi,rax
    movzx eax,word ptr [rdi]     # defining section
    test eax,eax
    jz fail
    cmp eax,[r15+NSECS]
    jae fail
    imul eax,eax,12
    mov rsi,[r15+SECS]
    add rsi,rax
    mov edx,[rsi+8]
    test edx,edx
    jz fail
    mov r12,[rdi+8]              # symbol value within defining section
    mov r13,[rdi+16]
    mov eax,[rsi]
    cmp r12,rax
    ja fail
    sub rax,r12
    cmp r13,rax
    ja fail
    movsxd r10,dword ptr [rbx+16]
    cmp r9d,4
    jne .reference
    cmp edx,2
    jne fail
    movzx eax,byte ptr [rdi+2]
    and eax,15
    cmp eax,2
    jne fail
    cmp r10,-4
    jne fail
.reference:
    add r12,r10                  # S (relative to section) + A
    cmp r12,-15
    jl fail
    mov eax,[rsi]
    cmp r12,rax
    jg fail
    mov eax,[rsi+4]
    add r12,rax                  # S + A
    sub r12,r8                   # S + A - P; never beyond signed 32 bit
    movsxd rax,r12d
    cmp rax,r12
    jne fail
    mov rdx,[r15+MARK_PTR]
    cmp dword ptr [rdx+r8],0
    jne fail
    mov dword ptr [rdx+r8],0x01010101
    mov [rbp],r8d
    mov [rbp+4],r12d
    add rbp,8
    add rbx,20
    dec dword ptr [r15+REST]
    jmp .reloc
.finish:
    mov byte ptr [rbp],0xa8
    mov edi,1
    mov rsi,[r15+OUT]
    lea rdx,[rbp+1]
    sub rdx,rsi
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
fail_msg: .ascii "cao-provider-reloc-plan: invalid or overlapping PC32/PLT32 relocation\n"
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

# Compact CSM1 offsets plus raw ELF headers -> local lookup rows.
# rsi=offsets, rdi=headers, rdx=output, ecx=count, r8d=output limit.
# Returns rsi immediately after the offset array.
materialize_map:
.map_row:
    mov r9d,[rsi]
    mov rax,[rdi+8]
    mov r10,[rdi+32]
    test al,2
    jz .map_empty
    test r10,r10
    jz .map_empty
    cmp r9d,-1
    je fail
    cmp dword ptr [rdi+4],1
    jne fail
    cmp rax,6
    je .map_rx
    cmp rax,2
    je .map_ro
    cmp rax,18
    je .map_ro
    cmp rax,50
    jne fail
.map_ro:
    mov r11d,1
    jmp .map_present
.map_rx:
    mov r11d,2
.map_present:
    cmp r10,r8
    ja fail
    lea rax,[r9+r10]
    cmp rax,r8
    ja fail
    mov [rdx],r10d
    mov [rdx+4],r9d
    mov [rdx+8],r11d
    jmp .map_next
.map_empty:
    cmp r9d,-1
    jne fail
    mov qword ptr [rdx],0
    mov dword ptr [rdx+8],0
.map_next:
    add rsi,4
    add rdi,64
    add rdx,12
    dec ecx
    jnz .map_row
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
