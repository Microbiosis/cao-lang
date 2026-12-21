// SPDX-License-Identifier: MIT
// Bounded two-, three-, or four-object ELF64 static prelinker, no libc.
.intel_syntax noprefix
.text
.global _start
.equ OBJ, 0x10000
.equ CODE, 0x30000
.equ CLAIMS, 0x37000
.equ OUTPUT, 0x38000
.equ CAP, 0x8000
.equ ARENA_SIZE,0x42000
.equ BINARY_LIMIT,0x4000
.equ IMAGE_LIMIT,BINARY_LIMIT+8190
// Keep the code, one-bit-per-byte relocation map, and ELF output disjoint.
.if CODE+IMAGE_LIMIT > CLAIMS || CLAIMS+(IMAGE_LIMIT+7)/8 > OUTPUT || OUTPUT+4096+IMAGE_LIMIT+40 > ARENA_SIZE
    .error "insufficient native prelink arena"
.endif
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
    xor eax,eax
    mov r13,r15
.layout_code:
    add rax,[r13+120]
    mov rdx,[r13+120]
    not rdx
    and rax,rdx
    mov [r13+80],rax
    add rax,[r13+16]
    add r13,128
    cmp r13,[r15+0x270]
    jb .layout_code
    // Reserve link-generated import stubs with the code. Legacy explicit
    // thunks continue to work if the corresponding ELF import is not used.
    xor ecx,ecx
.layout_import:
    cmp rcx,[r15+0x2c8]
    jae .imports_laid_out
    mov [r15+rcx*8+0x340],rax
    mov rdx,[r15+rcx*8+0x300]
    add rax,18
    cmp byte ptr [rdx],'+'
    jne .next_import
    add rax,130
.next_import:
    inc ecx
    jmp .layout_import
.imports_laid_out:
    // Track the original packed layout for the payload cap.
    mov r9,rax
    cmp byte ptr [r15+0x268],2
    je .find_readonly_begin
    cmp byte ptr [r15+0x268],3
    jne .data_ready
    mov r13,r15
.find_writable_before_ro:
    mov rdx,[r13+0x1848]
    or rdx,[r13+0x1868]
    jnz .find_readonly_begin
    add r13,128
    cmp r13,[r15+0x270]
    jb .find_writable_before_ro
    jmp .data_ready
.find_readonly_begin:
    mov r13,r15
.find_ro:
    cmp qword ptr [r13+0x1808],0
    jne .align_ro
    add r13,128
    cmp r13,[r15+0x270]
    jb .find_ro
    jmp .data_ready
.align_ro:
    add rax,4095
    and rax,-4096
    mov [r15+0x290],rax
.data_ready:
    mov r13,r15
.layout_data:
    add rax,[r13+0x1820]
    add r9,[r13+0x1820]
    mov rdx,[r13+0x1820]
    not rdx
    and rax,rdx
    mov [r13+0x1810],rax
    add rax,[r13+0x1808]
    and r9,rdx
    add r9,[r13+0x1808]
    add r13,128
    cmp r13,[r15+0x270]
    jb .layout_data
    // Layout nonempty writable sections only in the freestanding image.
    // Track packed bytes independently of segment-alignment gaps.
    mov r13,r15
.find_rw:
    mov rdx,[r13+0x1848]
    or rdx,[r13+0x1868]
    jnz .align_rw
    add r13,128
    cmp r13,[r15+0x270]
    jb .find_rw
    mov [r15+0x2a8],rax
    jmp .bounds
.align_rw:
    add rax,4095
    and rax,-4096
    mov [r15+0x2a0],rax
    mov r13,r15
.layout_rw_file:
    add rax,[r13+0x1860]
    add r9,[r13+0x1860]
    mov rdx,[r13+0x1860]
    not rdx
    and rax,rdx
    and r9,rdx
    mov [r13+0x1850],rax
    add rax,[r13+0x1848]
    add r9,[r13+0x1848]
    add r13,128
    cmp r13,[r15+0x270]
    jb .layout_rw_file
    mov [r15+0x2a8],rax
    mov r13,r15
