/* SPDX-License-Identifier: MIT
 * Bounded AMD64 COFF reader with internal REL32 resolution. Windows PE production path;
 * Linux syscall adapter is an independent test entry for the shared parser.
 */
.intel_syntax noprefix
.text
.global _start
.equ LIMIT, 1048576
_start:
#ifdef WIN64
    and rsp,-16
#ifdef CAO_WIN_AUTHOR
    sub rsp,96
#else
    sub rsp,80
#endif
    mov ecx,-10
    call qword ptr [0x401080]
    mov r14,rax
    mov ecx,-11
    call qword ptr [0x401080]
    mov r15,rax
    xor ecx,ecx
#if defined(CAO_WIN_AUTHOR)
    mov edx,2*LIMIT+16384
#elif defined(DIRECT_COFF_PE)
    mov edx,LIMIT+16384
#else
    mov edx,LIMIT+1
#endif
    mov r8d,0x3000
    mov r9d,4
    call qword ptr [0x401098]
    test rax,rax
    jz fail
#else
    xor edi,edi
    mov esi,LIMIT+1
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    sub rsp,16
#endif
    mov r12,rax
    xor ebx,ebx
.read:
#ifdef WIN64
    mov rcx,r14
    lea rdx,[r12+rbx]
    mov r8d,LIMIT+1
    sub r8d,ebx
    lea r9,[rsp+48]
    mov qword ptr [rsp+32],0
    call qword ptr [0x401088]
    test eax,eax
    jz fail
    mov eax,[rsp+48]
#else
    xor edi,edi
    lea rsi,[r12+rbx]
    mov edx,LIMIT+1
    sub edx,ebx
    xor eax,eax
    syscall
    cmp rax,-4
    je .read
    test rax,rax
    js fail
#endif
    test eax,eax
    jz parse
    add ebx,eax
    cmp ebx,LIMIT
    jbe .read
    jmp fail
parse:
#ifdef CAO_WIN_AUTHOR
    lea rdx,[r12+LIMIT+16384]
    mov [rsp+80],rdx
    mov rdi,r12
    mov esi,ebx
    call author_cwa1
    test eax,eax
    jz fail
    mov [rsp+88],eax
    mov ebx,eax
    mov ecx,eax
    mov rsi,[rsp+80]
    mov rdi,r12
    cld
    rep movsb
#endif
#ifdef DIRECT_COFF_PE
    mov dword ptr [rsp+68],0x1713   /* legacy bytes 19, 23 */
    cmp ebx,12
    jb fail
#ifdef CWB3_REQUIRED
    cmp dword ptr [r12],0x33425743 /* CWB3 */
    jne fail
    jmp .checked_frame
#else
    cmp dword ptr [r12],0x32425743 /* CWB2 */
    jne parse_coff
    mov eax,[r12+4]
    test eax,eax
    jz fail
    cmp eax,4096
    ja fail
    cmp dword ptr [r12+8],1       /* bounded scalar-pair profile */
    jne fail
    lea ecx,[rax+12]
    cmp ecx,ebx
    jae fail
    sub ebx,ecx
    lea rsi,[r12+12]
    lea rdx,[r12+rcx]
    mov r12,rdx                  /* original COFF; do not copy or rewrite header */
    jmp parse_cao_pair
#endif
#ifdef CWB3_REQUIRED
.checked_frame:
    mov rdi,r12
    mov esi,ebx
    call check_cwb3
    test eax,eax
    jz fail
    sub ebx,eax
    lea rsi,[r12+24]
    mov edx,[r12+4]
    add rdx,rsi
    add r12,rax
    jmp parse_cao_pair
#endif
#endif
parse_coff:
    cmp ebx,100
    jb .legacy
    cmp dword ptr [r12],0x00028664
    je .cross
