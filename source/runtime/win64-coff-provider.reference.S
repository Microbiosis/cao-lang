/* SPDX-License-Identifier: MIT
 * Bounded AMD64 COFF reader with internal REL32 through REL32_5 resolution. Windows PE production path;
 * Linux syscall adapter is an independent test entry for the shared parser.
 */
.intel_syntax noprefix
.text
.global _start
.equ LIMIT, 1048576
_start:
#ifdef WIN64
    and rsp,-16
#if defined(CWB3_REQUIRED)
    sub rsp,176
#elif defined(CAO_WIN_UNIFIED)
    sub rsp,160
#elif defined(CAO_WIN_WORKSPACE)
    sub rsp,128
#elif defined(CAO_WIN_AUTHOR)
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
#if defined(CWB3_REQUIRED)
    mov edx,16384 /* independent output prefix and PE metadata */
#elif defined(CAO_WIN_WORKSPACE)
    mov edx,4*LIMIT+65537
#elif defined(CAO_WIN_AUTHOR)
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
#ifdef CWB3_REQUIRED
    /* r12 is a separately allocated frame, scratch remains independent. */
    mov [rsp+160],rax
#ifdef CAO_WIN_WORKSPACE
    lea rdi,[rsp+80]
    call workspace_prepare
    test eax,eax
    jz fail
    mov ebx,eax
    mov r12,[rsp+112] /* Work.input */
    jmp parse
#else
    mov rdi,r14
    lea rsi,[rsp+168]
    call frame_read_stdin
    test rax,rax
    jz fail
    mov r12,rax
    mov ebx,[rsp+168]
    jmp parse
#endif
#endif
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
    mov rdi,r12
    mov esi,ebx
    lea rdx,[rsp+88]
    call make_cwb3
    test rax,rax
    jz fail
    mov [rsp+80],rax
    mov ebx,[rsp+88]
    /* Keep immutable authored bytes for output, and a separately padded
       copy for validation/relocation which can mutate the provider. */
    mov rdi,rax
    mov esi,ebx
    call clone_cwb3
    test rax,rax
    jz fail
    mov r12,rax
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
#ifdef WIN64
    mov qword ptr [rsp+56],0
    cmp ebx,12
    jb .ordinary_coff
    cmp dword ptr [r12],0x31584d43 /* CMX1 */
    je .multi_frame
    cmp dword ptr [r12],0x32584d43 /* CMX2 */
    jne .not_multi
.multi_frame:
    mov rdi,r12
    mov esi,ebx
    call win_multi_parse
    test rax,rax
    jz fail
    mov edi,[rax+4]
    mov ebp,[rax+8]
    cmp dword ptr [rax],0x32505743
    je .writable_frame
    cmp dword ptr [rax],0x33505743 /* CWP3 */
    je .writable_frame
    cmp dword ptr [rax],0x34505743 /* CWP4 */
    je .writable_frame
    cmp dword ptr [rax],0x35505743 /* CWP5 */
    je .writable_frame
    cmp dword ptr [rax],0x36505743 /* CWP6 */
    je .writable_frame
    lea r14,[rax+12]
    jmp .parsed
.writable_frame:
    mov [rsp+56],rax
    lea r14,[rax+24]
    jmp .parsed
.not_multi:
    cmp ebx,100
    jb .ordinary_coff
    movzx eax,word ptr [r12+2]
    cmp eax,2
    jb .ordinary_coff
    ja .writable_coff
    movabs rax,0x000061746164722e
    cmp [r12+60],rax
    je .ordinary_coff
.writable_coff:
    mov rdi,r12
    mov esi,ebx
    call win_writable_parse
    test rax,rax
    jz fail
    mov [rsp+56],rax
    mov edi,[rax+4]
    mov ebp,[rax+8]
    lea r14,[rax+24]
    jmp .parsed
.ordinary_coff:
#endif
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
    mov edx,eax
    shr edx,20
    and edx,15
    cmp edx,7                 /* at most 64-byte provider alignment */
    ja fail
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
    mov edx,[r12+12]
    dec edx
    cmp edx,63
    ja fail
    imul edx,dword ptr [r12+12],18
    lea edx,[rax+rdx+4]
    jmp .exact_layout