.layout_bss:
    add rax,[r13+0x1a00]
    add r9,[r13+0x1a00]
    mov rdx,[r13+0x1a00]
    not rdx
    and rax,rdx
    and r9,rdx
    mov [r13+0x1870],rax
    add rax,[r13+0x1868]
    add r9,[r13+0x1868]
    add r13,128
    cmp r13,[r15+0x270]
    jb .layout_bss
.bounds:
    cmp byte ptr [r15+0x268],0
    jne .large_bound
    cmp rax,255
    ja fail
    jmp .bound_ok
.large_bound:
    cmp r9,BINARY_LIMIT
    ja fail
    cmp rax,IMAGE_LIMIT
    ja fail
.bound_ok:
    mov [r15+0x260],rax
    mov r13,r15
.copy_all:
    lea rdi,[r15+CODE]
    add rdi,[r13+80]
    mov rsi,[r13+8]
    mov rcx,[r13+16]
    rep movsb
    lea rdi,[r15+CODE]
    add rdi,[r13+0x1810]
    mov rsi,[r13+0x1800]
    mov rcx,[r13+0x1808]
    rep movsb
    lea rdi,[r15+CODE]
    add rdi,[r13+0x1850]
    mov rsi,[r13+0x1840]
    mov rcx,[r13+0x1848]
    rep movsb
    add r13,128
    cmp r13,[r15+0x270]
    jb .copy_all
    mov rdi,[r15+0x570]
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
    cmp byte ptr [r15+0x268],0
    je .legacy_entry
    cmp rax,[r15+0x1810]
    jae fail
    mov [r15+0x278],rax
    mov rdx,[r15+0x288]
    mov [r15+0x280],rdx
    jmp .entry_ok
.legacy_entry:
    test eax,eax
    jne fail
.entry_ok:
    mov r13,r15
.patch_all:
    call patch
    add r13,128
    cmp r13,[r15+0x270]
    jb .patch_all
    cmp byte ptr [r15+0x268],3
    je emit_rel
    cmp byte ptr [r15+0x268],1
    je emit_rel
    cmp byte ptr [r15+0x268],2
    je emit_exec
    lea rdi,[r15+OUTPUT]
    movzx eax,byte ptr [r15+0x260]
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
    mov rsi,[r15+0x570]
.ent:
    lodsb
    test al,al
    jz .entend
    stosb
    jmp .ent
.entend:
    mov al,10
    stosb
    lea rsi,[r15+CODE]
    mov rcx,[r15+0x260]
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
    lea rsi,[r15+OUTPUT]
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
// r14 buffer; r13 object descriptor. Tables cannot escape the input.
load_obj:
    mov eax,2
    mov esi,0xa0800
    xor edx,edx
    syscall
    test eax,eax
    js fail
    mov edi,eax
    mov rsi,r14
    mov edx,CAP
.read:
    xor eax,eax
    syscall
    cmp rax,-4
    je .read
    test rax,rax
    js fail
    jz .close
    add rsi,rax
    sub rdx,rax
    jnz .read
    jmp fail
.close:
    mov eax,3
    syscall
    sub rsi,r14
    mov [r13],rsi
    cmp rsi,64
    jb fail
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
    cmp ebx,64
    ja fail
    cmp ebx,4
    jb fail
    mov rdx,rbx
    shl rdx,6
    mov rax,[r14+40]
    call extent
    mov r9,rax
    mov [r13+88],r9
    mov [r13+96],rbx
    // Read the optional section-name table. Discard unwind metadata only
    // in an executable build with a validated exact section name.
    cmp byte ptr [r15+0x268],2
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
    mov [r13+0x1a20],rax
    mov [r13+0x1a28],rdx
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
    cmp rcx,[r13+0x1a28]
    ja .classify_section
    add rax,[r13+0x1a20]
    movabs rcx,0x6d6172665f68652e
    cmp qword ptr [rax],rcx
    jne .classify_section
    cmp word ptr [rax+8],0x0065
    jne .classify_section
    cmp qword ptr [r13+0x1a38],0
    jne fail
    mov rax,[r10+24]
    mov rdx,[r10+32]
    call extent
    mov [r13+0x1a38],rbp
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
    mov [r13+0x1820],rax
    cmp qword ptr [r13+0x1800],0
    jne fail
    mov [r13+0x1818],rbp
    mov rax,[r10+24]
    mov rdx,[r10+32]
    call extent
    mov [r13+0x1800],rax
    mov [r13+0x1808],rdx
    jmp .next
.rw:
    cmp byte ptr [r15+0x268],2
    jb fail
    cmp qword ptr [r10+32],BINARY_LIMIT
    ja fail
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
    cmp qword ptr [r13+0x1858],0
    jne fail
    mov [r13+0x1860],rax
    mov [r13+0x1858],rbp
    mov rax,[r10+24]
    mov rdx,[r10+32]
    call extent
    mov [r13+0x1840],rax
    mov [r13+0x1848],rdx
    jmp .next
.rw_bss:
    cmp qword ptr [r13+0x1878],0
    jne fail
    mov [r13+0x1a00],rax
    mov [r13+0x1878],rbp
    mov rax,[r10+32]
    mov [r13+0x1868],rax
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
    cmp qword ptr [r13+0x1828],0
    je .save_second_rela
    cmp qword ptr [r13+0x1a08],0
    je .save_third_rela
    cmp qword ptr [r13+0x1a30],0
    jne fail
    mov [r13+0x1a30],r10
    jmp .next
.save_third_rela:
    mov [r13+0x1a08],r10
    jmp .next
.save_second_rela:
    mov [r13+0x1828],r10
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
    cmp eax,256
    ja fail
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
    mov r10,[r13+0x1828]
    call load_rela
    mov r10,[r13+0x1a08]
    call load_rela
    mov r10,[r13+0x1a30]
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
    cmp rcx,[r13+0x1a38]
    je .check_discard_rows
    lea r8,[r13+56]
    cmp rcx,[r13+72]
    je .load_rela_rows
    cmp rcx,[r13+0x1818]
    jne .load_rela_data
    cmp qword ptr [r13+0x1808],0
    je fail
    lea r8,[r13+0x1830]
    jmp .load_rela_rows
.load_rela_data:
    cmp rcx,[r13+0x1858]
    jne fail
    cmp qword ptr [r13+0x1848],0
    je fail
    lea r8,[r13+0x1a10]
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
    cmp eax,256
    ja fail
    mov [r8+8],rax
.loaded:
    ret
.check_discard_rows:
    cmp qword ptr [r13+0x1a40],0
    jne fail
    mov [r13+0x1a40],r10
    mov rax,[r10+24]
    mov rdx,[r10+32]
    call extent
    mov rax,rdx
    xor edx,edx
    mov ecx,24
    div rcx
    test edx,edx
    jnz fail
    cmp rax,256
    ja fail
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
// rdi bounded NUL-terminated name; unique global strong definition in either object.
resolve:
    push r13
    push r14
    push rbp
    push rbx
    mov r11,rdi
    mov r10,-1
    mov r13,r15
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
    jne .nextsi
    movzx eax,word ptr [rbp+6]
    cmp rax,[r13+72]
    je .candidate
    test eax,eax
    jz .nextsi
    cmp rax,[r13+0x1818]
    je .candidate
    cmp rax,[r13+0x1858]
    je .candidate
    cmp rax,[r13+0x1878]
    jne .nextsi
.candidate:
    mov eax,[rbp]
    add rax,[r13+40]
    cmp rax,[r13+48]
    jae fail
    mov rsi,rax
    mov rdi,r11
    mov ecx,64
.eq:
    cmp rsi,[r13+48]
    jae fail
    lodsb
    scasb
    jne .nextsi
    test al,al
    jz .found
    loop .eq
    jmp fail
.found:
    cmp r10,-1
    jne fail
    movzx eax,word ptr [rbp+6]
    mov r10,[rbp+8]
    cmp rax,[r13+72]
    jne .found_ro
    cmp r10,[r13+16]
    jae fail
    mov rdx,[r13+16]
    sub rdx,r10
    mov rcx,[rbp+16]
    test rcx,rcx
    jz .infer_extent
    cmp rcx,rdx
    ja fail
    mov rdx,rcx