.legacy:
    lea r14,[r12+60]
    /* COFF header followed by exactly one plain .text section. */
    cmp ebx,83
    jb fail
    cmp dword ptr [r12],0x00018664
    jne fail
    cmp dword ptr [r12+16],0
    jne fail
    cmp dword ptr [r12+20],0x7865742e
    jne fail
    cmp dword ptr [r12+24],0x74
    jne fail
    cmp qword ptr [r12+28],0
    jne fail
    mov ebp,[r12+36]
    test ebp,ebp
    jz fail
    cmp dword ptr [r12+40],60
    jne fail
    cmp dword ptr [r12+48],0    /* no line table */
    jne fail
    cmp word ptr [r12+54],0
    jne fail
    mov eax,[r12+56]
    and eax,0xff0fffff
    cmp eax,0x60000020
    jne fail
    cmp ebp,LIMIT-60
    ja fail
    lea eax,[rbp+60]           /* end of .text raw data */
    movzx r10d,word ptr [r12+52]
    test r10d,r10d
    jnz .with_reloc
    cmp dword ptr [r12+44],0
    jne fail
    cmp dword ptr [r12+12],1
    jne fail
    lea edx,[rax+22]           /* one symbol + four-byte empty string table */
    jmp .exact_layout
.with_reloc:
    cmp r10d,256
    ja fail
    cmp dword ptr [r12+44],eax
    jne fail
    cmp dword ptr [r12+12],2
    jne fail
    imul edx,r10d,10
    add eax,edx               /* symbol table follows relocation records */
    lea edx,[rax+40]           /* two symbols + empty string table */
.exact_layout:
    cmp edx,ebx
    jne fail
    cmp eax,[r12+8]
    jne fail
    lea r13,[r12+rax]
    /* One defined external function, named cao_pfn, no auxiliary records. */
    movabs rax,0x006e66705f6f6163
    cmp [r13],rax
    jne fail
    mov eax,[r13+8]
    cmp eax,ebp
    jae fail
    cmp dword ptr [r13+12],0x00200001
    jne fail
    cmp word ptr [r13+16],2
    jne fail
    mov edi,eax               /* pin entry while processing relocation rows */
    test r10d,r10d
    jnz .reloc_symbols
    cmp dword ptr [r13+18],4
    jne fail
    jmp .parsed
.reloc_symbols:
    movabs rax,0x006c636c5f6f6163  /* cao_lcl: one defined internal target */
    cmp [r13+18],rax
    jne fail
    mov esi,[r13+26]
    cmp esi,ebp
    jae fail
    cmp dword ptr [r13+30],0x00200001
    jne fail
    cmp word ptr [r13+34],3
    jne fail
    cmp dword ptr [r13+36],4
    jne fail
    lea r8,[r12+rbp+60]
    xor r11d,r11d
.relocate:
    mov eax,[r8]              /* section-relative i32 location */
    cmp eax,r11d              /* canonical ordering and no overlap */
    jb fail
    lea edx,[rax+4]
    cmp edx,ebp               /* check without u32 overflow */
    ja fail
    cmp eax,ebp
    jae fail
    cmp dword ptr [r8+4],1
    jne fail
    cmp word ptr [r8+8],4     /* IMAGE_REL_AMD64_REL32 only */
    jne fail
    lea rcx,[r12+rax+60]
    movsxd r9,dword ptr [rcx] /* signed COFF addend */
    add r9,rsi
    cmp r9,rbp               /* refuses both negative and out-of-section targets */
    jae fail
    sub r9,rdx
    mov [rcx],r9d
    mov r11d,edx
    add r8,10
    dec r10d
    jnz .relocate
    jmp .parsed
