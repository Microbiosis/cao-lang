// SPDX-License-Identifier: MIT
// ELF64 static prelinker; descriptors and snapshots sized by actual arity, no libc.
.intel_syntax noprefix
.text
.global _start
.equ CLAIM_MAP, 0x10000
.equ OUTPUT_MAP, 0x10008
.equ COMMON_TABLE,0x11000
.equ COMMON_COUNT,0x11008
.equ COMMON_INDEX,0x11010
.equ COMMON_MASK,0x11018
.equ ARENA_SIZE,0x12000
.equ PROVIDER_FRAME_RAW_MAX,0xffffffff-152 # U32 CSE5: 20 header + 63 name + 20 map + 48 symbols + seal
// The metadata arena, loaded file bytes, patch claims and output have independent mappings.
.equ IMPORT_NAMES, 0xae0
.equ IMPORT_OFFSETS, 0xae8
.equ DESCRIPTORS, 0xaf0
.equ DESCRIPTOR_SIZE, 336
_start:
    cld
    mov r12,rsp
    mov eax,9
    xor edi,edi
    mov esi,ARENA_SIZE
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    syscall
    cmp rax,-4095
    jae fail
    mov r15,rax
    call locked_init
    call collect_common
    xor eax,eax
    mov r13,[r15+DESCRIPTORS]
.layout_code:
    add rax,[r13+120]
    jc fail
    mov rdx,[r13+120]
    not rdx
    and rax,rdx
    mov [r13+80],rax
    add rax,[r13+16]
    jc fail
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .layout_code
    // Reserve link-generated import stubs with the code. Legacy explicit
    // thunks continue to work if the corresponding ELF import is not used.
    xor ecx,ecx
.layout_import:
    cmp rcx,[r15+0xac8]
    jae .imports_laid_out
    mov rdx,[r15+IMPORT_OFFSETS]
    mov [rdx+rcx*8],rax
    mov rdx,[r15+IMPORT_NAMES]
    mov rdx,[rdx+rcx*8]
    add rax,18
    jc fail
    cmp byte ptr [rdx],'+'
    je .import_pointer
    cmp byte ptr [rdx],'?'
    je .import_pointer
    cmp byte ptr [rdx],'&'
    je .import_pointer
    cmp byte ptr [rdx],'!'
    je .import_pointer
    cmp byte ptr [rdx],'~'
    je .import_pointer
    cmp byte ptr [rdx],':'
    je .import_pointer
    cmp byte ptr [rdx],';'
    je .import_pointer
    cmp byte ptr [rdx],'^'
    je .import_pointer
    cmp byte ptr [rdx],'%'
    jne .next_import
.import_pointer:
    add rax,130
    jc fail
.next_import:
    inc ecx
    jmp .layout_import
.imports_laid_out:
    cmp byte ptr [r15+0xa68],2
    je .find_readonly_begin
    cmp byte ptr [r15+0xa68],3
    jne .data_ready
    cmp qword ptr [r15+COMMON_COUNT],0
    jne .find_readonly_begin
    mov r13,[r15+DESCRIPTORS]
.find_writable_before_ro:
    mov rdx,[r13+200]
    or rdx,[r13+232]
    jnz .find_readonly_begin
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .find_writable_before_ro
    jmp .data_ready
.find_readonly_begin:
    mov r13,[r15+DESCRIPTORS]
.find_ro:
    cmp qword ptr [r13+136],0
    jne .align_ro
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .find_ro
    jmp .data_ready
.align_ro:
    add rax,4095
    jc fail
    and rax,-4096
    mov [r15+0xa90],rax
.data_ready:
    mov r13,[r15+DESCRIPTORS]
.layout_data:
    add rax,[r13+160]
    jc fail
    mov rdx,[r13+160]
    not rdx
    and rax,rdx
    mov [r13+144],rax
    add rax,[r13+136]
    jc fail
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .layout_data
    // Layout nonempty writable sections only in the freestanding image.
    cmp qword ptr [r15+COMMON_COUNT],0
    jne .align_rw
    mov r13,[r15+DESCRIPTORS]
.find_rw:
    mov rdx,[r13+200]
    or rdx,[r13+232]
    jnz .align_rw
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .find_rw
    mov [r15+0xaa8],rax
    jmp .bounds
.align_rw:
    add rax,4095
    jc fail
    and rax,-4096
    mov [r15+0xaa0],rax
    mov r13,[r15+DESCRIPTORS]
.layout_rw_file:
    add rax,[r13+224]
    jc fail
    mov rdx,[r13+224]
    not rdx
    and rax,rdx
    mov [r13+208],rax
    add rax,[r13+200]
    jc fail
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .layout_rw_file
    mov [r15+0xaa8],rax
    mov r13,[r15+DESCRIPTORS]
.layout_bss:
    add rax,[r13+256]
    jc fail
    mov rdx,[r13+256]
    not rdx
    and rax,rdx
    mov [r13+240],rax
    add rax,[r13+232]
    jc fail
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .layout_bss
    xor ecx,ecx
.layout_common:
    cmp rcx,[r15+COMMON_COUNT]
    jae .bounds
    mov rsi,rcx
    shl rsi,5
    add rsi,[r15+COMMON_TABLE]
    mov rdx,[rsi+16]
    dec rdx
    add rax,rdx
    jc fail
    not rdx
    and rax,rdx
    mov [rsi+24],rax
    add rax,[rsi+8]
    jc fail
    inc rcx
    jmp .layout_common
.bounds:
    cmp byte ptr [r15+0xa68],0
    jne .large_bound
    cmp rax,255
    ja fail
    jmp .bound_ok
 .large_bound:
    cmp byte ptr [r15+0xa68],3
    jne .image_bound
    // BOUNDWR1 feeds the existing provider transaction. Its merged
    // ET_REL (including header) must fit that raw-object profile.
    mov edx,PROVIDER_FRAME_RAW_MAX-(rel_header_end-rel_header)
    cmp rax,rdx
    ja fail
    jmp .bound_ok
.image_bound:
    // Keep standalone ET_REL and ET_EXEC layout within the low-half
    // address/offset model; each relocation checks its actual width.
    movabs rdx,0x7fffffbff000
    cmp rax,rdx
    ja fail
.bound_ok:
    mov [r15+0xa60],rax
    mov rsi,rax
    cmp byte ptr [r15+0xa68],2
    cmove rsi,[r15+0xaa8] # BSS/COMMON are not file-backed or patchable.
    push rsi
    call .allocate
    mov r12,rax
    mov rsi,[rsp]
    // bts reads a full qword, round its allocation to complete words.
    add rsi,63
    shr rsi,6
    shl rsi,3
    call .allocate
    mov [r15+CLAIM_MAP],rax
    pop rsi
    add rsi,4096+40 # largest header plus BOUNDWR1 trailer
    call .allocate
    mov [r15+OUTPUT_MAP],rax
    mov r13,[r15+DESCRIPTORS]
.copy_all:
    mov rdi,r12
    add rdi,[r13+80]
    mov rsi,[r13+8]
    mov rcx,[r13+16]
    rep movsb
    mov rdi,r12
    add rdi,[r13+144]
    mov rsi,[r13+128]
    mov rcx,[r13+136]
    rep movsb
    mov rdi,r12
    add rdi,[r13+208]
    mov rsi,[r13+192]
    mov rcx,[r13+200]
    rep movsb
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .copy_all
    mov rdi,[r15+0xd70]
    mov rsi,rdi
    mov ecx,64
.chk:
    lodsb
    test al,al
    jz .checked
    cmp al,33
    jb fail
    cmp al,126
    ja fail
    loop .chk
    jmp fail
.checked:
    cmp ecx,64
    je fail
    call resolve
    cmp byte ptr [r15+0xa68],0
    je .legacy_entry
    push rcx
    mov rcx,[r15+DESCRIPTORS]
    cmp rax,[rcx+144]
    pop rcx
    jae fail
    mov [r15+0xa78],rax
    mov rdx,[r15+0xa88]
    mov [r15+0xa80],rdx
    jmp .entry_ok
.legacy_entry:
    test eax,eax
    jne fail
.entry_ok:
    mov r13,[r15+DESCRIPTORS]
.patch_all:
    call patch
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .patch_all
    cmp byte ptr [r15+0xa68],3
    je emit_rel
    cmp byte ptr [r15+0xa68],1
    je emit_rel
    cmp byte ptr [r15+0xa68],2
    je emit_exec
    mov r14,[r15+OUTPUT_MAP]
    mov rdi,r14
    movzx eax,byte ptr [r15+0xa60]
    lea rdx,[rip+hex]
    mov ebx,eax
    shr ebx,4
    and eax,15
    mov r8b,[rdx+rax]
    mov al,[rdx+rbx]
    stosb
    mov al,r8b
    stosb
    mov al,10
    stosb
    mov rsi,[r15+0xd70]
.ent:
    lodsb
    test al,al
    jz .entend
    stosb
    jmp .ent
.entend:
    mov al,10
    stosb
    mov rsi,r12
    mov rcx,[r15+0xa60]
    lea rdx,[rip+hex]
.he:
    lodsb
    movzx ebx,al
    shr ebx,4
    and eax,15
    mov r8b,[rdx+rax]
    mov al,[rdx+rbx]
    stosb
    mov al,r8b
    stosb
    loop .he
    mov al,10
    stosb
    mov rsi,r14
    mov rdx,rdi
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
    jmp quit
.allocate:
    test rsi,rsi
    jz fail
    mov eax,9
    xor edi,edi
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    syscall
    cmp rax,-4095
    jae fail
    ret
// r13 object descriptor; r14 returns the private, exact-size snapshot.
// Keep each mapping live until process exit because descriptors retain pointers.
load_obj:
    mov eax,2
    mov esi,0xa0800
    xor edx,edx
    syscall
    test rax,rax
    js fail
    push rax
    mov edi,eax
    sub rsp,144
    mov rsi,rsp
    mov eax,5
    syscall
    test rax,rax
    jne fail
    mov eax,[rsp+24]
    and eax,0xf000
    cmp eax,0x8000
    jne fail
    mov rsi,[rsp+48]
    cmp rsi,64
    jl fail
    movabs rax,0x1fffffffffffffff
    cmp rsi,rax
    ja fail
    mov [r13],rsi
    add rsp,144
    // Map anonymous storage, not the mutable original file.
    mov eax,9
    xor edi,edi
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    syscall
    cmp rax,-4095
    jae fail
    mov r14,rax
    pop rdi
    mov rsi,r14
    mov rdx,[r13]
.read:
    xor eax,eax
    syscall
    cmp rax,-4
    je .read
    test rax,rax
    jle fail
    add rsi,rax
    sub rdx,rax
    jnz .read
    // Exact length: reject growth, truncation and read errors.
    sub rsp,8
    mov rsi,rsp
    mov edx,1
.eof:
    xor eax,eax
    syscall
    cmp rax,-4
    je .eof
    test rax,rax
    jne fail
    add rsp,8
    mov eax,3
    syscall
    test rax,rax
    jne fail
    movabs rax,0x00010102464c457f
    cmp [r14],rax
    jne fail
    cmp dword ptr [r14+16],0x003e0001
    jne fail
    cmp dword ptr [r14+20],1
    jne fail
    cmp dword ptr [r14+52],64
    jne fail
    cmp word ptr [r14+58],64
    jne fail
    movzx ebx,word ptr [r14+60]
    // Ordinary ELF section count; SHN_LORESERVE and extended numbering are not ordinary counts.
    cmp ebx,0xff00
    jae fail
    cmp ebx,4
    jb fail
    mov rdx,rbx
    shl rdx,6
    mov rax,[r14+40]
    cmp rax,64
    jb fail
    test rax,7
    jnz fail
    call extent
    mov r9,rax
    mov [r13+88],r9
    mov [r13+96],rbx
    // Read the optional section-name table. Discard unwind metadata only
    // in an executable build with a validated exact section name.
    cmp byte ptr [r15+0xa68],2
    jb .init_sections
    movzx ecx,word ptr [r14+62]
    test ecx,ecx
    jz .init_sections
    cmp rcx,rbx
    jae fail
    shl rcx,6
    lea r10,[r9+rcx]
    cmp dword ptr [r10+4],3
    jne fail
    mov rax,[r10+24]
    mov rdx,[r10+32]
    call extent
    mov [r13+288],rax
    mov [r13+296],rdx
.init_sections:
    mov ebp,1
.sect:
    mov r10,rbp
    shl r10,6
    add r10,r9
    // Neither consumer offers stack unwinding across provider frames.
    // Other sections cannot resolve symbols into these discarded bytes.
    cmp dword ptr [r10+4],1
    jne .classify_section
    cmp qword ptr [r10+8],2
    jne .classify_section
    mov eax,[r10]
    lea rcx,[rax+10]
    cmp rcx,[r13+296]
    ja .classify_section
    add rax,[r13+288]
    movabs rcx,0x6d6172665f68652e
    cmp qword ptr [rax],rcx
    jne .classify_section
    cmp word ptr [rax+8],0x0065
    jne .classify_section
    cmp qword ptr [r13+312],0
    jne fail
    mov rax,[r10+24]
    mov rdx,[r10+32]
    call extent
    mov [r13+312],rbp
    jmp .next
.classify_section:
    mov eax,[r10+4]
    mov rcx,[r10+8]
    test cl,2
    jz .nonalloc
    cmp qword ptr [r10+32],0
    je .next
    cmp rcx,3
    je .rw
    cmp eax,1
    jne fail
    cmp rcx,2
    je .ro
    cmp rcx,6
    jne fail
    mov rax,[r10+48]
    dec rax
    cmp rax,15
    ja fail
    test rax,[r10+48]
    jnz fail
    mov [r13+120],rax
    cmp qword ptr [r13+8],0
    jne fail
    mov [r13+72],rbp
    mov rax,[r10+24]
    mov rdx,[r10+32]
    call extent
    mov [r13+8],rax
    mov [r13+16],rdx
    jmp .next
.ro:
    // Aligned, read-only PROGBITS; packed after both code sections.
    mov rax,[r10+48]
    dec rax
    cmp rax,15
    ja fail
    test rax,[r10+48]
    jnz fail
    mov [r13+160],rax
    cmp qword ptr [r13+128],0
    jne fail
    mov [r13+152],rbp
    mov rax,[r10+24]
    mov rdx,[r10+32]
    call extent
    mov [r13+128],rax
    mov [r13+136],rdx
    jmp .next
.rw:
    cmp byte ptr [r15+0xa68],2
    jb fail
    mov rax,[r10+48]
    dec rax
    cmp rax,15
    ja fail
    test rax,[r10+48]
    jnz fail
    cmp dword ptr [r10+4],8
    je .rw_bss
    cmp dword ptr [r10+4],1
    jne fail
    cmp qword ptr [r13+216],0
    jne fail
    mov [r13+224],rax
    mov [r13+216],rbp
    mov rax,[r10+24]
    mov rdx,[r10+32]
    call extent
    mov [r13+192],rax
    mov [r13+200],rdx
    jmp .next
.rw_bss:
    cmp qword ptr [r13+248],0
    jne fail
    mov [r13+256],rax
    mov [r13+248],rbp
    mov rax,[r10+32]
    mov [r13+232],rax
    jmp .next
.nonalloc:
    cmp eax,2
    je .sym
    cmp eax,4
    je .rela
    cmp eax,9
    je fail
    jmp .next
.sym:
    lea r8,[r13+24]
    jmp .rows
.rela:
    // Section indices may be forward references. Classify after all
    // allocatable sections and the symbol table have been validated.
    cmp qword ptr [r13+112],0
    je .save_first_rela
    cmp qword ptr [r13+168],0
    je .save_second_rela
    cmp qword ptr [r13+264],0
    je .save_third_rela
    cmp qword ptr [r13+304],0
    jne fail
    mov [r13+304],r10
    jmp .next
.save_third_rela:
    mov [r13+264],r10
    jmp .next
.save_second_rela:
    mov [r13+168],r10
    jmp .next
.save_first_rela:
    mov [r13+112],r10
    jmp .next
.rows:
    cmp qword ptr [r8],0
    jne fail
    cmp qword ptr [r10+56],24
    jne fail
    mov rax,[r10+24]
    mov rdx,[r10+32]
    call extent
    mov [r8],rax
    mov rax,rdx
    xor edx,edx
    mov ecx,24
    div rcx
    test edx,edx
    jnz fail
    mov [r8+8],rax
    mov [r13+104],rbp
    mov eax,[r10+40]
    test eax,eax
    jz fail
    cmp rax,rbx
    jae fail
    shl rax,6
    lea r11,[r9+rax]
    cmp dword ptr [r11+4],3
    jne fail
    mov rax,[r11+24]
    mov rdx,[r11+32]
    call extent
    test edx,edx
    jz fail
    mov [r13+40],rax
    add rax,rdx
    mov [r13+48],rax
    jmp .next
.next:
    inc ebp
    cmp ebp,ebx
    jb .sect
    cmp qword ptr [r13+8],0
    je fail
    cmp qword ptr [r13+32],1
    jb fail
    mov r10,[r13+112]
    call load_rela
    mov r10,[r13+168]
    call load_rela
    mov r10,[r13+264]
    call load_rela
    mov r10,[r13+304]
    jmp load_rela
load_rela:
    test r10,r10
    jz .loaded
    cmp qword ptr [r10+56],24
    jne fail
    mov ecx,[r10+40]
    cmp rcx,[r13+104]
    jne fail
    mov ecx,[r10+44]
    test ecx,ecx
    jz fail
    cmp rcx,[r13+312]
    je .check_discard_rows
    lea r8,[r13+56]
    cmp rcx,[r13+72]
    je .load_rela_rows
    cmp rcx,[r13+152]
    jne .load_rela_data
    cmp qword ptr [r13+136],0
    je fail
    lea r8,[r13+176]
    jmp .load_rela_rows
.load_rela_data:
    cmp rcx,[r13+216]
    jne fail
    cmp qword ptr [r13+200],0
    je fail
    lea r8,[r13+272]
.load_rela_rows:
    cmp qword ptr [r8],0
    jne fail
    mov rax,[r10+24]
    mov rdx,[r10+32]
    call extent
    mov [r8],rax
    mov rax,rdx
    xor edx,edx
    mov ecx,24
    div rcx
    test edx,edx
    jnz fail
    mov [r8+8],rax
.loaded:
    ret
.check_discard_rows:
    cmp qword ptr [r13+320],0
    jne fail
    mov [r13+320],r10
    mov rax,[r10+24]
    mov rdx,[r10+32]
    call extent
    mov rax,rdx
    xor edx,edx
    mov ecx,24
    div rcx
    test edx,edx
    jnz fail
    ret
extent:
    cmp rax,[r13]
    ja fail
    mov rsi,[r13]
    sub rsi,rax
    cmp rdx,rsi
    ja fail
    add rax,r14
    ret
// Count actual tentative rows before allocation. Dense slots preserve
// first-seen order; an independent load <= 1/2 exact-name index avoids a
// quadratic collector. Snapshots keep every validated name live.
collect_common:
    xor edx,edx
    mov r13,[r15+DESCRIPTORS]
.cc_count_object:
    mov rbp,[r13+24]
    mov r14,[r13+32]
    add rbp,24
    dec r14
.cc_count_symbol:
    test r14,r14
    jz .cc_count_next
    cmp word ptr [rbp+6],0xfff2
    jne .cc_count_skip
    add rdx,1
    jc fail
.cc_count_skip:
    add rbp,24
    dec r14
    jmp .cc_count_symbol
.cc_count_next:
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .cc_count_object
    test rdx,rdx
    jz .cc_return
    push rdx
    imul rsi,rdx,32
    jo fail
    call .allocate
    mov [r15+COMMON_TABLE],rax
    pop rdx
    add rdx,rdx
    jc fail
    mov esi,2
.cc_index_size:
    cmp rsi,rdx
    jae .cc_index_ready
    add rsi,rsi
    jc fail
    jmp .cc_index_size
.cc_index_ready:
    lea rax,[rsi-1]
    mov [r15+COMMON_MASK],rax
    imul rsi,rsi,8
    jo fail
    call .allocate
    mov [r15+COMMON_INDEX],rax
    mov r13,[r15+DESCRIPTORS]
.cc_object:
    mov rbp,[r13+24]
    mov r14,[r13+32]
    add rbp,24
    dec r14
.cc_symbol:
    test r14,r14
    jz .cc_next_object
    cmp word ptr [rbp+6],0xfff2
    jne .cc_next_symbol
    cmp byte ptr [r15+0xa68],2
    jb fail
    cmp byte ptr [rbp+4],0x11
    jne fail
    cmp byte ptr [rbp+5],0
    jne fail
    mov rdx,[rbp+8]
    lea rax,[rdx-1]
    cmp rax,15
    ja fail
    test rax,rdx
    jnz fail
    mov rdx,[rbp+16]
    test rdx,rdx
    jz fail
    mov eax,[rbp]
    add rax,[r13+40]
    cmp rax,[r13+48]
    jae fail
    cmp byte ptr [rax],0
    je fail
    mov r11,rax
    mov rsi,rax
.cc_name:
    cmp rsi,[r13+48]
    jae fail
    lodsb
    test al,al
    jz .cc_find
    jmp .cc_name
.cc_find:
    call common_find
    jnc .cc_merge
    inc qword ptr [r15+COMMON_COUNT]
    inc r10
    mov [rdx],r10 # 1-based dense index; zero marks empty
    mov [r9],r11
.cc_merge:
    mov rax,[rbp+16]
    cmp [r9+8],rax
    jbe .cc_size
    jmp .cc_align
.cc_size:
    mov [r9+8],rax
.cc_align:
    mov rax,[rbp+8]
    cmp [r9+16],rax
    jae .cc_next_symbol
    mov [r9+16],rax
.cc_next_symbol:
    add rbp,24
    dec r14
    jmp .cc_symbol
.cc_next_object:
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .cc_object
 .cc_return:
    ret
// r11 validated name; return dense r9 slot and r10 index;
// CF=1 if not found, rdx then points to the empty index bucket.
// Keep r8 (resolution priority) and caller's callee-saved registers.
common_find:
    movabs r10,0xcbf29ce484222325
    movabs rdx,0x100000001b3
    mov rsi,r11
.cf_hash:
    movzx eax,byte ptr [rsi]
    inc rsi
    test eax,eax
    jz .cf_hash_done
    xor r10,rax
    imul r10,rdx
    jmp .cf_hash
.cf_hash_done:
    and r10,[r15+COMMON_MASK]
.cf_slot:
    mov rdx,[r15+COMMON_INDEX]
    lea rdx,[rdx+r10*8]
    mov rax,[rdx]
    test rax,rax
    jz .cf_missing
    dec rax
    mov r9,rax
    shl r9,5
    add r9,[r15+COMMON_TABLE]
    mov rsi,r11
    mov rdi,[r9]
.cf_compare:
    lodsb
    scasb
    jne .cf_next
    test al,al
    jnz .cf_compare
    mov r10,[rdx]
    dec r10
    clc
    ret
.cf_next:
    inc r10
    and r10,[r15+COMMON_MASK]
    jmp .cf_slot
.cf_missing:
    mov r10,[r15+COMMON_COUNT]
    mov r9,r10
    shl r9,5
    add r9,[r15+COMMON_TABLE]
    stc
    ret

// Exact ELF st_size for SIZE relocations: never infer a size from the
// remainder of the section or use the definition's address.
// rsi = selected symbol row, rdx = containing section extent.
record_size:
    cmp byte ptr [r15+0xad1],32
    je .rs_check
    cmp byte ptr [r15+0xad1],33
    jne .rs_done
.rs_check:
    // Visibility and binding have already been checked at symbol selection.
    movzx ecx,byte ptr [rsi+4]
    and ecx,15
    cmp ecx,2
    ja fail
    sub rdx,[rsi+8]
    jc fail
    cmp [rsi+16],rdx
    ja fail
    mov rdx,[rsi+16]
    mov [r15+0xad8],rdx
.rs_done:
    ret

// rdi validated NUL-terminated name; strong > common > default-visible weak.
// ELF candidate reads are bounded by each object's actual string table.
// Public ABI entry and dynamic import profiles remain independent.
// First weak in object/symbol order wins when no strong definition exists.
resolve:
    push r13
    push r14
    push rbp
    push rbx
    mov r11,rdi
    mov r10,-1
    xor r8d,r8d
    mov byte ptr [r15+0xad2],0
    mov r13,[r15+DESCRIPTORS]
.ob:
    mov rbp,[r13+24]
    mov r14,[r13+32]
    add rbp,24
    dec r14
.si:
    test r14,r14
    jz .nextob
    movzx eax,byte ptr [rbp+4]
    shr eax,4
    cmp eax,1
    je .binding_candidate
    cmp eax,2
    jne .nextsi
.binding_candidate:
    mov r9d,eax
    cmp word ptr [rbp+6],0
    je .nextsi
.candidate:
    mov eax,[rbp]
    add rax,[r13+40]
    cmp rax,[r13+48]
    jae fail
    mov rsi,rax
    mov rdi,r11
.eq:
    cmp rsi,[r13+48]
    jae fail
    lodsb
    scasb
    jne .nextsi
    test al,al
    jz .found
    jmp .eq
.found:
    // Reject matching unsupported definitions; SHN_ABS constants are
    // distinct from image addresses and cannot supply the ABI entry.
    movzx eax,word ptr [rbp+6]
    cmp eax,0xfff2
    je .common_definition
    cmp eax,0xfff1
    je .abs_definition
    cmp rax,[r13+72]
    je .supported_definition
    cmp rax,[r13+152]
    je .supported_definition
    cmp rax,[r13+216]
    je .supported_definition
    cmp rax,[r13+248]
    jne fail
    jmp .supported_definition
.abs_definition:
    cmp byte ptr [r15+0xab8],1
    jne fail
    cmp qword ptr [r15+0xac8],0
    jne fail
    cmp byte ptr [rbp+5],0
    jne fail
    movzx eax,byte ptr [rbp+4]
    and eax,15
    cmp eax,1
    ja fail
    jmp .supported_definition
.common_definition:
    // This branch is reached only for SHN_COMMON; the collector already
    // validated all declarations. Preserve a winning strong definition.
    cmp r8d,1
    je .nextsi
    cmp r8d,3
    je .nextsi
    call common_find
    jc fail
    mov r10,[r9+24]
    mov rdx,[r9+8]
    mov [r15+0xad8],rdx
    mov r8d,3
    mov byte ptr [r15+0xad2],0
    jmp .nextsi
.supported_definition:
    // Ignore later weak definitions when another candidate has won.
    // Reject duplicate strong definitions even when a weak preceded them.
    cmp r9d,2
    jne .strong_definition
    cmp byte ptr [rbp+5],0
    jne fail
    movzx eax,byte ptr [rbp+4]
    and eax,15
    cmp eax,2
    ja fail
    test r8d,r8d
    jnz .nextsi
    jmp .select_definition
.strong_definition:
    // A non-preemptible strong definition can participate in a fully
    // static image. Do not silently export it as an ABI entry or use it
    // in the dynamic import path. INTERNAL and reserved bits stay rejected.
    cmp byte ptr [rbp+5],0
    je .strong_visibility_ok
    cmp byte ptr [rbp+5],2
    je .strong_nondefault
    cmp byte ptr [rbp+5],3
    jne fail
.strong_nondefault:
    cmp byte ptr [r15+0xab8],1
    jne fail
    cmp qword ptr [r15+0xac8],0
    jne fail
    movzx eax,byte ptr [rbp+4]
    and eax,15
    cmp eax,2
    ja fail
.strong_visibility_ok:
    cmp r8d,1
    je fail
.select_definition:
    mov r8d,r9d
    movzx eax,word ptr [rbp+6]
    mov r10,[rbp+8]
    mov byte ptr [r15+0xad2],0
    cmp eax,0xfff1
    je .found_absolute
    cmp rax,[r13+72]
    jne .found_ro
    cmp r10,[r13+16]
    jae fail
    mov rsi,rbp
    mov rdx,[r13+16]
    call record_size
    mov rdx,[r13+16]
    sub rdx,r10
    mov rcx,[rbp+16]
    test rcx,rcx
    jz .infer_extent
    cmp rcx,rdx
    ja fail
    mov rdx,rcx
.infer_extent:
    mov [r15+0xa88],rdx
    add r10,[r13+80]
    jmp .nextsi
.found_absolute:
    mov byte ptr [r15+0xad2],1
    mov rdx,[rbp+16]
    mov [r15+0xad8],rdx
    jmp .nextsi
.found_ro:
    cmp rax,[r13+152]
    jne .found_rw
    cmp r10,[r13+136]
    jae fail
    mov rsi,rbp
    mov rdx,[r13+136]
    call record_size
    add r10,[r13+144]
    jmp .nextsi
.found_rw:
    cmp rax,[r13+216]
    jne .found_bss
    cmp r10,[r13+200]
    jae fail
    mov rsi,rbp
    mov rdx,[r13+200]
    call record_size
    add r10,[r13+208]
    jmp .nextsi
.found_bss:
    cmp r10,[r13+232]
    jae fail
    mov rsi,rbp
    mov rdx,[r13+232]
    call record_size
    add r10,[r13+240]
.nextsi:
    add rbp,24
    dec r14
    jmp .si
.nextob:
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .ob
    test r8d,r8d
    jnz .resolved
    cmp byte ptr [r15+0xab8],1
    jne fail
.resolved:
    // The ABI entry still requires a strong named definition. Weak
    // definitions are eligible only as relocation targets, never entrypoints.
    cmp byte ptr [r15+0xab8],0
    jne .return_resolution
    cmp r8d,1
    jne fail
.return_resolution:
    mov rax,r10
    pop rbx
    pop rbp
    pop r14
    pop r13
    ret
patch:
    mov byte ptr [r15+0xa98],0
    mov r14,[r13+56]
    mov rbp,[r13+64]
    call .rec
    mov byte ptr [r15+0xa98],1
    mov r14,[r13+176]
    mov rbp,[r13+184]
    call .rec
    mov byte ptr [r15+0xa98],2
    mov r14,[r13+272]
    mov rbp,[r13+280]
.rec:
    test rbp,rbp
    jz .patched
    mov ebx,[r14+8]
    cmp ebx,2
    je .kind
    cmp ebx,24
    je .kind
    cmp ebx,12
    je .kind
    cmp ebx,13
    je .kind
    cmp ebx,14
    je .kind
    cmp ebx,15
    je .kind
    cmp ebx,1
    je .kind
    cmp ebx,10
    je .kind
    cmp ebx,11
    je .kind
    cmp ebx,32
    je .kind
    cmp ebx,33
    je .kind
    cmp byte ptr [r15+0xa98],0
    jne fail
    cmp ebx,4
    je .kind
    cmp ebx,41
    je .kind
    cmp ebx,9
    je .kind
    cmp ebx,42
    je .kind
    cmp ebx,22
    jne fail
    jmp .kind
.kind:
    mov byte ptr [r15+0xad0],0
    mov byte ptr [r15+0xad2],0
    mov byte ptr [r15+0xad1],bl
    mov rbx,[r14]
    mov rax,[r13+16]
    cmp byte ptr [r15+0xa98],0
    je .place_size
    mov rax,[r13+136]
    cmp byte ptr [r15+0xa98],1
    je .place_size
    mov rax,[r13+200]
.place_size:
    cmp rbx,rax
    ja fail
    sub rax,rbx
    mov edx,1
    cmp byte ptr [r15+0xad1],14
    je .check_patch_extent
    cmp byte ptr [r15+0xad1],15
    je .check_patch_extent
    mov edx,2
    cmp byte ptr [r15+0xad1],12
    je .check_patch_extent
    cmp byte ptr [r15+0xad1],13
    je .check_patch_extent
    mov edx,4
    cmp byte ptr [r15+0xad1],24
    je .wide_place
    cmp byte ptr [r15+0xad1],33
    je .wide_place
    cmp byte ptr [r15+0xad1],1
    jne .check_patch_extent
.wide_place:
    mov edx,8
.check_patch_extent:
    cmp rax,rdx
    jb fail
    cmp byte ptr [r15+0xad1],41
    je .got_branch
    cmp byte ptr [r15+0xad1],9
    je .got_plain
    cmp byte ptr [r15+0xad1],22
    je .got_mov
    cmp byte ptr [r15+0xad1],42
    jne .addressed_patch
    jmp .got_mov
.got_plain:
    // The relocation alone does not distinguish GOT loads from transfers.
    // Inspect the original instruction and keep the private input untouched.
    cmp rbx,2
    jb fail
    mov rax,[r13+8]
    cmp word ptr [rax+rbx-2],0x15ff
    je .got_plain_branch
    cmp word ptr [rax+rbx-2],0x25ff
    je .got_plain_branch
    mov byte ptr [r15+0xad1],42
    jmp .got_mov
.got_plain_branch:
    mov byte ptr [r15+0xad1],41
    jmp .got_branch
.got_mov:
    cmp rbx,3
    jb fail
    cmp qword ptr [r14+16],-4
    jne fail
    // Check the original instruction, not a copy modified by another relocation.
    mov rax,[r13+8]
    mov dl,[rax+rbx-3]
    and dl,0xfb
    cmp dl,0x48
    jne fail
    cmp byte ptr [rax+rbx-2],0x8b
    jne fail
    mov dl,[rax+rbx-1]
    and dl,0xc7
    cmp dl,5
    jne fail
    jmp .check_placeholder
.got_branch:
    cmp rbx,2
    jb fail
    cmp qword ptr [r14+16],-4
    jne fail
    mov rax,[r13+8]
    cmp word ptr [rax+rbx-2],0x15ff
    je .check_placeholder
    cmp word ptr [rax+rbx-2],0x25ff
    jne fail
.check_placeholder:
    cmp dword ptr [rax+rbx],0
    jne fail
.addressed_patch:
    cmp byte ptr [r15+0xa98],0
    jne .ro_place
    add rbx,[r13+80]
    jmp .patch_symbol
.ro_place:
    cmp byte ptr [r15+0xa98],1
    jne .rw_place
    add rbx,[r13+144]
    jmp .patch_symbol
.rw_place:
    add rbx,[r13+208]
.patch_symbol:
    mov eax,[r14+12]
    test eax,eax
    jz fail
    cmp rax,[r13+32]
    jae fail
    imul rax,rax,24
    add rax,[r13+24]
    cmp byte ptr [rax+5],0
    je .reference_visibility_ok
    cmp byte ptr [rax+5],2
    je .reference_nondefault
    cmp byte ptr [rax+5],3
    jne fail
.reference_nondefault:
    cmp qword ptr [r15+0xac8],0
    jne fail
    cmp byte ptr [rax+4],0x10
    jb fail
    cmp byte ptr [rax+4],0x12
    ja fail
    cmp word ptr [rax+6],0xfff1
    jae fail
.reference_visibility_ok:
    movzx ecx,word ptr [rax+6]
    test ecx,ecx
    jz .named
    cmp ecx,0xfff2
    je .common_reference
    cmp ecx,0xfff1
    je .abs_reference
    cmp rcx,[r13+72]
    je .local_check
    cmp rcx,[r13+152]
    je .local_check
    cmp rcx,[r13+216]
    je .local_check
    cmp rcx,[r13+248]
    jne fail
.local_check:
    movzx ecx,byte ptr [rax+4]
    test cl,0xf0
    jnz .named
    mov rsi,rax
    movzx ecx,word ptr [rax+6]
    mov rax,[rax+8]
    cmp rcx,[r13+72]
    jne .local_ro
    cmp rax,[r13+16]
    jae fail
    mov rdx,[r13+16]
    call record_size
    add rax,[r13+80]
    jmp .target
.local_ro:
    cmp rcx,[r13+152]
    jne .local_rw
    cmp rax,[r13+136]
    jae fail
    mov rdx,[r13+136]
    call record_size
    add rax,[r13+144]
    jmp .target
.local_rw:
    cmp rcx,[r13+216]
    jne .local_bss
    cmp rax,[r13+200]
    jae fail
    mov rdx,[r13+200]
    call record_size
    add rax,[r13+208]
    jmp .target
.local_bss:
    cmp rax,[r13+232]
    jae fail
    mov rdx,[r13+232]
    call record_size
    add rax,[r13+240]
    jmp .target
.abs_reference:
    cmp qword ptr [r15+0xac8],0
    jne fail
    movzx ecx,byte ptr [rax+4]
    test cl,0xf0
    jnz .named
    and ecx,15
    cmp ecx,1
    ja fail
    mov byte ptr [r15+0xad2],1
    mov rdx,[rax+16]
    mov [r15+0xad8],rdx
    mov rax,[rax+8]
    jmp .target
.common_reference:
    cmp byte ptr [rax+4],0x11
    jne fail
.named:
    cmp byte ptr [rax+4],0x10
    jb fail
    cmp byte ptr [rax+4],0x1f
    jbe .named_binding_ok
    cmp byte ptr [rax+4],0x22
    ja fail
.named_binding_ok:
    mov edi,[rax]
    add rdi,[r13+40]
    cmp rdi,[r13+48]
    jae fail
    mov rsi,rdi
.terminated:
    cmp rsi,[r13+48]
    jae fail
    lodsb
    test al,al
    jz .lookup
    jmp .terminated
.lookup:
    mov byte ptr [r15+0xab8],1
    call resolve
    mov byte ptr [r15+0xab8],0
    cmp byte ptr [r15+0xad2],1
    je .target
    cmp rax,-1
    jne .target
    mov eax,[r14+12]
    imul rax,rax,24
    add rax,[r13+24]
    cmp word ptr [rax+6],0
    jne fail
    // Non-default references must be provided by the static link set.
    cmp byte ptr [rax+5],0
    jne fail
    mov dl,[rax+4]
    cmp dl,0x20
    jb .dynamic_undefined
    // For dynamic weak symbols, preserve canonical GOT pointer loads
    // for weak GLOB_DAT rather than statically collapsing them to zero.
    cmp qword ptr [rax+8],0
    jne fail
    cmp qword ptr [rax+16],0
    jne fail
    cmp qword ptr [r15+0xac8],0
    jne .dynamic_undefined
    // Static-only optional zero handling remains unchanged.
    cmp byte ptr [r15+0xa68],0
    je fail
    cmp byte ptr [r11],0
    je fail
    cmp qword ptr [rax+8],0
    jne fail
    cmp qword ptr [rax+16],0
    jne fail
    cmp byte ptr [r15+0xad1],42
    je .weak_got_load
    cmp byte ptr [r15+0xad1],32
    je .weak_size
    cmp byte ptr [r15+0xad1],33
    je .weak_size
    cmp byte ptr [r15+0xad1],1
    je .weak_absolute
    cmp byte ptr [r15+0xad1],10
    je .weak_absolute
    cmp byte ptr [r15+0xad1],11
    je .weak_absolute
    cmp byte ptr [r15+0xad1],12
    je .weak_absolute
    cmp byte ptr [r15+0xad1],14
    je .weak_absolute
    // Only data-section PC32/PC64 can express a fixed-address weak zero.
    cmp byte ptr [r15+0xa68],2
    jne fail
    cmp byte ptr [r15+0xa98],0
    je fail
    cmp byte ptr [r15+0xad1],2
    je .weak_pc
    cmp byte ptr [r15+0xad1],24
    jne fail
    jmp .weak_pc
.weak_got_load:
    // .got_mov already verified the full original REX/MOV/ModRM,
    // addend -4 and zero displacement. Claim all seven bytes before
    // replacing it by REX.W C7 /0 r64, imm32(0). No image base needed.
    mov byte ptr [r15+0xad0],2
    xor eax,eax
    mov edx,4
    jmp .claim_patch
.weak_pc:
    mov rax,-0x401000
    jmp .addend
.weak_size:
    xor eax,eax
    jmp .size_value
.weak_absolute:
    xor eax,eax
    jmp .absolute_value
.dynamic_undefined:
    cmp byte ptr [r15+0xad1],32
    je fail
    cmp byte ptr [r15+0xad1],33
    je fail
    // A dynamic absolute address is installed by the loader
    // in initialized RW, not in text/RO. Nonzero addends are data only.
    cmp byte ptr [r15+0xad1],1
    jne .dyn_pc_reference
    cmp byte ptr [r15+0xa98],2
    jne fail
    cmp qword ptr [r14+16],0x7fffffff
    ja fail
    test bl,7
    jnz fail
    cmp qword ptr [r12+rbx],0
    jne fail
    jmp .dyn_match_begin
.dyn_pc_reference:
    cmp byte ptr [r15+0xa98],0
    jne fail
    cmp qword ptr [r14+16],-4
    jne fail
.dyn_match_begin:
    xor r10d,r10d