.with_reloc:
    cmp r10d,256
    ja fail
    cmp dword ptr [r12+44],eax
    jne fail
    mov edx,[r12+12]
    sub edx,2
    cmp edx,62
    ja fail
    imul edx,r10d,10
    add eax,edx               /* symbol table follows relocation records */
    imul edx,dword ptr [r12+12],18
    lea edx,[rax+rdx+4]        /* symbol rows + string-table length */
.exact_layout:
    cmp edx,ebx                /* at least the string-table length word */
    ja fail
    mov ecx,[r12+rdx-4]
    cmp ecx,4
    jb fail
    cmp ecx,4096
    ja fail
    lea ecx,[rdx+rcx-4]
    cmp ecx,ebx                /* table consumes exactly the remaining bytes */
    jne fail
    cmp eax,[r12+8]
    jne fail
    lea r13,[r12+rax]
    lea r8,[r12+rbp+60]
    xor esi,esi                /* no .rdata in one-section layout */
    jmp .validate_symbols
.cross:
    /* Canonical .text and .rdata; each may declare 1..64-byte alignment.
       CWP1's provider base is 64-aligned, with intra-image RO padding. */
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
    mov eax,[r12+56]
    mov edx,eax
    shr edx,20
    and edx,15
    cmp edx,7
    ja fail
    and eax,0xff0fffff
    cmp eax,0x60000020
    jne fail
    mov eax,[r12+96]
    mov edx,eax
    shr edx,20
    and edx,15
    cmp edx,7
    ja fail
    and eax,0xff0fffff
    cmp eax,0x40000040
    jne fail
    cmp qword ptr [r12+84],0
    jne fail
    cmp dword ptr [r12+92],0
    jne fail
    cmp word ptr [r12+54],0
    jne fail
    mov eax,[r12+12]
    sub eax,2
    cmp eax,62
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
    cmp edx,ebx                /* at least the string-table length word */
    ja fail
    mov ecx,[r12+rdx-4]
    cmp ecx,4
    jb fail
    cmp ecx,4096
    ja fail
    lea ecx,[rdx+rcx-4]
    cmp ecx,ebx                /* table consumes exactly the remaining bytes */
    jne fail
    lea r13,[r12+rax]
    lea r14,[r12+100]
.validate_symbols:
    /* All symbol rows, including bounded section-definition auxiliary
       records; only principal rows can be relocation targets. */
    sub rsp,56
    imul eax,dword ptr [r12+12],18
    lea rax,[r13+rax]
    mov [rsp],rax
    mov ecx,[rax]
    lea rcx,[rax+rcx]
    mov [rsp+8],rcx
    cmp byte ptr [rcx-1],0
    jne fail
    mov dword ptr [rsp+52],ebp /* packed .rdata offset */
    test esi,esi
    jz .align_done
    mov ecx,[r12+96]
    shr ecx,20
    and ecx,15
    test ecx,ecx
    jnz .explicit_ro_align
    mov ecx,5                 /* unspecified alignment: 16 bytes */
.explicit_ro_align:
    dec ecx
    mov eax,1
    shl eax,cl
    dec eax
    lea ecx,[rbp+rax]
    not eax
    and ecx,eax
    mov [rsp+52],ecx
.align_done:
    mov qword ptr [rsp+32],0   /* principal target bitmap */
    mov dword ptr [rsp+40],0   /* section metadata bitmap */
    mov edi,-1                /* exactly one external entry required */
    xor r9d,r9d
    mov rdx,r13
.validate_sym:
    movabs rax,0x006e66705f6f6163
    cmp [rdx],rax
    je .entry_symbol
    movabs rax,0x000000747865742e
    cmp [rdx],rax
    je .section_text
    movabs rax,0x000061746164722e
    cmp [rdx],rax
    je .section_ro
    cmp dword ptr [rdx],0
    je .long_name
    mov rax,[rdx]
    test al,al
    jz fail
    xor r11d,r11d
