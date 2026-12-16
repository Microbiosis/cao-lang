// SPDX-License-Identifier: MIT
// Encoding reference only. The rebuild consumes linux-x64-install-compiler.cao.
.intel_syntax noprefix
.text
.global _start
.equ SLOT,1048576
.equ SEED,4096
.equ CODE,0x201000
_start:
    cld
    mov r12,rsp
    cmp qword ptr [r12],3
    jne usage
    xor edi,edi
    mov esi,0x304000
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r15,rax

    mov rdi,[r12+16]
    call open_regular
    lea rsi,[r15+SEED]
    mov edx,0x200000
    call read_all
    cmp rax,SLOT+4096
    jbe fail
    mov r13,rax
    lea rbx,[r15+SEED+rax]
    sub rbx,SLOT
    cmp dword ptr [r15+SEED],0x464c457f
    jne fail
    cmp word ptr [r15+SEED+4],0x0102
    jne fail
    cmp dword ptr [r15+SEED+16],0x003e0002
    jne fail
    cmp qword ptr [r15+SEED+24],0x401000
    jne fail
    cmp qword ptr [r15+SEED+96],r13
    jne fail
    cmp qword ptr [r15+SEED+104],r13
    jne fail
    movabs rax,0x584c474d494f4143
    cmp [rbx],rax
    jne fail
    movabs rax,0x3a3a3a3a34563436
    cmp [rbx+8],rax
    jne fail
    cmp qword ptr [rbx+16],0
    jne fail
    cmp qword ptr [rbx+24],0
    jne fail
    lea rdi,[rbx+32]
    mov eax,0xcc
    mov ecx,SLOT-32
    repe scasb
    jne fail

    mov rdi,[r12+24]
    call open_regular
    lea rsi,[r15+CODE]
    mov edx,SLOT-30
    call read_all
    cmp rax,14
    jb fail
    cmp rax,SLOT-31
    ja fail
    cmp byte ptr [r15+CODE+rax-1],0xa8
    jne fail
    cmp dword ptr [r15+CODE],0x89495441
    jne fail
    cmp byte ptr [r15+CODE+4],0xfc
    jne fail
    dec eax
    mov [rbx+20],eax
    lea edx,[rax+32]
    mov [rbx+16],edx
    mov ecx,eax
    lea rsi,[r15+CODE]
    lea rdi,[rbx+32]
    rep movsb
    mov edi,1
    lea rsi,[r15+SEED]
    mov rdx,r13
write_all:
    test rdx,rdx
    jz success
    mov eax,1
    syscall
    cmp rax,-4
    je write_all
    test rax,rax
    jle fail
    add rsi,rax
    sub rdx,rax
    jmp write_all
open_regular:
    mov esi,0xa0800
    xor edx,edx
    mov eax,2
    syscall
    test rax,rax
    js fail
    cmp eax,3
    jae .open_ok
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
.open_ok:
    mov edi,eax
    lea rsi,[r15+256]
    mov eax,5
    syscall
    test rax,rax
    jne fail
    mov eax,[r15+280]
    and eax,0xf000
    cmp eax,0x8000
    jne fail
    ret
read_all:
    mov r8,rdx
.next:
    test rdx,rdx
    jz fail
    xor eax,eax
    syscall
    cmp rax,-4
    je .next
    test rax,rax
    js fail
    jz .done
    add rsi,rax
    sub rdx,rax
    jmp .next
.done:
    mov rax,r8
    sub rax,rdx
    ret
usage:
    lea rsi,[rip+usage_msg]
    mov edx,usage_end-usage_msg
    mov edi,2
    mov eax,1
    syscall
    mov edi,2
    jmp exit_now
fail:
    lea rsi,[rip+fail_msg]
    mov edx,fail_end-fail_msg
    mov edi,2
    mov eax,1
    syscall
    mov edi,1
    jmp exit_now
success:
    xor edi,edi
exit_now:
    mov eax,60
    syscall
usage_msg: .ascii "usage: cao-install-compiler EMPTY_SEED MACHINE_FRAME > ELF\n"
usage_end:
fail_msg: .ascii "cao-install-compiler: invalid seed or incomplete machine frame\n"
fail_end:
