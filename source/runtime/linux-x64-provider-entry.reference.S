// SPDX-License-Identifier: MIT
// Instruction-level review only; runtime executable emitted from .cao input.
.intel_syntax noprefix
.text
.global _start
.equ SPOOL_BUF,0x4000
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
    cmp qword ptr [rsp],11
    je dispatch
    cmp qword ptr [rsp],1
    jne fail
    xor edi,edi
    mov esi,0x14000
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
    cmp rax,20
    jb fail
    mov rbx,rdx
    cmp dword ptr [rbx],0x314d5343 # CSM1
    je section_map
    cmp dword ptr [rbx],0x36455343 # CSE6: explicit map / 24-byte symbols
    je .frame_version
    cmp dword ptr [rbx],0x35455343 # CSE5: compact offsets / 24-byte symbols
    jne fail
    mov byte ptr [r15+72],1
.frame_version:
    cmp byte ptr [rbx+rax-1],0xa7
    jne fail
    mov [r15+56],rax             # frame length
    mov r12d,[rbx+4]             # entire raw object length
    cmp r12d,64
    jb fail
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
    cmp r10d,0xff00
    jae fail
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
    imul r13,r9,24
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
    imul edi,dword ptr [r15+NSECS],12
    call alloc_exact
    mov [r15+SECS],rax
    mov rdx,rax
    mov rdi,[r15+80]
    mov ecx,[r15+NSECS]
    mov r8d,0xffffffdf
    call materialize_map
    mov r14,rsi
    jmp .symbol_head
.direct_map:
    mov [r15+SECS],r14
    # Every normalized section fits in the checked U32 image.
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
    mov edi,0xffffffdf
    cmp rax,rdi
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
    or rax,[rbx+16]
    jnz fail
    add rbx,24
    dec dword ptr [r15+REST]
.symbol:
    movzx r8d,word ptr [rbx]
    test r8d,r8d
    jz fail
    movzx r9d,byte ptr [rbx+3]
    cmp r9d,3
    ja fail
    mov r10d,[rbx+4]
    cmp r10d,[r15+NSTR]
    jae fail
    mov r12,[rbx+8]
    mov r13,[rbx+16]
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
    add rbx,24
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
    cmp r14d,0xff00
    jae fail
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
    lea edi,[r14*4+5]
    call alloc_exact
    mov [r15+88],rax
    lea edi,[r14*8]
    call alloc_exact
    mov [r15+96],rax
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
    # Store one packed [start,end) interval per nonempty file-backed
    # section; bounds validated above, both endpoints fit U32.
    mov rcx,rsi
    shl rcx,32
    push rdx
    lea rdx,[rsi+rdi]
    or rcx,rdx
    pop rdx
    push rax
    mov rax,[r15+104]
    push r8
    mov r8,[r15+96]
    mov [r8+rax*8],rcx
    pop r8
    inc qword ptr [r15+104]
    pop rax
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
    mov rcx,[r15+88]
    mov dword ptr [rcx+r9*4+4],-1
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
    push rax
    mov rax,[r15+88]
    mov [rax+r9*4+4],ecx
    pop rax
    lea r13,[rcx+rdi]
    mov eax,0xffffffdf
    cmp r13,rax
    ja fail
.sm_advance:
    inc r9d
    add rbx,64
    cmp r9d,r14d
    jb .sm_next
    cmp byte ptr [r15+60],1
    jne fail
    call validate_intervals
    mov rsi,[r15+88]
    mov [rsi],r13d
    mov byte ptr [rsi+r14*4+4],0xa8
    mov edi,1
    lea rdx,[r14*4+5]
    call write_all
    xor edi,edi
    jmp exit_now

# Sort packed U32 ranges by start in O(n log n), then reject overlap.
validate_intervals:
    mov rdi,[r15+96]
    mov r8,[r15+104]
    cmp r8,2
    jb .vi_done
    mov r9,r8
    shr r9,1
.vi_build:
    dec r9
    mov r10,r9
    call .vi_sift
    test r9,r9
    jnz .vi_build
