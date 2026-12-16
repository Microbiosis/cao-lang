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
    cmp qword ptr [rsp],4
    je dispatch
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
    cmp dword ptr [rbx],0x314d5343 # CSM1
    je section_map
    cmp dword ptr [rbx],0x33455343 # CSE3
    je .frame_version
    cmp dword ptr [rbx],0x34455343 # CSE4: compact CSM offsets
    jne fail
    mov byte ptr [r15+72],1
.frame_version:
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
    mov [r15+80],rsi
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
    cmp byte ptr [r15+72],0
    je .packet_size
    lea r12d,[r10*4]
.packet_size:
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
    cmp byte ptr [r15+72],0
    je .direct_map
    mov rsi,r14
    mov rdi,[r15+80]
    lea rdx,[r15+0x213000]
    mov ecx,[r15+NSECS]
    mov r8d,1048544
    call materialize_map
    lea rax,[r15+0x213000]
    mov [r15+SECS],rax
    mov r14,rsi
    jmp .symbol_head
.direct_map:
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
.symbol_head:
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

# CSM1: raw length(u32), section count(u32), then raw object + A7,
# zero-padded header through byte 19. Reply: used(u32), one offset(u32)
# per section (UINT32_MAX unmapped), A8. No output until all checks pass.
section_map:
    cmp byte ptr [rbx+rax-1],0xa7
    jne fail
    cmp qword ptr [rbx+12],0
    jne fail
    mov r12d,[rbx+4]
    cmp r12d,64
    jb fail
    cmp r12d,1048576
    ja fail
    lea rcx,[r12+21]
    cmp rax,rcx
    jne fail
    lea rbp,[rbx+20]
    cmp dword ptr [rbp],0x464c457f
    jne fail
    cmp word ptr [rbp+4],0x0102
    jne fail
    cmp dword ptr [rbp+16],0x003e0001
    jne fail
    cmp word ptr [rbp+58],64
    jne fail
    mov r14d,[rbx+8]
    cmp r14d,4
    jb fail
    cmp r14d,256
    ja fail
    cmp r14w,[rbp+60]
    jne fail
    mov r11,[rbp+40]
    cmp r11,64
    jb fail
    cmp r11,r12
    ja fail
    mov ecx,r14d
    shl ecx,6
    lea r10,[r11+rcx]
    cmp r10,r12
    ja fail
    lea rbp,[rbp+r11]
    mov rbx,rbp
    xor r13d,r13d            # used
    xor r9d,r9d              # ordinal
.sm_next:
    cmp qword ptr [rbx+16],0
    jne fail
    mov eax,[rbx+4]
    mov r8,[rbx+8]
    mov rsi,[rbx+24]
    mov rdi,[rbx+32]
    mov rdx,[rbx+48]
    lea rcx,[rdx-1]
    test rcx,rdx
    jnz fail
    test r9d,r9d
    jnz .sm_nonzero
    mov ecx,eax
    or rcx,r8
    or rcx,rdi
    jnz fail
.sm_nonzero:
    cmp eax,8
    je .sm_check_type
    cmp rsi,r12
    ja fail
    mov rcx,r12
    sub rcx,rsi
    cmp rdi,rcx
    ja fail
    test rdi,rdi
    jz .sm_check_type
    cmp rsi,64
    jb fail
    lea rcx,[rdx-1]
    test rdx,rdx
    jz .sm_table_overlap
    test rsi,rcx
    jnz fail
.sm_table_overlap:
    lea rcx,[rsi+rdi]
    cmp rsi,r10
    jae .sm_prior
    cmp rcx,r11
    ja fail
.sm_prior:
    lea rcx,[rbp+64]
