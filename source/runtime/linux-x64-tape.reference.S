// SPDX-License-Identifier: MIT
// Readable reference for the opcodes in linux-x64-tape-seed.cao.
// This file is not an input to the Cao rebuild.
.intel_syntax noprefix
.text
.global _start
_start:
    cmp qword ptr [rsp],1
    jne fail
    lea rbx,[rip+slot]
    movabs rax,0x584c474d494f4143
    cmp [rbx],rax
    jne fail
    movabs rax,0x3a3a3a3a34563436
    cmp [rbx+8],rax
    jne fail
    mov eax,[rbx+20]
    test eax,eax
    jz fail
    cmp eax,1048544
    ja fail
    add eax,32
    cmp [rbx+16],eax
    jne fail
    cmp qword ptr [rbx+24],0
    jne fail
    // Context: 7 function pointers, 64-bit strict position, pointer to tape origin.
    sub rsp,80
    lea rax,[rip+op_move]
    mov [rsp],rax
    lea rax,[rip+op_delta]
    mov [rsp+8],rax
    lea rax,[rip+op_get]
    mov [rsp+16],rax
    lea rax,[rip+op_zero]
    mov [rsp+24],rax
    lea rax,[rip+op_read]
    mov [rsp+32],rax
    lea rax,[rip+op_emit]
    mov [rsp+40],rax
    lea rax,[rip+op_call]
    mov [rsp+48],rax
    mov qword ptr [rsp+56],0
    // Anonymous non-executable, lazily committed tape from -16 MiB to +16 MiB.
    xor edi,edi
    mov esi,33554432
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    add rax,16777216
    mov [rsp+64],rax
    mov rdi,rsp
    add rbx,32
    call rbx
    mov edi,eax
    jmp exit
fail:
    mov edi,1
exit:
    mov eax,60
    syscall
    ud2
op_move:
    movsxd rax,esi
    add rax,[rdi+56]
    cmp rax,-16777216
    jl op_call
    cmp rax,16777215
    jg op_call
    mov [rdi+56],rax
    xor eax,eax
    ret
op_delta:
    mov rax,[rdi+64]
    add rax,[rdi+56]
    add [rax],sil
    xor eax,eax
    ret
op_get:
    mov rax,[rdi+64]
    add rax,[rdi+56]
    movzx eax,byte ptr [rax]
    ret
op_zero:
    mov rax,[rdi+64]
    add rax,[rdi+56]
    mov byte ptr [rax],0
    xor eax,eax
    ret
op_read:
    mov rsi,[rdi+64]
    add rsi,[rdi+56]
    xor edi,edi
    mov edx,1
.read_again:
    xor eax,eax
    syscall
    cmp rax,-4
    je .read_again
    test rax,rax
    sets al
    movzx eax,al
    ret
op_emit:
    mov rax,[rdi+64]
    add rax,[rdi+56]
    test esi,esi
    jnz .decimal
    mov rsi,rax
    mov edx,1
    jmp .write
.decimal:
    movzx eax,byte ptr [rax]
    lea rsi,[rsp-1]
    mov byte ptr [rsi],10
    mov r8d,10
    mov r9d,1
.digits:
    xor edx,edx
    div r8d
    dec rsi
    add dl,48
    mov [rsi],dl
    inc r9d
    test eax,eax
    jnz .digits
    mov edx,r9d
.write:
    mov edi,1
.write_again:
    mov eax,1
    syscall
    cmp rax,-4
    je .write_again
    test rax,rax
    jle op_call
    add rsi,rax
    sub rdx,rax
    jnz .write_again
    xor eax,eax
    ret
op_call:
    // No library support in the tape-only milestone: never dispatch.
    mov eax,1
    ret
    .balign 32,0x90
slot:
    .ascii "CAOIMGLX64V4::::"
    .zero 16