.vi_extract:
    dec r8
    jz .vi_check
    mov rax,[rdi]
    xchg rax,[rdi+r8*8]
    mov [rdi],rax
    xor r10d,r10d
    call .vi_sift
    jmp .vi_extract
.vi_sift:
    lea rcx,[r10*2+1]
    cmp rcx,r8
    jae .vi_ret
    lea rdx,[rcx+1]
    cmp rdx,r8
    jae .vi_pick
    mov rax,[rdi+rcx*8]
    cmp rax,[rdi+rdx*8]
    cmovb rcx,rdx
.vi_pick:
    mov rax,[rdi+r10*8]
    cmp rax,[rdi+rcx*8]
    jae .vi_ret
    xchg rax,[rdi+rcx*8]
    mov [rdi+r10*8],rax
    mov r10,rcx
    jmp .vi_sift
.vi_ret:
    ret
.vi_check:
    mov r8,[r15+104]
    mov ecx,1
    mov eax,[rdi]
.vi_next:
    mov rdx,[rdi+rcx*8]
    shr rdx,32
    cmp rax,rdx
    ja fail
    mov eax,[rdi+rcx*8]
    inc rcx
    cmp rcx,r8
    jb .vi_next
.vi_done:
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
# File-facing immutable provider transaction. Only CPR1 is published, after
# all four native stages have returned exact-size sealed receipts.
.equ DINPUT,0x3020
.equ DFRAME_PTR,0x3008
.equ DOUT_PTR,0x3010
.equ DCARRIER,0x10000
.equ DMAP,0x3018
.equ DENTRY,1600
.equ DPATCH,0x3000
.equ DCAP,0x240000
.equ DPATH,96
.equ DRAW,128
.equ DNAME,136
.equ DSYM,144
.equ DUSED,152
.equ DARG,240
.equ DSEAL,280
.equ DSTAT,300
.equ DHASH,448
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
    je .mode_ok
    mov rax,[r12+16]
    cmp word ptr [rax],0x67
    jne fail
.mode_ok:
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
    mov esi,0x280000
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
    mov rax,[r12+16]
    cmp byte ptr [rax],103
    jne .read_object
    mov rdi,[r12+72]
    lea rsi,[r15+DCARRIER+0x110000-160]
    call digest_file
    mov [r12+72],rax
    mov rdi,[r12+80]
    lea rsi,[r15+DCARRIER+0x110000-80]
    call digest_file
    mov [r12+80],rax