.sm_prior_loop:
    cmp rcx,rbx
    jae .sm_check_type
    cmp dword ptr [rcx+4],8
    je .sm_prior_next
    cmp qword ptr [rcx+32],0
    je .sm_prior_next
    push rdx
    mov rdx,[rcx+24]
    add rdx,[rcx+32]
    cmp rsi,rdx
    pop rdx
    jae .sm_prior_next
    push rdx
    lea rdx,[rsi+rdi]
    cmp rdx,[rcx+24]
    pop rdx
    ja fail
.sm_prior_next:
    add rcx,64
    jmp .sm_prior_loop
.sm_check_type:
    cmp eax,6
    je fail
    cmp eax,9
    je fail
    cmp eax,11
    je fail
    cmp eax,17
    jb .sm_classify
    cmp eax,19
    jbe fail
.sm_classify:
    mov dword ptr [r15+r9*4+68],-1
    test r8b,2
    jz .sm_advance
    test rdi,rdi
    jz .sm_advance
    cmp eax,1
    jne fail
    cmp rdx,16
    ja fail
    cmp r8,6
    jne .sm_readonly
    mov byte ptr [r15+60],1
    jmp .sm_place
.sm_readonly:
    cmp r8,2
    je .sm_place
    cmp r8,18
    je .sm_place
    cmp r8,50
    jne fail
.sm_place:
    test rdx,rdx
    jnz .sm_align
    mov edx,1
.sm_align:
    dec rdx
    lea rcx,[r13+rdx]
    not rdx
    and rcx,rdx
    mov [r15+r9*4+68],ecx
    lea r13,[rcx+rdi]
    cmp r13,1048544
    ja fail