.infer_extent:
    mov [r15+0x288],rdx
    add r10,[r13+80]
    jmp .nextsi
.found_ro:
    cmp rax,[r13+0x1818]
    jne .found_rw
    cmp r10,[r13+0x1808]
    jae fail
    add r10,[r13+0x1810]
    jmp .nextsi
.found_rw:
    cmp rax,[r13+0x1858]
    jne .found_bss
    cmp r10,[r13+0x1848]
    jae fail
    add r10,[r13+0x1850]
    jmp .nextsi
.found_bss:
    cmp r10,[r13+0x1868]
    jae fail
    add r10,[r13+0x1870]
.nextsi:
    add rbp,24
    dec r14
    jmp .si
.nextob:
    add r13,128
    cmp r13,[r15+0x270]
    jb .ob
    cmp r10,-1
    jne .resolved
    cmp byte ptr [r15+0x2b8],1
    jne fail
.resolved:
    mov rax,r10
    pop rbx
    pop rbp
    pop r14
    pop r13
    ret
patch:
    mov byte ptr [r15+0x298],0
    mov r14,[r13+56]
    mov rbp,[r13+64]
    call .rec
    mov byte ptr [r15+0x298],1
    mov r14,[r13+0x1830]
    mov rbp,[r13+0x1838]
    call .rec
    mov byte ptr [r15+0x298],2
    mov r14,[r13+0x1a10]
    mov rbp,[r13+0x1a18]
.rec:
    test rbp,rbp
    jz .patched
    mov ebx,[r14+8]
    cmp ebx,2
    je .kind
    cmp ebx,24
    je .kind
    cmp ebx,13
    je .kind
    cmp ebx,15
    je .kind
    cmp ebx,1
    je .absolute_kind
    cmp ebx,10
    je .absolute_kind
    cmp ebx,11
    je .absolute_kind
    cmp byte ptr [r15+0x298],0
    jne fail
    cmp ebx,4
    je .kind
    cmp ebx,41
    je .kind
    cmp ebx,9
    je .kind
    cmp ebx,42
    jne fail
    jmp .kind
.absolute_kind:
    // Absolute addresses are valid only for our final, fixed-base ELF.
    // Relocatable provider carriers must not bake in their old location.
    cmp byte ptr [r15+0x268],2
    jne fail
.kind:
    mov byte ptr [r15+0x2d0],0
    mov byte ptr [r15+0x2d1],bl
    mov rbx,[r14]
    mov rax,[r13+16]
    cmp byte ptr [r15+0x298],0
    je .place_size
    mov rax,[r13+0x1808]
    cmp byte ptr [r15+0x298],1
    je .place_size
    mov rax,[r13+0x1848]
.place_size:
    cmp rbx,rax
    ja fail
    sub rax,rbx
    mov edx,1
    cmp byte ptr [r15+0x2d1],15
    je .check_patch_extent
    mov edx,2
    cmp byte ptr [r15+0x2d1],13
    je .check_patch_extent
    mov edx,4
    cmp byte ptr [r15+0x2d1],24
    je .wide_place
    cmp byte ptr [r15+0x2d1],1
    jne .check_patch_extent
.wide_place:
    mov edx,8
.check_patch_extent:
    cmp rax,rdx
    jb fail
    cmp byte ptr [r15+0x2d1],41
    je .got_branch
    cmp byte ptr [r15+0x2d1],9
    je .got_plain
    cmp byte ptr [r15+0x2d1],42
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
    mov byte ptr [r15+0x2d1],42
    jmp .got_mov
.got_plain_branch:
    mov byte ptr [r15+0x2d1],41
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
    cmp byte ptr [r15+0x298],0
    jne .ro_place
    add rbx,[r13+80]
    jmp .patch_symbol
.ro_place:
    cmp byte ptr [r15+0x298],1
    jne .rw_place
    add rbx,[r13+0x1810]
    jmp .patch_symbol
.rw_place:
    add rbx,[r13+0x1850]
.patch_symbol:
    mov eax,[r14+12]
    test eax,eax
    jz fail
    cmp rax,[r13+32]
    jae fail
    imul rax,rax,24
    add rax,[r13+24]
    cmp byte ptr [rax+5],0
    jne fail
    movzx ecx,word ptr [rax+6]
    test ecx,ecx
    jz .named
    cmp rcx,[r13+72]
    je .local_check
    cmp rcx,[r13+0x1818]
    je .local_check
    cmp rcx,[r13+0x1858]
    je .local_check
    cmp rcx,[r13+0x1878]
    jne fail
.local_check:
    movzx ecx,byte ptr [rax+4]
    test cl,0xf0
    jnz .named
    movzx ecx,word ptr [rax+6]
    mov rax,[rax+8]
    cmp rcx,[r13+72]
    jne .local_ro
    cmp rax,[r13+16]
    jae fail
    add rax,[r13+80]
    jmp .target
.local_ro:
    cmp rcx,[r13+0x1818]
    jne .local_rw
    cmp rax,[r13+0x1808]
    jae fail
    add rax,[r13+0x1810]
    jmp .target
.local_rw:
    cmp rcx,[r13+0x1858]
    jne .local_bss
    cmp rax,[r13+0x1848]
    jae fail
    add rax,[r13+0x1850]
    jmp .target
.local_bss:
    cmp rax,[r13+0x1868]
    jae fail
    add rax,[r13+0x1870]
    jmp .target
.named:
    cmp byte ptr [rax+4],0x10
    jb fail
    cmp byte ptr [rax+4],0x1f
    ja fail
    mov edi,[rax]
    add rdi,[r13+40]
    cmp rdi,[r13+48]
    jae fail
    mov rsi,rdi
    mov ecx,64
.terminated:
    cmp rsi,[r13+48]
    jae fail
    lodsb
    test al,al
    jz .lookup
    loop .terminated
    jmp fail
.lookup:
    mov byte ptr [r15+0x2b8],1
    call resolve
    mov byte ptr [r15+0x2b8],0
    cmp rax,-1
    jne .target
    cmp byte ptr [r15+0x298],0
    jne fail
    cmp qword ptr [r14+16],-4
    jne fail
    mov eax,[r14+12]
    imul rax,rax,24
    add rax,[r13+24]
    cmp word ptr [rax+6],0
    jne fail
    mov dl,[rax+4]
    xor r10d,r10d
.dyn_match:
    cmp r10,[r15+0x2c8]
    jae fail
    mov rsi,r11
    mov rdi,[r15+r10*8+0x300]
    cmp byte ptr [rdi],'+'
    sete r8b
    movzx r8d,r8b
    add rdi,r8
    call same_import
    test eax,eax
    jnz .dyn_found
    inc r10
    jmp .dyn_match
.dyn_found:
    test r8d,r8d
    jnz .dyn_object
    cmp dl,0x10
    je .dyn_function
    cmp dl,0x12
    jne fail
.dyn_function:
    cmp byte ptr [r15+0x2d1],41
    je .dyn_function_marker
    cmp byte ptr [r15+0x2d1],4
    je .dyn_opcode
    cmp byte ptr [r15+0x2d1],2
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
    lea rsi,[rip+dyn_stub_one]
    jmp .dyn_emit
.dyn_object:
    cmp dl,0x10
    je .dyn_object_kind
    cmp dl,0x11
    jne fail
.dyn_object_kind:
    // The canonical RIP-relative MOV was validated above. Preserve it
    // for the final dynamic GOT fixup (do not relax it to LEA).
    cmp byte ptr [r15+0x2d1],42
    jne fail
    mov byte ptr [r15+0x2d0],1
    mov rax,[r15+r10*8+0x340]
    lea rdi,[r15+CODE]
    add rdi,rax
    movzx ecx,word ptr [rdi+18]
    cmp ecx,32
    jae fail
    mov rdx,rbx
    sub rdx,rax
    mov [rdi+20+rcx*4],edx
    inc word ptr [rdi+18]
    lea rsi,[rip+dyn_data_one]
.dyn_emit:
    mov rax,[r15+r10*8+0x340]
    lea rdi,[r15+CODE]
    add rdi,rax
    mov ecx,18
    rep movsb
    add byte ptr [rdi-1],r10b
.target:
    cmp byte ptr [r15+0x2d1],4
    je .branch_target
    cmp byte ptr [r15+0x2d1],41
    jne .addend
.branch_target:
    // PLT32 and GOTPCRELX control transfers must target code.
    cmp rax,[r15+0x1810]
    jae fail
.addend:
    cmp byte ptr [r15+0x2d1],1
    je .absolute
    cmp byte ptr [r15+0x2d1],10
    je .absolute
    cmp byte ptr [r15+0x2d1],11
    je .absolute
    // S and P are bounded image offsets, so their subtraction cannot overflow.
    sub rax,rbx
    cmp byte ptr [r15+0x2d1],24
    je .pc64
    cmp byte ptr [r15+0x2d1],13
    je .pc16
    cmp byte ptr [r15+0x2d1],15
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
.absolute:
    // S is a checked offset in the fixed executable's PT_LOAD layout.
    add rax,0x401000
    add rax,[r14+16]
    jo fail
    mov edx,8
    cmp byte ptr [r15+0x2d1],1
    je .claim_patch
    mov edx,eax
    cmp byte ptr [r15+0x2d1],10
    je .absolute32_range
    movsxd rdx,eax
.absolute32_range:
    cmp rdx,rax
    jne fail
    mov edx,4
.claim_patch:
    mov rcx,rbx
    lea rsi,[rbx+rdx]
    cmp byte ptr [r15+0x2d1],42
    je .claim_rex
    cmp byte ptr [r15+0x2d1],41
    jne .claim_byte
    sub rcx,2
    jmp .claim_byte
.claim_rex:
    sub rcx,3
.claim_byte:
    bts qword ptr [r15+CLAIMS],rcx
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
    mov [r15+rbx+CODE],eax
    cmp byte ptr [r15+0x2d1],41
    je .store_branch
    cmp byte ptr [r15+0x2d1],42
    jne .advance_reloc
    cmp byte ptr [r15+0x2d0],0
    jne .advance_reloc
    // This statically bound reference needs no GOT entry at runtime.
    mov byte ptr [r15+rbx+CODE-2],0x8d
    jmp .advance_reloc
.store_branch:
    // Preserve the 6-byte extent and P with an address-size prefix.
    mov dl,0xe8
    cmp byte ptr [r15+rbx+CODE-1],0x15
    je .direct_branch
    mov dl,0xe9
.direct_branch:
    mov byte ptr [r15+rbx+CODE-2],0x67
    mov byte ptr [r15+rbx+CODE-1],dl
    jmp .advance_reloc
.store_half:
    mov [r15+rbx+CODE],ax
    jmp .advance_reloc
.store_byte:
    mov [r15+rbx+CODE],al
    jmp .advance_reloc
.store_wide:
    mov [r15+rbx+CODE],rax
.advance_reloc:
    add r14,24
    dec rbp
    jmp .rec
.patched:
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
fail:
    mov edi,1
quit:
    mov eax,60
    syscall
hex: .ascii "0123456789abcdef"
// Authoritative locked path: process the exact snapshots that are verified.
locked_init:
    mov rax,[r12]
    mov [r15+0x2c0],rax
    cmp rax,12
    jb fail
    mov rdx,[r12+16]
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
    mov [r15+0x2c0],rdx
    sub rax,rdx
    cmp rax,8
    ja fail
    mov [r15+0x2c8],rax
    xor ecx,ecx
    lea r8,[r12+8*rdx+8]
.copy_import:
    cmp rcx,rax
    jae .static_count
    mov rsi,[r8+8*rcx]
    mov [r15+0x300+8*rcx],rsi
    inc ecx
    jmp .copy_import
.static_count:
    lea rax,[r15+256]
    mov rdx,[r12+96]
    lea rdi,[rip+lock_arg]
    mov ecx,9
    cmp qword ptr [r15+0x2c0],12
    je .rel_two
    add rax,128
    mov rdx,[r12+112]
    lea rdi,[rip+lock_three_arg]
    mov ecx,15
    cmp qword ptr [r15+0x2c0],14
    je .rel_three
    cmp qword ptr [r15+0x2c0],16
    jne fail
    add rax,128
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
    mov byte ptr [r15+0x268],2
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
    cmp qword ptr [r15+0x2c0],12
    je .compare_bound
    lea rdi,[rip+lock_bound_three_arg]
    mov ecx,21
    cmp qword ptr [r15+0x2c0],14
    je .compare_bound
    lea rdi,[rip+lock_bound_four_arg]
    mov ecx,20