.char:
    movzx ebx,al
    test ebx,ebx
    jz .name_end
    cmp ebx,95
    je .char_ok
    cmp ebx,65
    jb .digit
    cmp ebx,90
    jbe .char_ok
    cmp ebx,97
    jb fail
    cmp ebx,122
    ja fail
    jmp .char_ok
.digit:
    test r11d,r11d
    jz fail
    cmp ebx,48
    jb fail
    cmp ebx,57
    ja fail
.char_ok:
    inc r11d
    shr rax,8
    test rax,rax
    jnz .char
.name_end:
    test rax,rax              /* rejects noncanonical bytes after NUL */
    jnz fail
    mov rax,[rdx]
    mov rcx,r13
    xor r11d,r11d
.unique:
    cmp rcx,rdx
    jae .name_valid
    bt qword ptr [rsp+32],r11
    jnc .unique_next
    cmp [rcx],rax
    je fail
.unique_next:
    inc r11d
    add rcx,18
    jmp .unique
.long_name:
    mov eax,[rdx+4]
    cmp eax,4
    jb fail
    mov rcx,[rsp]
    add rax,rcx
    cmp rax,[rsp+8]
    jae fail
    lea rcx,[rcx+4]
    cmp rax,rcx
    je .long_start
    cmp byte ptr [rax-1],0      /* no pointers into name interiors */
    jne fail
.long_start:
    mov [rsp+16],rax
    xor r11d,r11d
.long_char:
    cmp rax,[rsp+8]
    jae fail
    movzx ebx,byte ptr [rax]
    test ebx,ebx
    jz .long_end
    cmp r11d,63
    jae fail
    cmp ebx,95
    je .long_ok
    cmp ebx,65
    jb .long_digit
    cmp ebx,90
    jbe .long_ok
    cmp ebx,97
    jb fail
    cmp ebx,122
    ja fail
    jmp .long_ok
.long_digit:
    test r11d,r11d
    jz fail
    cmp ebx,48
    jb fail
    cmp ebx,57
    ja fail
.long_ok:
    inc r11d
    inc rax
    jmp .long_char
.long_end:
    cmp r11d,9                 /* short names must use inline representation */
    jb fail
    mov [rsp+24],r11d
    mov rcx,r13
    mov dword ptr [rsp+48],0
.long_unique:
    cmp rcx,rdx
    jae .name_valid
    mov eax,[rsp+48]
    bt qword ptr [rsp+32],rax
    jnc .long_next
    cmp dword ptr [rcx],0
    jne .long_next
    mov eax,[rcx+4]
    add rax,[rsp]              /* prior rows already validated */
    xor r11d,r11d
.long_compare:
    mov rbx,[rsp+16]
    mov bl,[rbx+r11]
    cmp bl,[rax+r11]
    jne .long_next
    test bl,bl
    jz fail                    /* same name even at another string offset */
    inc r11d
    jmp .long_compare
.long_next:
    inc dword ptr [rsp+48]
    add rcx,18
    jmp .long_unique
.name_valid:
    cmp word ptr [rdx+16],3  /* static, auxiliary count zero */
    jne fail
    mov ebx,[rdx+8]
    cmp word ptr [rdx+12],1
    jne .validate_ro
    cmp ebx,ebp
    jae fail
    movzx eax,word ptr [rdx+14]
    test eax,eax
    jz .sym_ok
    cmp eax,0x20
    jne fail
    jmp .sym_ok
.validate_ro:
    cmp dword ptr [rdx+12],2 /* section 2, untyped data */
    jne fail
    cmp ebx,esi
    jae fail
.sym_ok:
    bts qword ptr [rsp+32],r9
    jmp .next_sym
.entry_symbol:
    cmp edi,-1
    jne fail
    mov edi,[rdx+8]
    cmp edi,ebp
    jae fail
    cmp dword ptr [rdx+12],0x00200001
    jne fail
    cmp word ptr [rdx+16],2
    jne fail
    jmp .next_sym
.section_text:
    mov eax,1
    mov ecx,ebp
    mov ebx,r10d
    jmp .section_aux
.section_ro:
    test esi,esi
    jz fail
    mov eax,2
    mov ecx,esi
    xor ebx,ebx