.sm_advance:
    inc r9d
    add rbx,64
    cmp r9d,r14d
    jb .sm_next
    cmp byte ptr [r15+60],1
    jne fail
    mov [r15+64],r13d
    mov byte ptr [r15+r14*4+68],0xa8
    mov edi,1
    lea rsi,[r15+64]
    lea rdx,[r14*4+5]
    call write_all
    xor edi,edi
    jmp exit_now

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
# CPD1 one immutable object transaction. Only CPR1 is published, after
# all four native stages have returned exact-size sealed receipts.
.equ DFRAME,0x230000
.equ DOUT,0x460000
.equ DMAP,512
.equ DENTRY,1600
.equ DPATCH,0x570000
.equ DCAP,0x220000
.equ DPATH,96
.equ DRAW,128
.equ DNAME,136
.equ DSYM,144
.equ DUSED,152
.equ DARG,176
.equ DEXPF,192
.equ DREPLY,200
.equ DPAIR,208
.equ DWAIT,224
.equ DLEN,232
dispatch:
    mov r12,rsp
    lea rsi,[rip+dispatch_word]
    mov rdi,[r12+16]
    mov ecx,2
    repe cmpsb
    jne fail
    mov rax,[r12+8]
    cmp byte ptr [rax],47
    jne fail
    mov rax,[r12+24]
    cmp byte ptr [rax],47
    jne fail
    mov rax,[r12+32]
    cmp byte ptr [rax],47
    jne fail
    xor edi,edi
    mov esi,0x600000
    mov edx,3
    mov r10d,34
    mov r8d,-1
    xor r9d,r9d
    mov eax,9
    syscall
    test rax,rax
    js fail
    mov r15,rax
    mov rax,[r12+8]
    mov [r15+DPATH],rax
    mov rax,[r12+24]
    mov [r15+DPATH+8],rax
    mov rax,[r12+32]
    mov [r15+DPATH+16],rax
    xor edi,edi
    lea rsi,[r15+INPUT]
    mov edx,DCAP+1
    call read_bounded
    cmp rax,25
    jb fail
    lea rbx,[r15+INPUT]
    cmp dword ptr [rbx],0x31445043
    jne fail
    cmp byte ptr [rbx+rax-1],0xa7
    jne fail
    mov r12d,[rbx+4]
    cmp r12d,64
    jb fail
    cmp r12d,1048576
    ja fail
    mov r13d,[rbx+8]
    test r13d,r13d
    jz fail
    cmp r13d,1024
    ja fail
    mov ebp,[rbx+12]
    cmp ebp,46
    jb fail
    cmp ebp,1004870
    ja fail
    mov r14d,[rbx+16]
    cmp r14d,43690
    ja fail
    mov ecx,[rbx+20]
    cmp ecx,4
    jb fail
    cmp ecx,256
    ja fail
    mov [r15+NSECS],ecx
    lea rdx,[r12+r13+25]
    add rdx,rbp
    cmp rax,rdx
    jne fail
    lea rax,[rbx+24]
    mov [r15+DRAW],rax
    add rax,r12
    mov [r15+DNAME],rax
    add rax,r13
    mov [r15+DSYM],rax
    mov eax,ebp
    xor edx,edx
    mov ecx,23
    div ecx
    test edx,edx
    jne fail
    mov [r15+REST],eax

    # Stage 1: derive and seal the single layout from the raw ELF.
    lea rdi,[r15+DFRAME]
    mov dword ptr [rdi],0x314d5343
    mov [rdi+4],r12d
    mov eax,[r15+NSECS]
    mov [rdi+8],eax
    mov qword ptr [rdi+12],0
    add rdi,20
    call copy_raw
    mov byte ptr [rdi],0xa7
    mov rdi,[r15+DPATH]
    lea edx,[r12+21]
    mov eax,[r15+NSECS]
    lea ecx,[rax*4+5]
    lea r8,[r15+DMAP]
    call native_run
    mov eax,[r15+DMAP]
    test eax,eax
    jz fail
    cmp eax,1048544
    ja fail
    mov [r15+DUSED],eax

    # Stage 2: resolve the requested entry using the same layout.
    lea rdi,[r15+DFRAME]
    mov dword ptr [rdi],0x34455343
    mov [rdi+4],r12d
    mov dword ptr [rdi+8],0
    mov eax,[r15+NSECS]
    mov [rdi+12],eax
    mov [rdi+16],r13d
    add rdi,20
    call copy_raw
    mov rsi,[r15+DNAME]
    mov ecx,r13d
    rep movsb
    call copy_map
    call copy_symbols
    mov rdi,[r15+DPATH]
    mov ecx,9
    lea r8,[r15+DENTRY]
    call native_run
    mov eax,[r15+DENTRY]
    cmp eax,[r15+DUSED]
    jae fail
    mov eax,[r15+DENTRY+4]
    test eax,eax
    jz fail
    cmp eax,[r15+NSECS]
    jae fail

    # Stage 3: relocation uses the checked ordinal and offsets.
    lea rdi,[r15+DFRAME]
    mov dword ptr [rdi],0x33505243
    mov eax,[r15+NSECS]
    mov [rdi+4],eax
    mov eax,[r15+REST]
    mov [rdi+8],eax
    mov [rdi+12],r14d
    mov eax,[r15+DUSED]
    mov [rdi+16],eax
    mov [rdi+20],r12d
    mov eax,[r15+DENTRY+4]
    mov [rdi+24],eax
    add rdi,28
    call copy_raw
    call copy_map
    call copy_symbols
    mov rdi,[r15+DPATH+8]
    lea ecx,[r14*8+1]
    lea r8,[r15+DPATCH]
    call native_run

    # Stage 4: produce the provider payload only after all prior seals.
    lea rdi,[r15+DFRAME]
    mov dword ptr [rdi],0x334f5043
    mov [rdi+4],r12d
    mov eax,[r15+DUSED]
    mov [rdi+8],eax
    mov eax,[r15+NSECS]
    mov [rdi+12],eax
    mov [rdi+16],r14d
    add rdi,20
    call copy_raw
    call copy_map
    lea rsi,[r15+DPATCH]
    lea ecx,[r14*8]
    rep movsb
    call end_packet
    mov rdi,[r15+DPATH+16]
    mov ecx,[r15+DUSED]
    inc ecx
    lea r8,[r15+DOUT+12]
    call native_run
    mov dword ptr [r15+DOUT],0x31525043
    mov eax,[r15+DUSED]
    mov [r15+DOUT+4],eax
    mov eax,[r15+DENTRY]
    mov [r15+DOUT+8],eax
    mov edx,[r15+DUSED]
    add edx,13
    mov edi,1
    lea rsi,[r15+DOUT]
    call write_all
    xor edi,edi
    jmp exit_now