.dyn_match:
    cmp r10,[r15+0xac8]
    jae fail
    mov rsi,r11
    mov rdi,[r15+IMPORT_NAMES]
    mov rdi,[rdi+r10*8]
    xor r8d,r8d
    cmp byte ptr [rdi],'&'
    je .dyn_weak_call_prefix
    cmp byte ptr [rdi],':'
    je .dyn_copy1_prefix
    cmp byte ptr [rdi],';'
    je .dyn_copy2_prefix
    cmp byte ptr [rdi],'^'
    je .dyn_copy4_prefix
    cmp byte ptr [rdi],'%'
    je .dyn_copy8_prefix
    cmp byte ptr [rdi],'~'
    je .dyn_tls_prefix
    cmp byte ptr [rdi],'+'
    je .dyn_plus
    cmp byte ptr [rdi],'?'
    je .dyn_question
    cmp byte ptr [rdi],'!'
    jne .dyn_compare
    inc r8d
.dyn_question:
    inc r8d
.dyn_plus:
    inc r8d
    inc rdi
    jmp .dyn_compare
.dyn_weak_call_prefix:
    mov r8d,7
    inc rdi
    jmp .dyn_compare
.dyn_copy1_prefix:
    mov r8d,8
    inc rdi
    jmp .dyn_compare
.dyn_copy2_prefix:
    mov r8d,9
    inc rdi
    jmp .dyn_compare
.dyn_copy4_prefix:
    mov r8d,5
    inc rdi
    jmp .dyn_compare
.dyn_copy8_prefix:
    mov r8d,6
    inc rdi
    jmp .dyn_compare
.dyn_tls_prefix:
    mov r8d,4
    inc rdi
.dyn_compare:
    call same_import
    test eax,eax
    jnz .dyn_found
    inc r10
    jmp .dyn_match
.dyn_found:
    cmp r8d,7
    je .dyn_weak_call
    cmp r8d,5
    jae .dyn_copy
    cmp r8d,4
    je .dyn_tls
    cmp byte ptr [r15+0xad1],22
    je fail
    cmp r8d,2
    je .dyn_weak_pointer
    cmp r8d,3
    je .dyn_func_pointer
    test r8d,r8d
    jnz .dyn_object
    cmp dl,0x10
    je .dyn_function
    cmp dl,0x12
    jne fail
    jmp .dyn_function
.dyn_copy:
    cmp dl,0x10
    je .copy_type
    cmp dl,0x11
    jne fail
.copy_type:
    cmp byte ptr [r15+0xad1],1
    je .dyn_absolute_data
    cmp byte ptr [r15+0xad1],42
    jne .copy_direct
    // The validated GOT load can use LEA of the fixed COPY slot.
    // Mark it separately so the entire instruction is claimed first.
    mov byte ptr [r15+0xad1],45
    jmp .dyn_record_pointer
.copy_direct:
    cmp byte ptr [r15+0xad1],2
    jne fail
    mov rdx,[r14]
    cmp rdx,2
    jb fail
    mov rax,[r13+8]
    add rax,rdx
    cmp dword ptr [rax],0
    jne fail
    mov cl,[rax-1]
    and cl,0xc7
    cmp cl,5
    jne fail
    // COPY1 uses 8a/88, COPY2 uses 66 8b/89. For narrow loads
    // accept canonical MOVZX/MOVSX (0f b6/be or b7/bf) too.
    cmp r8d,8
    jae .copy_narrow
    cmp rdx,3
    jb .copy_no_rex
    mov cl,[rax-3]
    and cl,0xfb
    cmp cl,0x48
    je .copy_rex64
    cmp cl,0x40
    je .copy_rex32
    cmp byte ptr [rax-3],0x66
    je fail
    mov cl,[rax-3]
    and cl,0xf0
    cmp cl,0x40
    je fail
.copy_no_rex:
    cmp r8d,5
    jne fail
    mov byte ptr [r15+0xad1],44
    jmp .copy_mov
.copy_rex32:
    cmp r8d,5
    jne fail
    cmp rdx,4
    jb .copy_rex32_ok
    cmp byte ptr [rax-4],0x66
    je fail
.copy_rex32_ok:
    mov byte ptr [r15+0xad1],43
    jmp .copy_mov
.copy_rex64:
    mov byte ptr [r15+0xad1],43
    cmp byte ptr [rax-2],0x8d
    je .dyn_record_pointer
    cmp r8d,6
    jne fail
.copy_mov:
    cmp byte ptr [rax-2],0x8b
    je .dyn_record_pointer
    cmp byte ptr [rax-2],0x89
    jne fail
    jmp .dyn_record_pointer
.copy_narrow:
    // LEA computes an address, independent of object size.
    cmp byte ptr [rax-2],0x8d
    jne .copy_narrow_mov
    cmp rdx,3
    jb fail
    mov cl,[rax-3]
    and cl,0xfb
    cmp cl,0x48
    jne fail
    jmp .copy_claim3
.copy_narrow_mov:
    cmp r8d,8
    jne .copy_word
    cmp byte ptr [rax-2],0x8a
    je .copy_byte_mov
    cmp byte ptr [rax-2],0x88
    je .copy_byte_mov
    cmp byte ptr [rax-2],0xb6
    je .copy_extend
    cmp byte ptr [rax-2],0xbe
    jne fail
    jmp .copy_extend
.copy_word:
    cmp byte ptr [rax-2],0xb7
    je .copy_extend
    cmp byte ptr [rax-2],0xbf
    je .copy_extend
    cmp byte ptr [rax-2],0x8b
    je .copy_word_mov
    cmp byte ptr [rax-2],0x89
    jne fail
.copy_word_mov:
    cmp rdx,3
    jb fail
    cmp byte ptr [rax-3],0x66
    je .copy_claim3
    cmp rdx,4
    jb fail
    cmp byte ptr [rax-4],0x66
    jne fail
    mov cl,[rax-3]
    and cl,0xfb
    cmp cl,0x40
    jne fail
    jmp .copy_claim4
.copy_byte_mov:
    cmp rdx,3
    jb .copy_claim2
    mov cl,[rax-3]
    and cl,0xfb
    cmp cl,0x40
    je .copy_claim3
    mov cl,[rax-3]
    and cl,0xf0
    cmp cl,0x40
    je fail
    cmp byte ptr [rax-3],0x66
    je fail
    jmp .copy_claim2
.copy_extend:
    cmp rdx,3
    jb fail
    cmp byte ptr [rax-3],0x0f
    jne fail
    cmp rdx,4
    jb .copy_claim3
    mov cl,[rax-4]
    and cl,0xf3
    cmp cl,0x40
    je .copy_claim4
    mov cl,[rax-4]
    and cl,0xf0
    cmp cl,0x40
    je fail
    cmp byte ptr [rax-4],0x66
    je fail
    jmp .copy_claim3
.copy_claim2:
    mov byte ptr [r15+0xad1],44
    jmp .dyn_record_pointer
.copy_claim3:
    mov byte ptr [r15+0xad1],43
    jmp .dyn_record_pointer
.copy_claim4:
    mov byte ptr [r15+0xad1],46
    jmp .dyn_record_pointer
.dyn_tls:
    // Initial-exec TLS: a RIP-relative MOV of a loader TPOFF64 slot.
    // Do not allow TLS references to silently turn into ordinary GOT loads.
    cmp byte ptr [r15+0xad1],22
    jne fail
    cmp dl,0x16
    je .dyn_tls_kind
    cmp dl,0x10
    jne fail
.dyn_tls_kind:
    mov byte ptr [r15+0xad1],42
    jmp .dyn_pointer_kind
.dyn_weak_call:
    cmp dl,0x20
    je .dyn_weak_call_kind
    cmp dl,0x22
    jne fail
.dyn_weak_call_kind:
    cmp byte ptr [r15+0xad1],1
    je .dyn_typed_weak_absolute
    cmp byte ptr [r15+0xad1],42
    je .dyn_pointer_kind
    // Guarded direct transfers and pointer tests share the weak GLOB_DAT
    // slot. The loader may leave it null; callers must test before use.
    jmp .dyn_function
.dyn_func_pointer:
    cmp dl,0x10
    je .dyn_func_pointer_kind
    cmp dl,0x12
    jne fail
.dyn_func_pointer_kind:
    cmp byte ptr [r15+0xad1],42
    je .dyn_pointer_kind
    cmp byte ptr [r15+0xad1],1
    je .dyn_absolute_pointer
.dyn_function:
    cmp byte ptr [r15+0xad1],41
    je .dyn_function_marker
    cmp byte ptr [r15+0xad1],4
    je .dyn_opcode
    cmp byte ptr [r15+0xad1],2
    jne fail
.dyn_opcode:
    mov rdx,[r14]
    cmp rdx,1
    jb fail
    add rdx,[r13+8]
    cmp byte ptr [rdx-1],0xe8
    je .dyn_placeholder
    cmp byte ptr [rdx-1],0xe9
    jne fail
.dyn_placeholder:
    cmp dword ptr [rdx],0
    jne fail
.dyn_function_marker:
    cmp r8d,3
    je .dyn_combined_marker
    cmp r8d,7
    je .dyn_combined_marker
    lea rsi,[rip+dyn_stub_one]
    jmp .dyn_emit
.dyn_object:
    cmp dl,0x10
    je .dyn_object_kind
    cmp dl,0x11
    jne fail
    jmp .dyn_object_kind
.dyn_weak_pointer:
    cmp dl,0x20
    jb fail
    cmp dl,0x22
    ja fail
    cmp byte ptr [r15+0xad1],1
    je .dyn_typed_weak_absolute
    jmp .dyn_pointer_kind
.dyn_typed_weak_absolute:
    // Untyped weak pointer cells are not accepted. Typed weak imports use
    // the same marker as GOT loads; the final loader may write zero.
    cmp dl,0x21
    jb fail
    cmp dl,0x22
    ja fail
    jmp .dyn_absolute_pointer
.dyn_object_kind:
    cmp byte ptr [r15+0xad1],1
    je .dyn_absolute_pointer
    jmp .dyn_pointer_kind
.dyn_absolute_pointer:
    // A positive tagged offset from the same private RX marker to
    // the later RW slot. Claim the original eight-byte patch once.
    // Carry a bounded data addend in the previously zero slot; the
    // loader writer validates its range and clears it before emitting RELA.
    cmp r8d,1
    je .dyn_absolute_data
    cmp qword ptr [r14+16],0
    jne fail
.dyn_absolute_data:
    mov rax,[r15+IMPORT_OFFSETS]
    mov rax,[rax+r10*8]
    mov rdi,r12
    add rdi,rax
    movzx ecx,word ptr [rdi+18]
    cmp ecx,32
    jae fail
    mov rdx,rbx
    sub rdx,rax
    jbe fail
    cmp rdx,0x40000000
    jae fail
    or edx,0x40000000
    mov [rdi+20+rcx*4],edx
    inc word ptr [rdi+18]
    lea rsi,[rip+dyn_data_one]
    call emit_import_marker
    mov rax,[r14+16]
    mov edx,8
    jmp .claim_patch
.dyn_pointer_kind:
    // The canonical RIP-relative MOV was validated above. Preserve it
    // for the final dynamic GOT fixup (do not relax it to LEA).
    cmp byte ptr [r15+0xad1],42
    jne fail
.dyn_record_pointer:
    mov byte ptr [r15+0xad0],1
    mov rax,[r15+IMPORT_OFFSETS]
    mov rax,[rax+r10*8]
    mov rdi,r12
    add rdi,rax
    movzx ecx,word ptr [rdi+18]
    cmp ecx,32
    jae fail
    mov rdx,rbx
    sub rdx,rax
    mov [rdi+20+rcx*4],edx
    inc word ptr [rdi+18]
.dyn_combined_marker:
    lea rsi,[rip+dyn_data_one]
.dyn_emit:
    mov rax,[r15+IMPORT_OFFSETS]
    mov rax,[rax+r10*8]
    mov rdi,r12
    add rdi,rax
    call emit_import_marker
.target:
    cmp byte ptr [r15+0xad1],22
    je fail
    cmp byte ptr [r15+0xad1],32
    je .symbol_size
    cmp byte ptr [r15+0xad1],33
    je .symbol_size
    cmp byte ptr [r15+0xad2],1
    je .absolute_constant
    cmp byte ptr [r15+0xad1],4
    je .branch_target
    cmp byte ptr [r15+0xad1],41
    jne .addend
.branch_target:
    // PLT32 and GOTPCRELX control transfers must target code.
    push rcx
    mov rcx,[r15+DESCRIPTORS]
    cmp rax,[rcx+144]
    pop rcx
    jae fail
.addend:
    cmp byte ptr [r15+0xad1],1
    je .absolute
    cmp byte ptr [r15+0xad1],10
    je .absolute
    cmp byte ptr [r15+0xad1],11
    je .absolute
    cmp byte ptr [r15+0xad1],12
    je .absolute
    cmp byte ptr [r15+0xad1],14
    je .absolute
    // S and P are bounded image offsets, so their subtraction cannot overflow.
    sub rax,rbx
    cmp byte ptr [r15+0xad1],24
    je .pc64
    cmp byte ptr [r15+0xad1],13
    je .pc16
    cmp byte ptr [r15+0xad1],15
    je .pc8
    movsxd rdx,dword ptr [r14+16]
    cmp rdx,[r14+16]
    jne fail
    add rax,rdx
    movsxd rdx,eax
    cmp rax,rdx
    jne fail
    mov edx,4
    jmp .claim_patch
.pc16:
    add rax,[r14+16]
    jo fail
    movsx rdx,ax
    cmp rax,rdx
    jne fail
    mov edx,2
    jmp .claim_patch
.pc8:
    add rax,[r14+16]
    jo fail
    movsx rdx,al
    cmp rax,rdx
    jne fail
    mov edx,1
    jmp .claim_patch
.pc64:
    add rax,[r14+16]
    jo fail
    mov edx,8
    jmp .claim_patch
.symbol_size:
    mov rax,[r15+0xad8]
.size_value:
    // Z+A is independent of image base. Signed addend with unsigned result.
    // Reject underflow and SIZE32 truncation; SIZE64 preserves all 64 bits.
    mov rdx,[r14+16]
    test rdx,rdx
    js .size_negative
    add rax,rdx
    jc fail
    jmp .size_width
.size_negative:
    add rax,rdx
    jnc fail
.size_width:
    mov edx,8
    cmp byte ptr [r15+0xad1],33
    je .claim_patch
    mov edx,eax
    cmp rax,rdx
    jne fail
    mov edx,4
    jmp .claim_patch
.absolute_constant:
    // A true SHN_ABS constant is independent of the image base, including
    // in ET_REL output. Reject PC/GOT/control targets; preserve all 64 bits.
    cmp byte ptr [r15+0xad1],1
    je .constant_add
    cmp byte ptr [r15+0xad1],10
    je .constant_add
    cmp byte ptr [r15+0xad1],12
    je .absolute_value
    cmp byte ptr [r15+0xad1],14
    je .absolute_value
    cmp byte ptr [r15+0xad1],11
    jne fail
.constant_add:
    mov rdx,[r14+16]
    test rdx,rdx
    js .constant_negative
    add rax,rdx
    jc fail
    jmp .absolute_width
.constant_negative:
    add rax,rdx
    jnc fail
    jmp .absolute_width
.absolute:
    // A resolved address is valid only in the final, fixed-base ELF.
    // Unlike unresolved static weak zero, an address in a relocatable
    // provider carrier cannot be baked in before its load address exists.
    cmp byte ptr [r15+0xa68],2
    jne fail
    add rax,0x401000
.absolute_value:
    add rax,[r14+16]
    jo fail
.absolute_width:
    mov edx,8
    cmp byte ptr [r15+0xad1],1
    je .claim_patch
    cmp byte ptr [r15+0xad1],12
    je .absolute16_width
    cmp byte ptr [r15+0xad1],14
    je .absolute8_width
    mov edx,eax
    cmp byte ptr [r15+0xad1],10
    je .absolute32_range
    movsxd rdx,eax
.absolute32_range:
    cmp rdx,rax
    jne fail
    mov edx,4
    jmp .claim_patch
.absolute16_width:
    // Accept exactly the zero- or sign-extended 16-bit representation.
    // Values outside [-32768,65535] must not silently truncate.
    movzx edx,ax
    cmp rdx,rax
    je .absolute16_ok
    movsx rdx,ax
    cmp rdx,rax
    jne fail
.absolute16_ok:
    mov edx,2
    jmp .claim_patch
.absolute8_width:
    movzx edx,al
    cmp rdx,rax
    je .absolute8_ok
    movsx rdx,al
    cmp rdx,rax
    jne fail
.absolute8_ok:
    mov edx,1
.claim_patch:
    mov rcx,rbx
    lea rsi,[rbx+rdx]
    cmp byte ptr [r15+0xad1],46
    je .claim_four
    cmp byte ptr [r15+0xad1],42
    je .claim_rex
    cmp byte ptr [r15+0xad1],43
    je .claim_rex
    cmp byte ptr [r15+0xad1],45
    je .claim_rex
    cmp byte ptr [r15+0xad1],44
    je .claim_two
    cmp byte ptr [r15+0xad1],41
    jne .claim_byte
.claim_two:
    sub rcx,2
    jmp .claim_byte
.claim_four:
    sub rcx,1
.claim_rex:
    sub rcx,3
.claim_byte:
    mov rdi,[r15+CLAIM_MAP]
    bts qword ptr [rdi],rcx
    jc fail
    inc rcx
    cmp rcx,rsi
    jb .claim_byte
    cmp edx,8
    je .store_wide
    cmp edx,2
    je .store_half
    cmp edx,1
    je .store_byte
    mov [r12+rbx],eax
    cmp byte ptr [r15+0xad1],41
    je .store_branch
    cmp byte ptr [r15+0xad1],45
    je .store_lea
    cmp byte ptr [r15+0xad1],42
    jne .advance_reloc
    cmp byte ptr [r15+0xad0],2
    je .store_weak_got
    cmp byte ptr [r15+0xad0],0
    jne .advance_reloc
    // This statically bound reference needs no GOT entry at runtime.
.store_lea:
    mov byte ptr [r12+rbx-2],0x8d
    jmp .advance_reloc
.store_weak_got:
    // REX.R from the original destination becomes REX.B for C7 /0.
    mov dl,[r12+rbx-3]
    shr dl,2
    and dl,1
    or dl,0x48
    mov [r12+rbx-3],dl
    mov byte ptr [r12+rbx-2],0xc7
    mov dl,[r12+rbx-1]
    shr dl,3
    and dl,7
    or dl,0xc0
    mov [r12+rbx-1],dl
    jmp .advance_reloc
.store_branch:
    // Preserve the 6-byte extent and P with an address-size prefix.
    mov dl,0xe8
    cmp byte ptr [r12+rbx-1],0x15
    je .direct_branch
    mov dl,0xe9
.direct_branch:
    mov byte ptr [r12+rbx-2],0x67
    mov byte ptr [r12+rbx-1],dl
    jmp .advance_reloc
.store_half:
    mov [r12+rbx],ax
    jmp .advance_reloc
.store_byte:
    mov [r12+rbx],al
    jmp .advance_reloc
.store_wide:
    mov [r12+rbx],rax
.advance_reloc:
    add r14,24
    dec rbp
    jmp .rec
.patched:
    ret
emit_import_marker:
    cmp r10,8
    jb .legacy_mark
    lea rcx,[rip+dyn_data_one]
    cmp rsi,rcx
    jne .wide_function
    lea rsi,[rip+dyn_data_wide]
    jmp .wide_mark
.wide_function:
    lea rsi,[rip+dyn_stub_wide]
.wide_mark:
    mov ecx,14
    rep movsb
    mov [rdi],r10d
    add rdi,4
    ret
.legacy_mark:
    mov ecx,18
    rep movsb
    add byte ptr [rdi-1],r10b
    ret
same_import:
    mov ecx,64
.same_byte:
    lodsb
    scasb
    jne .different
    test al,al
    jz .same
    loop .same_byte
.different:
    xor eax,eax
    ret
.same:
    mov eax,1
    ret
dyn_stub_one: .byte 15,11
    .ascii "CAO-DYN-IMPORT-1"
dyn_data_one: .byte 15,11
    .ascii "CAO-DYN-DATA---1"
dyn_stub_wide: .byte 15,11
    .ascii "CAO-DYN-IMP!"
dyn_data_wide: .byte 15,11
    .ascii "CAO-DYN-DAT!"
fail:
    mov edi,1
quit:
    mov eax,60
    syscall
hex: .ascii "0123456789abcdef"
// Authoritative locked path: process the exact snapshots that are verified.
locked_init:
    mov rax,[r12]
    mov [r15+0xac0],rax
    cmp rax,12
    jb fail
    mov rdx,[r12+16]
    mov rdi,rdx
    lea rsi,[rip+lock_bound_many_arg]
    mov ecx,20
    repe cmpsb
    je .many_bound
    mov rdi,rdx
    lea rsi,[rip+lock_exec_many_arg]
    mov ecx,19
    repe cmpsb
    je .many_exec
    mov rdi,rdx
    lea rsi,[rip+lock_rel_many_arg]
    mov ecx,18
    repe cmpsb
    je .many_rel
    jmp .old_args
.many_bound:
    mov byte ptr [r15+0xa68],3
    // Native many private imports are delimited, never inferred from argc.
    // Search only boundaries after complete object/lock pairs and entry.
    mov r8d,12
.many_import_scan:
    cmp r8,rax
    jae .many_count
    mov rdi,[r12+8*r8+8]
    lea rsi,[rip+many_import_arg]
    mov ecx,10
    repe cmpsb
    je .many_imports
    add r8,2
    jmp .many_import_scan
.many_imports:
    mov [r15+0xac0],r8
    sub rax,r8
    dec rax
    cmp rax,1
    jb fail
    cmp rax,0x7fffffff
    ja fail
    mov [r15+0xac8],rax
    lea rdx,[r12+8*r8+16]
    mov [r15+IMPORT_NAMES],rdx
    mov rax,r8
    jmp .many_count
.many_exec:
    mov byte ptr [r15+0xa68],2
    jmp .many_count
.many_rel:
    mov byte ptr [r15+0xa68],1
.many_count:
    cmp rax,12
    jb fail
    test al,1
    jnz fail
    mov rdx,[r12+rax*8]
    sub rax,8
    shr rax,1
    jmp .arg_verified
.old_args:
    lea rsi,[rip+lock_bound_two_arg]
    mov ecx,19
    mov rdi,rdx
    repe cmpsb
    jne .private_three
    mov edx,12
    jmp .private_argc
.private_three:
    lea rsi,[rip+lock_bound_three_arg]
    mov ecx,21
    mov rdi,rdx
    repe cmpsb
    jne .private_four
    mov edx,14
    jmp .private_argc
.private_four:
    lea rsi,[rip+lock_bound_four_arg]
    mov ecx,20
    mov rdi,rdx
    repe cmpsb
    jne .static_count
    mov edx,16
.private_argc:
    mov [r15+0xac0],rdx
    sub rax,rdx
    cmp rax,0x7fffffff
    ja fail
    mov [r15+0xac8],rax
    lea r8,[r12+8*rdx+8]
    mov [r15+IMPORT_NAMES],r8
.static_count:
    mov eax,2
    mov rdx,[r12+96]
    lea rdi,[rip+lock_arg]
    mov ecx,9
    cmp qword ptr [r15+0xac0],12
    je .rel_two
    inc rax
    mov rdx,[r12+112]
    lea rdi,[rip+lock_three_arg]
    mov ecx,15
    cmp qword ptr [r15+0xac0],14
    je .rel_three
    cmp qword ptr [r15+0xac0],16
    jne fail
    inc rax
    mov rdx,[r12+128]
    lea rdi,[rip+lock_four_arg]
    mov ecx,14
    push rdi
    push rcx
    lea rdi,[rip+lock_exec_four_arg]
    mov ecx,19
    mov rsi,[r12+16]
    repe cmpsb
    pop rcx
    pop rdi
    jne .try_rel
    mov byte ptr [r15+0xa68],2
    jmp .arg_verified
.try_rel:
    lea r8,[rip+lock_rel_four_arg]
    mov r9d,18
    jmp .test_rel
.rel_two:
    lea r8,[rip+lock_rel_two_arg]
    mov r9d,17
    jmp .test_rel
.rel_three:
    lea r8,[rip+lock_rel_three_arg]
    mov r9d,19
.test_rel:
    // Private bound modes append a format trailer outside ET_REL.
    push rdi
    push rcx
    lea rdi,[rip+lock_bound_two_arg]
    mov ecx,19
    cmp qword ptr [r15+0xac0],12
    je .compare_bound
    lea rdi,[rip+lock_bound_three_arg]
    mov ecx,21
    cmp qword ptr [r15+0xac0],14
    je .compare_bound
    lea rdi,[rip+lock_bound_four_arg]
    mov ecx,20
.compare_bound:
    mov rsi,[r12+16]
    repe cmpsb
    pop rcx
    pop rdi
    jne .ordinary_rel
    mov byte ptr [r15+0xa68],3
    jmp .arg_verified
.ordinary_rel:
    // Save the ordinary argv comparison when the explicit ELF mode differs.
    push rdi
    push rcx
    mov rdi,r8
    mov ecx,r9d
    mov rsi,[r12+16]
    repe cmpsb
    pop rcx
    pop rdi
    jne .args_ok
    mov byte ptr [r15+0xa68],1
    jmp .arg_verified
.args_ok:
    mov rsi,[r12+16]
    repe cmpsb
    jne fail
.arg_verified:
    mov [r15+0xd70],rdx
    // Exact import offset vector; names already point into immutable argv.
    push rax
    mov rsi,[r15+0xac8]
    test rsi,rsi
    jz .offsets_ready
    shl rsi,3
    mov eax,9
    xor edi,edi
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    syscall
    cmp rax,-4095
    jae fail
    mov [r15+IMPORT_OFFSETS],rax
.offsets_ready:
    pop rax
    // Allocate descriptors by actual arity. Each independently locked
    // object gets its own actual-size anonymous snapshot in load_obj.
    mov rbx,rax
    imul rsi,rax,DESCRIPTOR_SIZE
    jo fail
    test rsi,rsi
    jle fail
    mov eax,9
    xor edi,edi
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    syscall
    cmp rax,-4095
    jae fail
    mov [r15+DESCRIPTORS],rax
    imul rbx,DESCRIPTOR_SIZE
    add rax,rbx
    mov [r15+0xa70],rax
    mov rsi,[r12+24]
    cmp byte ptr [rsi],47
    jne fail
    lea rdi,[r15+0xa000]
    lea rdx,[rip+sha_suffix]
    call sdk_path
    mov rsi,[r12+24]
    lea rdi,[r15+0xb000]
    lea rdx,[rip+tools_suffix]
    call sdk_path
    mov rdi,[r12+32]
    call hash_source
    mov rdi,[r12+40]
    call read_work
    cmp eax,83
    jb fail
    lea rsi,[rip+source_prefix]
    lea rdi,[r15+0x8000]
    mov ecx,18
    repe cmpsb
    jne fail
    lea rsi,[r15+0xc00]
    call cmp_hash
    cmp byte ptr [rdi],10
    jne fail
    mov rdi,[r12+48]
    call read_work
    cmp eax,19
    jb fail
    call hash_work
    lea rdi,[r15+0x8000]
    lea rsi,[rip+abi_head]
    mov ecx,17
    repe cmpsb
    jne fail
    lea rsi,[r15+0xd00]
    xor ebx,ebx
    xor ecx,ecx
    mov edx,1
.key:
    cmp ecx,95
    jae fail
    mov al,[rdi]
    inc rdi
    cmp al,9
    je .tab
    cmp al,33
    jb fail
    cmp al,126
    ja fail
    mov [rsi+rcx],al
    inc ecx
    inc ebx
    jmp .key
.tab:
    test ebx,ebx
    jz fail
    mov [rsi+rcx],al
    inc ecx
    inc edx
    xor ebx,ebx
    cmp edx,3
    jne .key
    mov [r15+0xd60],ecx
    mov rsi,[r15+0xd70]
    mov ecx,64
.entry_eq:
    lodsb
    test al,al
    jz .entry_end
    scasb
    jne fail
    loop .entry_eq
    jmp fail
.entry_end:
    cmp byte ptr [rdi],10
    jne fail
    lea rsi,[r15+0xc00]
    lea rdi,[r15+0xe00]
    mov ecx,32
    rep movsb
    mov rdi,[r12+56]
    call read_work
    mov edx,[r15+0xd60]
    add edx,83
    cmp eax,edx
    jne fail
    lea rdi,[r15+0x8000]
    lea rsi,[rip+abi_prefix]
    mov ecx,18
    repe cmpsb
    jne fail
    call cmp_key
    lea rsi,[r15+0xe00]
    call cmp_hash
    cmp byte ptr [rdi],10
    jne fail
    // All object paths and locks use the same bounded descriptor loop.
    lea rbx,[r12+64]
    mov r13,[r15+DESCRIPTORS]
.load_locked_object:
    push rbx
    mov rdi,[rbx]
    call load_obj
    pop rbx
    push rbx
    mov rdi,[rbx+8]
    call verify_object_lock
    pop rbx
    add rbx,16
    add r13,DESCRIPTOR_SIZE
    cmp r13,[r15+0xa70]
    jb .load_locked_object
    ret
sdk_path:
    mov ecx,3900
.copy_root:
    lodsb
    test al,al
    jz .add
    stosb
    loop .copy_root
    jmp fail
.add:
    mov rsi,rdx
.copy_add:
    lodsb
    stosb
    test al,al
    jne .copy_add
    ret
verify_object_lock:
    push rdi
    mov rsi,r14
    mov rdx,[r13]
    call sha_snapshot
    pop rdi
    call read_work
    mov edx,[r15+0xd60]
    add edx,150
    cmp eax,edx
    jne fail
    lea rdi,[r15+0x8000]
    lea rsi,[rip+obj_prefix]
    mov ecx,20
    repe cmpsb
    jne fail
    call cmp_key
    lea rsi,[r15+0xe00]
    call cmp_hash
    cmp byte ptr [rdi],9
    jne fail
    inc rdi
    lea rsi,[r15+0xc00]
    call cmp_hash
    cmp byte ptr [rdi],10
    jne fail
    ret
cmp_key:
    lea rsi,[r15+0xd00]
    mov ecx,[r15+0xd60]
    repe cmpsb
    jne fail
    ret
cmp_hash:
    mov ecx,32
    lea r8,[rip+hex]
.h:
    movzx eax,byte ptr [rsi]
    inc rsi
    mov edx,eax
    shr edx,4
    and eax,15
    mov dl,[r8+rdx]
    cmp [rdi],dl
    jne fail
    inc rdi
    mov al,[r8+rax]
    scasb
    jne fail
    loop .h
    ret