.section_aux:
    cmp dword ptr [rdx+8],0
    jne fail
    cmp dword ptr [rdx+12],eax
    jne fail
    cmp word ptr [rdx+16],0x0103
    jne fail
    bts dword ptr [rsp+40],eax
    jc fail
    lea r11d,[r9+1]
    cmp r11d,[r12+12]
    jae fail
    cmp [rdx+18],ecx          /* declared raw section extent */
    jne fail
    cmp [rdx+22],ebx          /* relocation count and zero line count */
    jne fail
    movzx ecx,word ptr [rdx+30]
    test ecx,ecx
    jz .aux_number_ok
    cmp ecx,eax
    jne fail
.aux_number_ok:
    cmp dword ptr [rdx+32],0   /* no COMDAT selection/reserved/high section */
    jne fail
    bts qword ptr [rsp+32],r9
    inc r9d
    add rdx,18
.next_sym:
    inc r9d
    add rdx,18
    cmp r9d,[r12+12]
    jb .validate_sym
    cmp edi,-1
    je fail
    test r10d,r10d
    jz .no_fix
    xor r11d,r11d
.relocate:
    mov eax,[r8]
    cmp eax,r11d
    jb fail
    cmp eax,ebp
    jae fail
    lea edx,[rax+4]
    cmp edx,ebp
    ja fail
    mov ecx,[r8+4]
    cmp ecx,[r12+12]
    jae fail
    bt qword ptr [rsp+32],rcx
    jnc fail
    imul ecx,18
    lea rcx,[r13+rcx]
    mov ebx,[rcx+8]
    movzx r9d,word ptr [rcx+12]
    lea rcx,[r14+rax]
    movzx eax,word ptr [r8+8]
    sub eax,4
    cmp eax,5
    ja fail
    add eax,edx
    cmp eax,ebp
    ja fail
    cmp r9d,1
    jne .reloc_ro
    movsxd r9,dword ptr [rcx]
    add r9,rbx
    cmp r9,rbp
    jae fail
    jmp .reloc_apply
.reloc_ro:
    movsxd r9,dword ptr [rcx]
    add r9,rbx
    cmp r9,rsi
    jae fail
    mov ebx,[rsp+52]
    add r9,rbx
.reloc_apply:
    sub r9,rax
    mov [rcx],r9d
    mov r11d,edx
    add r8,10
    dec r10d
    jnz .relocate
    /* After all symbol/relocation records have been consumed, move RO
       bytes backwards in the input buffer so any padding is explicit.
       The validated mixed section lengths are at most 65534 each. */
.no_fix:
    test esi,esi
    jz .packed
    mov r9d,[rsp+52]
    sub r9d,ebp
    jz .no_padding
    mov edx,esi
    push rdi
    mov ecx,esi
    lea rdi,[r14+rbp]
    lea rsi,[rdi+rcx-1]
    lea rdi,[rsi+r9]
    std
    rep movsb
    cld
    lea rdi,[r14+rbp]
    mov ecx,r9d
    xor eax,eax
    rep stosb
    pop rdi
    mov esi,edx
.no_padding:
    mov ebp,[rsp+52]
    add ebp,esi
.packed:
    add rsp,56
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
#ifdef WIN64
    mov r13,[rsp+56]
    test r13,r13
    jz .ordinary_carrier
    mov edx,[r13+8]
    add edx,[r13+12]
    add edx,24
    mov eax,[r13+20]
    lea edx,[rdx+rax*4]
    call write_all
    xor ecx,ecx
    jmp terminate
.ordinary_carrier:
#endif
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
#ifdef CWB3_REQUIRED
    cmp r8d,65536
    jbe .chunk_ready
    mov r8d,65536
.chunk_ready:
    mov [rsp+44],r8d
#endif
    lea r9,[rsp+40]
    mov qword ptr [rsp+32],0
    call qword ptr [0x401090]
    test eax,eax
    jz fail
    mov eax,[rsp+40]
#ifdef CWB3_REQUIRED
    cmp eax,[rsp+44]
    ja fail
#endif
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