copy_raw:
    mov rsi,[r15+DRAW]
    mov ecx,r12d
    rep movsb
    ret
copy_map:
    lea rsi,[r15+DMAP+4]
    mov ecx,[r15+NSECS]
    rep movsd
    ret
copy_symbols:
    mov rsi,[r15+DSYM]
    mov ecx,ebp
    rep movsb
end_packet:
    mov al,0xa7
    stosb
    lea rdx,[r15+DFRAME]
    sub rdi,rdx
    mov rdx,rdi
    ret

# rdi absolute tool, edx request length, ecx exact reply size, r8 reply.
native_run:
    mov [r15+DARG],rdi
    mov [r15+DLEN],edx
    mov [r15+DEXPF],ecx
    mov [r15+DREPLY],r8
    call dispatch_fd
    mov [r15+DPAIR],eax
    call dispatch_fd
    mov [r15+DPAIR+4],eax
    mov edi,[r15+DPAIR]
    lea rsi,[r15+DFRAME]
    mov edx,[r15+DLEN]
    call write_all
    mov edi,[r15+DPAIR]
    call dispatch_rewind
    mov eax,57
    syscall
    test eax,eax
    js fail
    jz .dispatch_child
    mov [r15+DWAIT+4],eax
.dispatch_wait:
    mov edi,[r15+DWAIT+4]
    lea rsi,[r15+DWAIT]
    xor edx,edx
    xor r10d,r10d
    mov eax,61
    syscall
    cmp eax,-4
    je .dispatch_wait
    cmp eax,[r15+DWAIT+4]
    jne fail
    cmp dword ptr [r15+DWAIT],0
    jne fail
    mov edi,[r15+DPAIR]
    call dispatch_close
    mov edi,[r15+DPAIR+4]
    call dispatch_rewind
    mov edi,[r15+DPAIR+4]
    mov rsi,[r15+DREPLY]
    mov edx,[r15+DEXPF]
    inc edx
    call read_bounded
    cmp eax,[r15+DEXPF]
    jne fail
    mov rsi,[r15+DREPLY]
    cmp byte ptr [rsi+rax-1],0xa8
    jne fail
    mov edi,[r15+DPAIR+4]
    jmp dispatch_close
.dispatch_child:
    mov edi,[r15+DPAIR]
    xor esi,esi
    mov eax,33
    syscall
    test eax,eax
    js fail
    mov edi,[r15+DPAIR+4]
    mov esi,1
    mov eax,33
    syscall
    test eax,eax
    js fail
    mov rdi,[r15+DARG]
    lea rsi,[r15+DARG]
    sub rsp,16
    lea rax,[rip+dispatch_path]
    mov [rsp],rax
    mov qword ptr [rsp+8],0
    mov rdx,rsp
    mov eax,59
    syscall
    jmp fail
dispatch_fd:
    lea rdi,[rip+dispatch_mem]
    mov esi,1
    mov eax,319
    syscall
    cmp eax,3
    jl fail
    ret
dispatch_rewind:
    xor esi,esi
    xor edx,edx
    mov eax,8
    syscall
    test rax,rax
    jne fail
    ret
dispatch_close:
    mov eax,3
    syscall
    test eax,eax
    jne fail
    ret
dispatch_word: .asciz "d"
dispatch_mem: .asciz "cao-provider-dispatch"
dispatch_path: .asciz "PATH=/nonexistent"