.read_object:
    # Read the staged CAB4 carrier independently. The bridge supplies
    # only the selected file path and its previously locked digest.
    mov rdi,[r12+56]
    call snapshot_open
    push rdi
    mov rax,[r15+DSTAT+48]
    cmp rax,64
    jb fail
    mov edx,-1
    cmp rax,rdx
    ja fail
    push rax
    lea rdi,[rax+1]
    call alloc_exact
    mov [r15+DRAW],rax
    pop rdx
    pop rdi
    mov [r15+DINPUT+4],edx
    mov rsi,rax
    inc rdx
    call read_bounded
    lea rbx,[r15+DINPUT]
    cmp eax,[rbx+4]
    jne fail
    call dispatch_close
    mov rdi,[r12+88]
    lea rsi,[r15+DCARRIER]
    mov edx,1068053
    call snapshot_read
    cmp eax,16
    jb fail
    lea rsi,[r15+DCARRIER]
    cmp dword ptr [rsi],0x34424143 # CAB4
    jne fail
    mov ecx,[rsi+4]
    test ecx,ecx
    jz fail
    cmp ecx,262144
    ja fail
    mov edx,[rsi+8]
    cmp edx,2
    jb fail
    lea edi,[rcx+rcx*2+3]
    cmp edx,edi
    ja fail
    mov edi,[rsi+12]
    cmp edi,39
    jb fail
    cmp edi,19457
    ja fail
    add edi,edx
    lea edx,[rdi+rcx+16]
    cmp eax,edx
    jne fail
    cmp byte ptr [rsi+rax-1],0xa8
    jne fail
    lea rbx,[r15+DINPUT]
    mov [rbx+8],ecx
    # Exact decoded symbol receipt snapshot, independently size checked.
    mov rdi,[r12+64]
    call snapshot_open
    mov rax,[r15+DSTAT+48]
    cmp rax,49
    jb fail
    mov edx,0xfffffffe
    cmp rax,rdx
    ja fail
    push rdi
    push rax
    lea rdi,[rax+1]
    call alloc_exact
    mov [r15+DSYM],rax
    mov rsi,rax
    pop rdx
    pop rdi
    push rdx
    inc rdx
    call read_bounded
    pop rdx
    cmp rax,rdx
    jne fail
    call dispatch_close
    lea rbx,[r15+DINPUT]
    # dispatch_close may clobber eax; use the validated length from stat.
    mov rax,[r15+DSTAT+48]
    dec eax
    mov rsi,[r15+DSYM]
    cmp byte ptr [rsi+rax],0xa8
    jne fail
    mov [rbx+12],eax

    # Hash the exact separate snapshots without constructing duplicate buffers.
    mov rsi,[r15+DRAW]
    mov ecx,[rbx+4]
    mov rdx,[r12+72]
    call snapshot_digest
    lea rbx,[r15+DINPUT]
    lea rsi,[r15+DCARRIER+16]
    mov ecx,[rbx+8]
    mov rdx,[r12+80]
    call snapshot_digest
    lea rbx,[r15+DINPUT]
    mov byte ptr [r15+DSEAL],0xa8
    mov r12d,[rbx+4]
    mov r13d,[rbx+8]
    mov ebp,[rbx+12]
    mov rax,[r15+DRAW]
    cmp dword ptr [rax],0x464c457f
    jne fail
    cmp word ptr [rax+4],0x0102
    jne fail
    cmp dword ptr [rax+16],0x003e0001
    jne fail
    cmp word ptr [rax+58],64
    jne fail
    movzx ecx,word ptr [rax+60]
    cmp ecx,4
    jb fail
    cmp ecx,0xff00
    jae fail
    mov [r15+NSECS],ecx
    mov rsi,[rax+40]
    cmp rsi,64
    jb fail
    cmp rsi,r12
    ja fail
    mov edx,ecx
    shl edx,6
    add rdx,rsi
    cmp rdx,r12
    ja fail
    lea r8,[rax+rsi+64]
    lea rax,[r15+DCARRIER+16]
    lea rdx,[rax+r13]
    push rcx
    push r8
    call abi_provider_entry
    pop r8
    pop rcx

    # Read the relocation count from the exact locked bytes that CRP4 consumes.
    # The independent preflight still validates its sealed record receipt;
    # the bridge no longer reads it, converts its length, or supplies a count.
    dec ecx
    xor r14d,r14d
.count_sections:
    cmp dword ptr [r8+4],4
    jne .next_count_section
    cmp qword ptr [r8+56],24
    jne fail
    mov rdx,[r8+24]
    cmp rdx,r12
    ja fail
    mov rdi,r12
    sub rdi,rdx
    mov rax,[r8+32]
    cmp rax,rdi
    ja fail
    xor edx,edx
    mov esi,24
    div esi
    test edx,edx
    jne fail
    add r14d,eax
    jc fail
