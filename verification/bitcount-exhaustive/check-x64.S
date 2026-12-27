/* SPDX-License-Identifier: MIT
 * Independent shift-loop oracle, all u16 values, including high input bits.
 */
.intel_syntax noprefix
.text
#ifdef WIN64
.globl cao_pfn
.def cao_pfn; .scl 2; .type 32; .endef
cao_pfn:
    push r12
    push r13
    sub rsp,40
#else
.globl _start
.type _start,@function
_start:
#endif
    xor r12d,r12d
next_value:
    mov r13d,16
    mov eax,r12d
clz_loop:
    test eax,eax
    jz clz_done
    shr eax,1
    dec r13d
    jmp clz_loop
clz_done:
#ifdef WIN64
    mov ecx,r12d
    or ecx,0xa55a0000
    mov edx,0xdeadbeef
#else
    mov edi,r12d
    or edi,0xa55a0000
    mov esi,0xdeadbeef
#endif
    call cao_number_uclz
    cmp rax,r13
    jne fail
    mov r13d,16
    test r12d,r12d
    jz ctz_done
    xor r13d,r13d
    mov eax,r12d
ctz_loop:
    test eax,1
    jnz ctz_done
    shr eax,1
    inc r13d
    jmp ctz_loop
ctz_done:
#ifdef WIN64
    mov ecx,r12d
    or ecx,0x5aa50000
    mov edx,0x12345678
#else
    mov edi,r12d
    or edi,0x5aa50000
    mov esi,0x12345678
#endif
    call cao_number_uctz
    cmp rax,r13
    jne fail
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
    pop r13
    pop r12
    ret
#else
    mov edi,eax
    mov eax,60
    syscall
#endif
