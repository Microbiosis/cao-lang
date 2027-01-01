/* SPDX-License-Identifier: MIT
 * CWP1 to a freestanding single-provider Windows PE. Windows PE production path;
 * Linux syscall adapter is an independent test entry for the shared parser.
 */
#ifndef DIRECT_COFF_PE
.intel_syntax noprefix
.text
.global _start
.equ LIMIT, 1048576
_start:
#ifdef WIN64
    and rsp,-16
    sub rsp,176
    mov ecx,-10
    call qword ptr [0x401080]
    mov r14,rax
    mov ecx,-11
    call qword ptr [0x401080]
    mov r15,rax
    xor ecx,ecx
    mov edx,16384
    mov r8d,0x3000
    mov r9d,4
    call qword ptr [0x401098]
    test rax,rax
    jz fail
    mov [rsp+160],rax
    mov rdi,r14
    lea rsi,[rsp+168]
    call win_pe_read_stdin
    test rax,rax
    jz fail
    mov r12,rax
    mov ebx,[rsp+168]
    jmp parse
#else
    xor edi,edi
    mov esi,LIMIT+8192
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
#ifndef WIN64
    mov r12,rax
    xor ebx,ebx
.read:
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
    test eax,eax
    jz parse
    add ebx,eax
    cmp ebx,LIMIT
    jbe .read
    jmp fail
#endif
parse:
    /* Reject all malformed frames before publishing any bytes. */
    cmp ebx,13
    jb fail
#ifdef WIN64
    mov qword ptr [rsp+56],0
    cmp dword ptr [r12],0x32505743
    je .extended_frame
    cmp dword ptr [r12],0x33505743
    je .extended_frame
    cmp dword ptr [r12],0x34505743
    je .extended_frame
    cmp dword ptr [r12],0x35505743
    je .extended_frame
    cmp dword ptr [r12],0x36505743
    jne .ordinary_frame
.extended_frame:
    cmp ebx,25
    jb fail
    mov ebp,[r12+8]
    mov eax,[r12+12]
    cmp ebp,131132
    ja fail
    cmp eax,65534
    ja fail
    lea eax,[rax+rbp+24]
    mov ecx,[r12+20]
    cmp ecx,354
    ja fail
    lea eax,[rax+rcx*4]
    cmp eax,ebx
    jne fail
    mov r11d,[r12+4]
    mov [rsp+56],r12
    lea r14,[r12+24]
    jmp make_pe
.ordinary_frame:
#endif
    cmp dword ptr [r12],0x31505743
    jne fail
    mov ebp,[r12+8]
    lea eax,[rbx-12]
    cmp eax,ebp
    jne fail
#ifdef WIN64
    mov edi,ebp
    call win_cwp1_valid
    test eax,eax
    jz fail
    lea r14,[r12+12]
#endif
    mov r11d,[r12+4]
    cmp r11d,ebp
    jae fail
#endif
make_pe:
    /* Writable output metadata and caller prefix. The incoming file and
     * copied executable template never overlap, including maximum input.
     */
#ifdef WIN64
    mov rdi,[rsp+160]
#else
    lea rdi,[r12+LIMIT+4096]
#endif
    lea rsi,[rip+pe_header]
    mov ecx,0x600
    cld
    rep movsb
    lea rsi,[rip+app_stub]
    mov ecx,app_provider-app_stub
    rep movsb
#ifdef WIN64
    mov r13,[rsp+160]
#else
    lea r13,[r12+LIMIT+4096]
#endif
    mov [r13+0x600+app_entry-app_stub],r11d
#ifdef DIRECT_COFF_PE
#ifdef CAO_WIN_STDLIB
    movzx eax,word ptr [rsp+68]
    mov [r13+0x600+app_arg0-app_stub],eax
    movzx eax,word ptr [rsp+70]
#else
    movzx eax,byte ptr [rsp+68]
    mov [r13+0x600+app_arg0-app_stub],eax
    movzx eax,byte ptr [rsp+69]
#endif
    mov [r13+0x600+app_arg1-app_stub],eax
#endif
    lea eax,[rbp+app_provider-app_stub]
    mov [r13+0x1b8],eax   /* .text virtual size */
    lea edx,[rax+511]
    and edx,-512
    mov [r13+0x9c],edx    /* SizeOfCode */
    mov [r13+0x1c0],edx   /* .text raw size */
    sub edx,eax
    mov [r13+0x900],edx   /* padding count, outside emitted prefix */
    mov dword ptr [r13+0x904],0x600+app_provider-app_stub
    add eax,4095
    and eax,-4096
    add eax,0x2000
    mov [r13+0xd0],eax    /* SizeOfImage */
#ifdef WIN64
    mov rdx,[rsp+56]
    test rdx,rdx
    jz .ordinary_image
    mov rdi,r13
    mov rsi,r14
    call win_writable_pe
    test eax,eax
    jz fail
    mov ebp,eax
    mov dword ptr [r13+0x900],0
.ordinary_image:
#endif
#ifdef CAO_WIN_WORKSPACE
    lea rdi,[rsp+80]
    mov rsi,r13
    mov edx,[r13+0x904]
    mov rcx,r14
    mov r8d,ebp
    mov r9d,[r13+0x900]
    call workspace_publish
    mov ecx,eax
    jmp terminate
#endif
    mov edx,[r13+0x904]
    call write_all
#ifdef DIRECT_COFF_PE
    mov r13,r14
#else
#ifdef WIN64
    cmp qword ptr [rsp+56],0
    je .ordinary_payload
    mov r13,r14
    jmp .payload_ready
.ordinary_payload:
#endif
    lea r13,[r12+12]
#ifdef WIN64
.payload_ready:
#endif
#endif
    mov edx,ebp
    call write_all
#ifdef WIN64
    mov r13,[rsp+160]
    mov edx,[r13+0x900]
    test edx,edx
    jz .done
    add r13,0xa00
#else
    mov edx,[r12+LIMIT+4096+0x900]
    test edx,edx
    jz .done
    lea r13,[r12+LIMIT+4096+0xa00]
#endif
    call write_all
.done:
    xor ecx,ecx
    jmp terminate
#ifndef DIRECT_COFF_PE
write_all:
    mov ebx,edx
.next:
#ifdef WIN64
    /* Return address leaves rsp at 8 mod 16. Reserve 40 plus locals. */
    sub rsp,56
    mov rcx,r15
    mov rdx,r13
    mov r8d,ebx
    cmp r8d,65536
    jbe .write_size
    mov r8d,65536
.write_size:
    mov [rsp+44],r8d
    lea r9,[rsp+40]
    mov qword ptr [rsp+32],0
    call qword ptr [0x401090]
    test eax,eax
    jz fail
    mov eax,[rsp+40]
    cmp eax,[rsp+44]
    ja fail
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

#endif
.balign 16
pe_header:
    .incbin "examples/vm/bin/win64/cao-assemble.exe",0,0x600
/* Copied at RVA 0x2000. Small, fixed call-site fixture (not Cao app code).
 * Calls incoming Win64 function with ecx=19 edx=23 and returns the
 * provider's eax as Windows process status. Argument space is ABI-correct.
 */
app_stub:
    and rsp,-16
    sub rsp,32
    .byte 0xb9                 /* mov ecx, imm32 */
app_arg0: .long 19
    .byte 0xba                 /* mov edx, imm32 */
app_arg1: .long 23
#ifdef CAO_WIN_STDLIB
    call app_uadd
    test edx,edx
    jnz .app_overflow
    movzx ecx,al
    shr eax,8
    mov edx,eax
#endif
    lea rax,[rip+app_provider]
    mov r8d,[rip+app_entry]
    add rax,r8
    call rax
    mov ecx,eax
    call qword ptr [0x4010a8]
    ud2
#ifdef CAO_WIN_STDLIB
/* number.uadd: EAX is the result cell, EDX the Cao business status.
 * The checked u16 method preserves the previous result cell on overflow. */
app_uadd:
    lea eax,[rcx+rdx]
    xor edx,edx
    cmp eax,0xffff
    jbe .uadd_end
    mov eax,ecx
    mov edx,6
.uadd_end:
    ret
.app_overflow:
    mov ecx,edx
    call qword ptr [0x4010a8]
    ud2
#endif
.balign 4
app_entry: .long 0
/* Align relative to the copied stub, not the reference link address.
 * Both provider formats use the fixed 128-byte prefix for identical RX/RW layout. */
.fill 128-(.-app_stub),1,0
app_provider:
