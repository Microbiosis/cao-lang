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
    sub rsp,80
    mov ecx,-10
    call qword ptr [0x401080]
    mov r14,rax
    mov ecx,-11
    call qword ptr [0x401080]
    mov r15,rax
    xor ecx,ecx
    mov edx,LIMIT+1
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