.compare_bound:
    mov rsi,[r12+16]
    repe cmpsb
    pop rcx
    pop rdi
    jne .ordinary_rel
    mov byte ptr [r15+0x268],3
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
    mov byte ptr [r15+0x268],1
    jmp .arg_verified
.args_ok:
    mov rsi,[r12+16]
    repe cmpsb
    jne fail
.arg_verified:
    mov [r15+0x270],rax
    mov [r15+0x570],rdx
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
    call read_work
    call hash_work
    mov rdi,[r12+40]
    call read_work
    cmp eax,83
    jb fail
    lea rsi,[rip+source_prefix]
    lea rdi,[r15+0x8000]
    mov ecx,18
    repe cmpsb
    jne fail
    lea rsi,[r15+0x400]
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
    lea rsi,[r15+0x500]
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
    mov [r15+0x560],ecx
    mov rsi,[r15+0x570]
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
    lea rsi,[r15+0x400]
    lea rdi,[r15+0x600]
    mov ecx,32
    rep movsb
    mov rdi,[r12+56]
    call read_work
    mov edx,[r15+0x560]
    add edx,83
    cmp eax,edx
    jne fail
    lea rdi,[r15+0x8000]
    lea rsi,[rip+abi_prefix]
    mov ecx,18
    repe cmpsb
    jne fail
    call cmp_key
    lea rsi,[r15+0x600]
    call cmp_hash
    cmp byte ptr [rdi],10
    jne fail
    // Re-home argv-like dispatch after proof of source+ABI.
    mov rdi,[r12+64]
    lea r14,[r15+OBJ]
    mov r13,r15
    call load_obj
    mov rdi,[r12+72]
    call verify_object_lock
    mov rdi,[r12+80]
    lea r14,[r15+OBJ+CAP]
    lea r13,[r15+128]
    call load_obj
    mov rdi,[r12+88]
    call verify_object_lock
    cmp qword ptr [r15+0x2c0],12
    je .done
    mov rdi,[r12+96]
    lea r14,[r15+OBJ+2*CAP]
    lea r13,[r15+256]
    call load_obj
    mov rdi,[r12+104]
    call verify_object_lock
    cmp qword ptr [r15+0x2c0],16
    jne .done
    mov rdi,[r12+112]
    lea r14,[r15+OBJ+3*CAP]
    lea r13,[r15+384]
    call load_obj
    mov rdi,[r12+120]
    call verify_object_lock
.done:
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
    mov edx,[r13]
    call sha_snapshot
    pop rdi
    call read_work
    mov edx,[r15+0x560]
    add edx,150
    cmp eax,edx
    jne fail
    lea rdi,[r15+0x8000]
    lea rsi,[rip+obj_prefix]
    mov ecx,20
    repe cmpsb
    jne fail
    call cmp_key
    lea rsi,[r15+0x600]
    call cmp_hash
    cmp byte ptr [rdi],9
    jne fail
    inc rdi
    lea rsi,[r15+0x400]
    call cmp_hash
    cmp byte ptr [rdi],10
    jne fail
    ret
cmp_key:
    lea rsi,[r15+0x500]
    mov ecx,[r15+0x560]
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
// Shared scratch at +0x8000 (8 KiB). Source is bounded by this milestone.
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
    mov [r15+0x578],eax
    ret
hash_work:
    lea rsi,[r15+0x8000]
    mov edx,[r15+0x578]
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
    mov [r15+0x580],eax
    mov edi,eax
    pop rdx
    pop rsi
    test edx,edx
    jz fail
.w:
    mov eax,1
    syscall
    cmp rax,-4
    je .w
    test rax,rax
    jle fail
    add rsi,rax
    sub edx,eax
    jne .w
    xor esi,esi
    xor edx,edx
    mov eax,8
    syscall
    test rax,rax
    jne fail
    call memfd
    mov [r15+0x584],eax
    mov eax,57
    syscall
    test eax,eax
    js fail
    jz .sha_child
    mov edi,eax
    xor edx,edx
    lea rsi,[r15+0x590]
    xor r10d,r10d
.wait:
    mov eax,61
    syscall
    cmp eax,-4
    je .wait
    test eax,eax
    jle fail
    cmp dword ptr [r15+0x590],0
    jne fail
    mov edi,[r15+0x580]
    mov eax,3
    syscall
    mov edi,[r15+0x584]
    xor esi,esi
    xor edx,edx
    mov eax,8
    syscall
    test rax,rax
    jne fail
    lea rsi,[r15+0x400]
    mov edx,34
    call read_full
    cmp eax,33
    jne fail
    cmp byte ptr [r15+0x420],0xa6
    jne fail
    mov eax,3
    syscall
    ret
.sha_child:
    mov edi,[r15+0x580]
    xor esi,esi
    mov eax,33
    syscall
    test eax,eax
    jne fail
    mov edi,[r15+0x584]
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
    lea rdi,[r15+OUTPUT]
    lea rsi,[rip+rel_header]
    mov ecx,rel_header_end-rel_header
    rep movsb
    mov rax,[r15+0x260]
    mov [r15+OUTPUT+rel_text_size-rel_header],rax
    mov rax,[r15+0x278]
    mov [r15+OUTPUT+rel_symbol_value-rel_header],rax
    mov rax,[r15+0x280]
    mov [r15+OUTPUT+rel_symbol_value-rel_header+8],rax
    lea rdi,[r15+OUTPUT+rel_name-rel_header+1]
    mov rsi,[r15+0x570]
    mov ecx,64
.rel_name_copy:
    lodsb
    stosb
    test al,al
    jnz .rel_name_copy
    lea rdi,[r15+OUTPUT+rel_header_end-rel_header]
    lea rsi,[r15+CODE]
    mov rcx,[r15+0x260]
    rep movsb
    cmp byte ptr [r15+0x268],3
    jne .rel_written
    movabs rax,0x315752444e554f42  # BOUNDRW1
    stosq
    mov rax,[r15+0x290]
    stosq
    mov rax,[r15+0x2a0]
    stosq
    mov rax,[r15+0x2a8]
    stosq
    mov rax,[r15+0x260]
    stosq
.rel_written:
    lea rsi,[r15+OUTPUT]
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
    lea rdi,[r15+OUTPUT]
    lea rsi,[rip+exe_header]
    mov ecx,exe_header_end-exe_header
    rep movsb
    mov rax,[r15+0x278]
    add rax,0x401000
    mov [r15+OUTPUT+24],rax
    lea rdi,[r15+OUTPUT+176]
    mov ecx,14
    xor eax,eax
    rep stosq
    lea rdi,[r15+OUTPUT+176]
    mov rax,[r15+0x2a8]
    mov rbx,[r15+0x290]
    test rbx,rbx
    jz .maybe_rw
    mov eax,4
    mov rcx,[r15+0x2a8]
    mov rdx,[r15+0x2a0]
    test rdx,rdx
    cmovnz rcx,rdx
    sub rcx,rbx
    mov rdx,rcx
    call .load_header
    add rdi,56
    inc word ptr [r15+OUTPUT+56]
    mov rax,rbx
.maybe_rw:
    mov rbx,[r15+0x2a0]
    test rbx,rbx
    jz .rx_size
    push rax
    mov eax,6
    mov rcx,[r15+0x2a8]
    mov rdx,[r15+0x260]
    sub rcx,rbx
    sub rdx,rbx
    call .load_header
    inc word ptr [r15+OUTPUT+56]
    pop rax
    cmp qword ptr [r15+0x290],0
    cmovz rax,rbx
.rx_size:
    add rax,4096
    mov [r15+OUTPUT+96],rax
    mov [r15+OUTPUT+104],rax
    lea rdi,[r15+OUTPUT+4096]
    lea rsi,[r15+CODE]
    mov rcx,[r15+0x2a8]
    rep movsb
    lea rsi,[r15+OUTPUT]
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