.cross:
    /* Canonical .text and byte-aligned .rdata, packed into the CWP1 image. */
    cmp dword ptr [r12+16],0
    jne fail
    movabs rax,0x000000747865742e
    cmp [r12+20],rax
    jne fail
    movabs rax,0x000061746164722e
    cmp [r12+60],rax
    jne fail
    cmp qword ptr [r12+28],0
    jne fail
    cmp qword ptr [r12+68],0
    jne fail
    cmp dword ptr [r12+40],100
    jne fail
    cmp dword ptr [r12+48],0
    jne fail
    cmp dword ptr [r12+56],0x60100020
    jne fail
    cmp dword ptr [r12+96],0x40100040
    jne fail
    cmp qword ptr [r12+84],0
    jne fail
    cmp dword ptr [r12+92],0
    jne fail
    cmp word ptr [r12+54],0
    jne fail
    mov eax,[r12+12]
    sub eax,2
    cmp eax,7
    ja fail
    mov ebp,[r12+36]
    lea eax,[rbp-1]
    cmp eax,65533
    ja fail
    mov esi,[r12+76]
    lea eax,[rsi-1]
    cmp eax,65533
    ja fail
    lea eax,[rbp+100]
    cmp [r12+80],eax
    jne fail
    add eax,esi
    cmp [r12+44],eax
    jne fail
    movzx r10d,word ptr [r12+52]
    lea edx,[r10-1]
    cmp edx,255
    ja fail
    lea r8,[r12+rax]
    imul edx,r10d,10
    add eax,edx
    cmp [r12+8],eax
    jne fail
    imul edx,dword ptr [r12+12],18
    lea edx,[rdx+rax+4]
    cmp edx,ebx
    jne fail
    lea r13,[r12+rax]
    movabs rax,0x006e66705f6f6163
    cmp [r13],rax
    jne fail
    mov edi,[r13+8]
    cmp edi,ebp
    jae fail
    cmp dword ptr [r13+12],0x00200001
    jne fail
    cmp word ptr [r13+16],2
    jne fail
    mov r9d,1
    lea rdx,[r13+18]
.cross_validate_sym:
    movabs rax,0x00006f725f6f6163  /* cao_ro */
    cmp r9d,1
    je .cross_sym_name
    lea eax,[r9+48]
    shl rax,40
    movabs rcx,0x000000725f6f6163  /* cao_r2 ... cao_r9 */
    or rax,rcx
.cross_sym_name:
    cmp [rdx],rax
    jne fail
    mov ebx,[rdx+8]
    cmp ebx,esi
    jae fail
    cmp dword ptr [rdx+12],2
    jne fail
    cmp word ptr [rdx+16],3
    jne fail
    inc r9d
    add rdx,18
    cmp r9d,[r12+12]
    jb .cross_validate_sym
    cmp dword ptr [rdx],4
    jne fail
    lea r14,[r12+100]
    xor r11d,r11d
.cross_reloc:
    mov eax,[r8]
    cmp eax,r11d
    jb fail
    cmp eax,ebp
    jae fail
    lea edx,[rax+4]
    cmp edx,ebp
    ja fail
    mov ecx,[r8+4]
    test ecx,ecx
    jz fail
    cmp ecx,[r12+12]
    jae fail
    imul ecx,18
    mov ebx,[r13+rcx+8]
    cmp word ptr [r8+8],4
    jne fail
    lea rcx,[r14+rax]
    movsxd r9,dword ptr [rcx]
    add r9,rbx
    cmp r9,rsi
    jae fail
    add r9,rbp
    sub r9,rdx
    mov [rcx],r9d
    mov r11d,edx
    add r8,10
    dec r10d
    jnz .cross_reloc
    add ebp,esi
.parsed:
#ifdef CAO_WIN_AUTHOR
    mov r13,[rsp+80]
    mov edx,[rsp+88]
    call write_all
    xor ecx,ecx
    jmp terminate
#elif defined(DIRECT_COFF_PE)
    mov r11d,edi
    jmp make_pe
#else
    mov eax,edi
#ifdef WIN64
    lea r13,[rsp+56]
#else
    mov r13,rsp
#endif
    mov dword ptr [r13],0x31505743  /* CWP1 */
    mov [r13+4],eax
    mov [r13+8],ebp
    mov edx,12
    call write_all
    mov r13,r14
    mov edx,ebp
    call write_all
    xor ecx,ecx
    jmp terminate
#endif
#ifdef DIRECT_COFF_PE
/* Compile the static scalar-pair call subset of Cao. All four cells start
 * zero; wrap at 8 bits. At p=0, p/p+1 are the status pair, and p+2 and
 * p+3 are the source-computed arguments. This terminal call emits one
 * native Win64 call, returning the low status byte from the provider.
 */
parse_cao_pair:
#ifdef CAO_WIN_STDLIB
    mov qword ptr [rsp+72],0
#else
    mov dword ptr [rsp+72],0
#endif
    xor r10d,r10d               /* current cell index */
    xor r11d,r11d               /* finished call marker */
.cao_again:
    cmp rsi,rdx
    je .cao_done
    mov al,[rsi]
    cmp al,32
    je .cao_space
    cmp al,9
    je .cao_space
    cmp al,10
    je .cao_space
    cmp al,13
    je .cao_space
#ifndef CAO_WIN_STDLIB
    test r11d,r11d
    jnz fail
#endif
    mov r13,rsi
    lea r9,[rip+cao_tokens]
.cao_match:
    movzx ecx,byte ptr [r9]
    test ecx,ecx
    jz fail
    lea rax,[r13+rcx]
    cmp rax,rdx
    ja .cao_next_tok
    mov rsi,r13
    lea rdi,[r9+2]
    repe cmpsb
    je .cao_op
.cao_next_tok:
    movzx eax,byte ptr [r9]
    lea r9,[r9+rax+2]
    jmp .cao_match
.cao_space:
    inc rsi
    jmp .cao_again
.cao_op:
    mov al,[r9+1]
    cmp al,0x83
    je .cao_call
#ifdef CAO_WIN_STDLIB
    test r11d,r11d
    jnz fail
#endif
    cmp al,0x80
    je .cao_right
    cmp al,0x81
    je .cao_left
    cmp al,0x82
    je .cao_clear
    add byte ptr [rsp+r10+72],al
    jmp .cao_again
.cao_right:
    inc r10d
#ifdef CAO_WIN_STDLIB
    cmp r10d,5
#else
    cmp r10d,3
#endif
    ja fail
    jmp .cao_again
.cao_left:
    test r10d,r10d
    jz fail
    dec r10d
    jmp .cao_again
.cao_clear:
    mov byte ptr [rsp+r10+72],0
    jmp .cao_again
.cao_call:
    test r10d,r10d
    jnz fail
    cmp word ptr [rsp+72],0
    jne fail
    inc r11d
#ifdef CAO_WIN_STDLIB
    cmp r11d,2
    ja fail
#endif
    jmp .cao_again
.cao_done:
#ifdef CAO_WIN_STDLIB
    cmp r11d,2
    jne fail
    mov eax,[rsp+74]
    mov [rsp+68],eax
#else
    test r11d,r11d
    jz fail
    mov ax,[rsp+74]
    mov [rsp+68],ax
#endif
    jmp parse_coff
cao_tokens:
    .byte 5,1
    .ascii "草·"
    .byte 6,255
    .ascii "草艹"
    .byte 5,10
    .ascii "曹·"
    .byte 5,246
    .ascii "操·"
    .byte 6,16
    .ascii "曹草"
    .byte 6,240
    .ascii "操草"
    .byte 6,0x80
    .ascii "艹草"
    .byte 6,0x81
    .ascii "艹艹"
    .byte 4,0x82
    .ascii "··"
    .byte 6,0x83
    .ascii "曹操"
    .byte 0
#endif
write_all:
    mov ebx,edx
.next:
#ifdef WIN64
    /* Return address leaves rsp at 8 mod 16. Reserve 40 plus locals. */
    sub rsp,56
    mov rcx,r15
    mov rdx,r13
    mov r8d,ebx
    lea r9,[rsp+40]
    mov qword ptr [rsp+32],0
    call qword ptr [0x401090]
    test eax,eax
    jz fail
    mov eax,[rsp+40]
    add rsp,56
#else
    mov edi,1
    mov rsi,r13
    mov edx,ebx
    mov eax,1
    syscall
    cmp rax,-4
    je .next
    test rax,rax
    jle fail
#endif
    test eax,eax
    jz fail
    cmp eax,ebx
    ja fail
    add r13,rax
    sub ebx,eax
    jnz .next
    ret
fail:
    mov ecx,1
terminate:
#ifdef WIN64
    and rsp,-16
    sub rsp,32
    call qword ptr [0x4010a8]
    ud2
#else
    mov edi,ecx
    mov eax,60
    syscall
#endif