// Shared scratch at +0x8000 (8 KiB), for bounded metadata only.
read_work:
    mov esi,0xa0800
    xor edx,edx
    mov eax,2
    syscall
    test eax,eax
    js fail
    mov edi,eax
    lea rsi,[r15+0x8000]
    mov edx,8192
    call read_full
    push rax
    mov eax,3
    syscall
    pop rax
    mov [r15+0xd78],eax
    ret
// The prelinker consumes only the source digest, not source contents.
// Pass the opened ordinary-file descriptor to the exact streaming SHA driver.
hash_source:
    mov esi,0xa0800
    xor edx,edx
    mov eax,2
    syscall
    test rax,rax
    js fail
    cmp eax,3
    jae .source_fd
    mov edi,eax
    mov esi,1030
    mov edx,3
    mov eax,72
    syscall
    test rax,rax
    js fail
    mov r10,rax
    mov eax,3
    syscall
    mov rax,r10
.source_fd:
    mov [r15+0xd80],eax
    jmp sha_fd
hash_work:
    lea rsi,[r15+0x8000]
    mov edx,[r15+0xd78]
    jmp sha_snapshot
// Read to EOF into a bounded location; capacity reached is rejected.
read_full:
    push rbx
    mov ebx,edx
.r:
    xor eax,eax
    syscall
    cmp rax,-4
    je .r
    test rax,rax
    js fail
    jz .end
    add rsi,rax
    sub edx,eax
    jnz .r
    jmp fail
.end:
    mov eax,ebx
    sub eax,edx
    pop rbx
    ret
sha_snapshot:
    push rsi
    push rdx
    call memfd
    mov [r15+0xd80],eax
    mov edi,eax
    pop rdx
    pop rsi
    test rdx,rdx
    jz fail
.w:
    mov eax,1
    syscall
    cmp rax,-4
    je .w
    test rax,rax
    jle fail
    add rsi,rax
    sub rdx,rax
    jne .w
    xor esi,esi
    xor edx,edx
    mov eax,8
    syscall
    test rax,rax
    jne fail
sha_fd:
    call memfd
    mov [r15+0xd84],eax
    mov eax,57
    syscall
    test eax,eax
    js fail
    jz .sha_child
    mov edi,eax
    xor edx,edx
    lea rsi,[r15+0xd90]
    xor r10d,r10d
.wait:
    mov eax,61
    syscall
    cmp eax,-4
    je .wait
    test eax,eax
    jle fail
    cmp dword ptr [r15+0xd90],0
    jne fail
    mov edi,[r15+0xd80]
    mov eax,3
    syscall
    mov edi,[r15+0xd84]
    xor esi,esi
    xor edx,edx
    mov eax,8
    syscall
    test rax,rax
    jne fail
    lea rsi,[r15+0xc00]
    mov edx,34
    call read_full
    cmp eax,33
    jne fail
    cmp byte ptr [r15+0xc20],0xa6
    jne fail
    mov eax,3
    syscall
    ret
.sha_child:
    mov edi,[r15+0xd80]
    xor esi,esi
    mov eax,33
    syscall
    test eax,eax
    jne fail
    mov edi,[r15+0xd84]
    mov esi,1
    mov eax,33
    syscall
    cmp eax,1
    jne fail
    lea rdi,[r15+0xa000]
    lea rax,[r15+0xb000]
    lea rdx,[rip+dash]
    push 0
    push rdx
    push rax
    push rdi
    mov rsi,rsp
    xor edx,edx
    mov eax,59
    syscall
    jmp fail
memfd:
    lea rdi,[rip+memname]
    mov esi,1
    mov eax,319
    syscall
    cmp eax,3
    jb fail
    cmp eax,-4095
    jae fail
    ret
lock_arg: .asciz "--locked"
many_import_arg: .asciz "--imports"
lock_bound_many_arg: .asciz "--locked-bound-many"
lock_exec_many_arg: .asciz "--locked-exec-many"
lock_rel_many_arg: .asciz "--locked-rel-many"
lock_three_arg: .asciz "--locked-three"
lock_four_arg: .asciz "--locked-four"
lock_bound_two_arg: .asciz "--locked-bound-two"
lock_bound_three_arg: .asciz "--locked-bound-three"
lock_bound_four_arg: .asciz "--locked-bound-four"
lock_rel_two_arg: .asciz "--locked-rel-two"
lock_rel_three_arg: .asciz "--locked-rel-three"
lock_rel_four_arg: .asciz "--locked-rel-four"
lock_exec_four_arg: .asciz "--locked-exec-four"
sha_suffix: .asciz "/native-toolchain/experimental/linux-x64/cao-sha256"
tools_suffix: .asciz "/native-toolchain/linux-x64"
source_prefix: .ascii "CAO-SOURCE-BIND 1 "
abi_head: .ascii "CAO-NATIVE-ABI\t1\t"
abi_prefix: .ascii "CAO-NATIVE-LOCK\t1\t"
obj_prefix: .ascii "CAO-STATIC-OBJECT\t1\t"
dash: .asciz "-"
memname: .asciz "cao-lock-snapshot"


// A standalone ET_REL product, with one exported entry and no unresolved
// relocations. The old 8-bit text carrier is not used in this mode.
emit_rel:
    mov r14,[r15+OUTPUT_MAP]
    mov rdi,r14
    lea rsi,[rip+rel_header]
    mov ecx,rel_header_end-rel_header
    rep movsb
    mov rax,[r15+0xa60]
    mov [r14+rel_text_size-rel_header],rax
    mov rax,[r15+0xa78]
    mov [r14+rel_symbol_value-rel_header],rax
    mov rax,[r15+0xa80]
    mov [r14+rel_symbol_value-rel_header+8],rax
    lea rdi,[r14+rel_name-rel_header+1]
    mov rsi,[r15+0xd70]
    mov ecx,64
.rel_name_copy:
    lodsb
    stosb
    test al,al
    jnz .rel_name_copy
    lea rdi,[r14+rel_header_end-rel_header]
    mov rsi,r12
    mov rcx,[r15+0xa60]
    rep movsb
    cmp byte ptr [r15+0xa68],3
    jne .rel_written
    movabs rax,0x315752444e554f42  # BOUNDRW1
    stosq
    mov rax,[r15+0xa90]
    stosq
    mov rax,[r15+0xaa0]
    stosq
    mov rax,[r15+0xaa8]
    stosq
    mov rax,[r15+0xa60]
    stosq
.rel_written:
    mov rsi,r14
    mov rdx,rdi
    sub rdx,rsi
    jmp .write

rel_header:
    .byte 0x7f,'E','L','F',2,1,1,0
    .quad 0
    .short 1,62
    .long 1
    .quad 0,0,64
    .long 0
    .short 64,0,0,64,5,4
    .zero 64
    // .text
    .long 1,1
    .quad 6,0,rel_header_end-rel_header
rel_text_size:
    .quad 0
    .long 0,0
    .quad 16,0
    // .symtab
    .long 7,2
    .quad 0,0,rel_sym-rel_header,48
    .long 3,1
    .quad 8,24
    // .strtab
    .long 15,3
    .quad 0,0,rel_name-rel_header,64
    .long 0,0
    .quad 1,0
    // .shstrtab
    .long 23,3
    .quad 0,0,rel_sections-rel_header,rel_sections_end-rel_sections
    .long 0,0
    .quad 1,0
rel_sym:
    .zero 24
    .long 1
    .byte 0x12,0
    .short 1
rel_symbol_value:
    .quad 0,0
rel_name:
    .zero 64
rel_sections:
    .ascii "\0.text\0.symtab\0.strtab\0.shstrtab\0"
rel_sections_end:
    .zero 48-(rel_sections_end-rel_sections)
rel_header_end:

// Freestanding ET_EXEC: the explicitly selected ABI export is the Linux
// process entry, not a SysV library call. No interpreter or writable segment.
emit_exec:
    mov r14,[r15+OUTPUT_MAP]
    mov rdi,r14
    lea rsi,[rip+exe_header]
    mov ecx,exe_header_end-exe_header
    rep movsb
    mov rax,[r15+0xa78]
    add rax,0x401000
    mov [r14+24],rax
    lea rdi,[r14+176]
    mov ecx,14
    xor eax,eax
    rep stosq
    lea rdi,[r14+176]
    mov rax,[r15+0xaa8]
    mov rbx,[r15+0xa90]
    test rbx,rbx
    jz .maybe_rw
    mov eax,4
    mov rcx,[r15+0xaa8]
    mov rdx,[r15+0xaa0]
    test rdx,rdx
    cmovnz rcx,rdx
    sub rcx,rbx
    mov rdx,rcx
    call .load_header
    add rdi,56
    inc word ptr [r14+56]
    mov rax,rbx
.maybe_rw:
    mov rbx,[r15+0xaa0]
    test rbx,rbx
    jz .rx_size
    push rax
    mov eax,6
    mov rcx,[r15+0xaa8]
    mov rdx,[r15+0xa60]
    sub rcx,rbx
    sub rdx,rbx
    call .load_header
    inc word ptr [r14+56]
    pop rax
    cmp qword ptr [r15+0xa90],0
    cmovz rax,rbx
.rx_size:
    add rax,4096
    mov [r14+96],rax
    mov [r14+104],rax
    lea rdi,[r14+4096]
    mov rsi,r12
    mov rcx,[r15+0xaa8]
    rep movsb
    mov rsi,r14
    mov rdx,rdi
    sub rdx,rsi
    jmp .write
.load_header:
    mov dword ptr [rdi],1
    mov dword ptr [rdi+4],eax
    lea r8,[rbx+4096]
    mov [rdi+8],r8
    add r8,0x400000
    mov [rdi+16],r8
    mov [rdi+24],r8
    mov [rdi+32],rcx
    mov [rdi+40],rdx
    mov qword ptr [rdi+48],4096
    ret
exe_header:
    .byte 0x7f,'E','L','F',2,1,1,0
    .quad 0
    .short 2,62
    .long 1
    .quad 0,64,0
    .long 0
    .short 64,56,2,0,0,0
    // PT_LOAD: headers and code; any read-only data has its own page.
    .long 1,5
    .quad 0,0x400000,0x400000,0,0,4096
    // PT_GNU_STACK: nonexecutable stack.
    .long 0x6474e551,6
    .quad 0,0,0,0,0,16
    // Up to two additional PT_LOADs (R-- and RW-, never RWX).
    .zero 112
exe_header_end:
