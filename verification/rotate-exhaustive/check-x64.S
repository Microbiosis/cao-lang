/* SPDX-License-Identifier: MIT
 * Independent one-bit recurrence for all u16 values and every count residue.
 */
.intel_syntax noprefix
.text
#ifdef WIN64
.globl cao_pfn
.def cao_pfn; .scl 2; .type 32; .endef
cao_pfn:
    push r12
    push r13
    push r14
    push r15
    sub rsp,40
#else
.globl _start
.type _start,@function
_start:
#endif
    xor r12d,r12d
next_value:
    mov r14d,r12d
    mov r15d,r12d
    xor r13d,r13d
next_count:
#ifdef WIN64
    mov ecx,r12d
    or ecx,0xa55a0000
    lea edx,[r13+0xdeadab00]
#else
    mov edi,r12d
    or edi,0xa55a0000
    lea esi,[r13+0xdeadab00]
#endif
    call cao_number_urotl
    cmp rax,r14
    jne fail
#ifdef WIN64
    mov ecx,r12d
    or ecx,0xa55a0000
    lea edx,[r13+0xbeefcd00]
#else
    mov edi,r12d
    or edi,0xa55a0000
    lea esi,[r13+0xbeefcd00]
#endif
    call cao_number_urotr
    cmp rax,r15
    jne fail
    mov eax,r14d
    shr eax,15
    add r14d,r14d
    and r14d,65535
    or r14d,eax
    mov eax,r15d
    and eax,1
    shl eax,15
    shr r15d,1
    or r15d,eax
    inc r13d
    cmp r13d,16
    jb next_count
    inc r12d
    cmp r12d,65536
    jb next_value
    xor eax,eax
    jmp finish
fail:
    mov eax,99
finish:
#ifdef WIN64
    add rsp,40
    pop r15
    pop r14
    pop r13
    pop r12
    ret
#else
    mov edi,eax
    mov eax,60
    syscall
#endif