.next_count_section:
    add r8,64
    dec ecx
    jnz .count_sections
    mov eax,ebp
    xor edx,edx
    mov ecx,24
    div ecx
    test edx,edx
    jne fail
    mov [r15+REST],eax
    # Maximum actual child frame, including the per-frame headers/seal.
    mov edi,r12d
    mov eax,[r15+NSECS]
    lea rdi,[rdi+rax*4]
    mov eax,ebp
    lea rax,[rax+r13+21] # symbol rows and name
    mov ecx,ebp
    add rcx,29           # symbol rows and relocation header
    cmp rax,rcx
    cmovb rax,rcx
    lea rcx,[r14*8+21]   # patch rows and compose header
    cmp rax,rcx
    cmovb rax,rcx
    add rdi,rax
    mov eax,-1
    cmp rdi,rax
    ja fail
    call alloc_exact
    mov [r15+DFRAME_PTR],rax

    # Stage 1: derive and seal the single layout from the raw ELF.
    mov rdi,[r15+DFRAME_PTR]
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
    push rdi
    mov edi,ecx
    call alloc_exact
    mov [r15+DMAP],rax
    mov r8,rax
    pop rdi
    call native_run
    mov rax,[r15+DMAP]
    mov eax,[rax]
    test eax,eax
    jz fail
    cmp eax,0xffffffdf
    ja fail
    mov [r15+DUSED],eax

    # Stage 2: resolve the requested entry using the same layout.
    mov rdi,[r15+DFRAME_PTR]
    mov dword ptr [rdi],0x35455343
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
    mov rdi,[r15+DFRAME_PTR]
    mov dword ptr [rdi],0x34505243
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
    push rdi
    lea rdi,[rcx+1]
    call alloc_exact
    mov [r15+DPATCH],rax
    mov r8,rax
    pop rdi
    call native_run

    # Stage 4: produce the provider payload only after all prior seals.
    mov rdi,[r15+DFRAME_PTR]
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
    mov rsi,[r15+DPATCH]
    lea ecx,[r14*8]
    rep movsb
    call end_packet
    mov rdi,[r15+DPATH+16]
    mov ecx,[r15+DUSED]
    inc ecx
    mov edi,ecx
    add rdi,13
    call alloc_exact
    mov [r15+DOUT_PTR],rax
    mov rdi,[r15+DPATH+16]
    lea r8,[rax+12]
    call native_run
    mov rbx,[r15+DOUT_PTR]
    mov dword ptr [rbx],0x31525043
    mov eax,[r15+DUSED]
    mov [rbx+4],eax
    mov eax,[r15+DENTRY]
    mov [rbx+8],eax
    mov edx,[r15+DUSED]
    add edx,13
    mov edi,1
    mov rsi,rbx
    call write_all
    xor edi,edi
    jmp exit_now
# rax = raw lock-checked ABI, rdx = exclusive end. Read header only.
# C lexical validation and raw lock checks still run before this transaction.
abi_provider_entry:
    mov rsi,rax
    cmp byte ptr [rdx-1],10
    jne fail
.abi_prefix:
    cmp rsi,rdx
    jae fail
    mov al,[rsi]
    cmp al,10
    je .abi_ws
    cmp al,13
    je .abi_ws
    cmp al,32
    je .abi_ws
    cmp al,9
    je .abi_ws
    cmp al,35
    jne .abi_header
.abi_comment:
    inc rsi
    cmp rsi,rdx
    jae fail
    cmp byte ptr [rsi],10
    jne .abi_comment
.abi_ws:
    inc rsi
    jmp .abi_prefix
.abi_header:
    call abi_field
    cmp eax,14
    jne fail
    push rsi
    lea rsi,[rip+abi_entry_magic]
    mov ecx,14
    repe cmpsb
    pop rsi
    jne fail
    call abi_field
    cmp eax,1
    jne fail
    cmp byte ptr [rdi],49
    jne fail
    call abi_field             # package
    call abi_field             # version
    call abi_field             # symbol
    cmp eax,63
    ja fail
    mov r13d,eax
    mov [r15+DNAME],rdi
    xor ecx,ecx
.abi_ident:
    movzx eax,byte ptr [rdi+rcx]
    mov r9d,eax
    or eax,32
    sub eax,97
    cmp eax,25
    jbe .abi_ident_ok
    test ecx,ecx
    jz fail
    cmp r9b,95
    je .abi_ident_ok
    sub r9b,48
    cmp r9b,9
    ja fail
.abi_ident_ok:
    inc ecx
    cmp ecx,r13d
    jb .abi_ident
.abi_end:
    cmp rsi,rdx
    jae fail
    mov al,[rsi]
    cmp al,10
    je .abi_ok
    cmp al,35
    je .abi_ok
    cmp al,13
    je .abi_tail_ws
    cmp al,32
    je .abi_tail_ws
    cmp al,9
    jne fail
.abi_tail_ws:
    inc rsi
    jmp .abi_end
.abi_ok:
    ret
abi_field:
    cmp rsi,rdx
    jae fail
    mov al,[rsi]
    cmp al,13
    je .field_skip
    cmp al,32
    je .field_skip
    cmp al,9
    jne .field_start
.field_skip:
    inc rsi
    jmp abi_field
.field_start:
    mov rdi,rsi
.field_read:
    cmp rsi,rdx
    jae fail
    mov al,[rsi]
    cmp al,10
    je .field_done
    cmp al,13
    je .field_done
    cmp al,32
    je .field_done
    cmp al,9
    je .field_done
    inc rsi
    jmp .field_read
.field_done:
    mov rax,rsi
    sub rax,rdi
    jz fail
    cmp byte ptr [rdi],35
    je fail
    ret
abi_entry_magic: .ascii "CAO-NATIVE-ABI"
copy_raw:
    mov rsi,[r15+DRAW]
    mov ecx,r12d
    rep movsb
    ret
copy_map:
    mov rsi,[r15+DMAP]
    add rsi,4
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
    mov rdx,[r15+DFRAME_PTR]
    sub rdi,rdx
    mov rdx,rdi
    ret

# rdi path, rsi destination, edx exclusive size limit.
snapshot_read:
    push rsi
    push rdx
    call snapshot_open
    pop rdx
    pop rsi
    call read_bounded
    push rax
    call dispatch_close
    pop rax
    ret
snapshot_open:
    mov rsi,rdi
    mov edi,-100
    mov edx,0xa0800
    xor r10d,r10d
    mov eax,257
    syscall
    test rax,rax
    js fail
    mov edi,eax
    lea rsi,[r15+DSTAT]
    mov eax,5
    syscall
    test rax,rax
    jne fail
    mov eax,[r15+DSTAT+24]
    and eax,0xf000
    cmp eax,0x8000
    jne fail
    ret

# g mode consumes the exact digests previously issued after CBO3
# object-lock and CBI2 ABI-lock validation. Encode to the same digest check.
digest_file:
    push rsi
    mov edx,34
    call snapshot_read
    cmp eax,33
    jne fail
    pop rdi
    cmp byte ptr [rdi+32],0xa6
    jne fail
    mov rsi,rdi
    mov ecx,32
    add rdi,64
    mov byte ptr [rdi],0
    lea r8,[rip+sha_digits]
.digit_back:
    dec rdi
    dec ecx
    movzx eax,byte ptr [rsi+rcx]
    mov edx,eax
    and eax,15
    shr edx,4
    mov al,[r8+rax]
    mov [rdi],al
    dec rdi
    mov dl,[r8+rdx]
    mov [rdi],dl
    test ecx,ecx
    jnz .digit_back
    mov rax,rdi
    ret

# rsi bytes, ecx length, rdx pointer to expected lowercase SHA-256.
snapshot_digest:
    push rdx
    mov edx,ecx
    mov [r15+DFRAME_PTR],rsi
    mov rdi,[r12+40]
    mov rax,[r12+48]
    mov [r15+DARG+8],rax
    lea rax,[rip+dispatch_stdin]
    mov [r15+DARG+16],rax
    mov byte ptr [r15+DSEAL],0xa6
    mov ecx,33
    lea r8,[r15+DHASH]
    call native_run
    mov qword ptr [r15+DARG+8],0
    mov qword ptr [r15+DARG+16],0
    pop rsi
    lea rdi,[r15+DHASH]
    lea r8,[rip+sha_digits]
    mov ecx,32
.sha_compare:
    movzx eax,byte ptr [rdi]
    mov edx,eax
    shr eax,4
    and edx,15
    mov al,[r8+rax]
    cmp al,[rsi]
    jne fail
    mov dl,[r8+rdx]
    cmp dl,[rsi+1]
    jne fail
    inc rdi
    add rsi,2
    loop .sha_compare
    cmp byte ptr [rsi],0
    jne fail
    ret
sha_digits: .ascii "0123456789abcdef"
dispatch_stdin: .asciz "-"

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
    mov rsi,[r15+DFRAME_PTR]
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
    mov dl,[r15+DSEAL]
    cmp byte ptr [rsi+rax-1],dl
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
dispatch_word: .asciz "f"
dispatch_mem: .asciz "cao-provider-dispatch"
dispatch_path: .asciz "PATH=/nonexistent"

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
