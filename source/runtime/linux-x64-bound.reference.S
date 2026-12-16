// SPDX-License-Identifier: MIT
// Readable reference for the opcodes in linux-x64-bound-seed.cao.
// This file is not an input to the Cao rebuild.
.intel_syntax noprefix
.text
.global _start
_start:
    cld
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
    mov ecx,[rbx+24]
    mov edx,[rbx+28]
    cmp ecx,512
    ja fail
    cmp edx,32
    ja fail
    lea r8,[rbx+rax+32]
    imul ecx,ecx,202
    imul edx,edx,108
    lea edi,[eax+ecx+32]
    add edi,edx
    cmp edi,1048576
    ja fail
    cmp [rbx+16],edi
    jne fail
    // Context: calls 0..48, position 56, tape 64, slot 72, packages 80, bindings 88.
    sub rsp,96
    mov [rsp+72],rbx
    mov [rsp+80],r8
    lea rax,[r8+rdx]
    mov [rsp+88],rax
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
    jl op_fail
    cmp rax,16777215
    jg op_fail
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
    jle op_fail
    add rsi,rax
    sub rdx,rax
    jnz .write_again
    xor eax,eax
    ret
op_fail:
    mov eax,1
    ret
// Request at [rsp..4095], provider output [4096..69631].
// out size [69632], status [69640]. No result is committed until Valid.
op_call:
    mov rax,[rdi+72]
    cmp esi,[rax+24]
    jae op_fail
    push rbx
    push r12
    push r13
    push r14
    push r15
    sub rsp,69664
    mov r12,rdi
    imul esi,esi,202
    add rsi,[r12+88]
    mov r13,rsi
    mov rax,[r12+56]
    mov r14,[r12+64]
    lea r14,[r14+rax]
    cmp rax,16777214
    jg .bad_call
    // Validate result shape and bound; reserve space at current p..p+1+width.
    movzx edx,word ptr [r13+70]
    cmp edx,4096
    ja .bad_call
    add rax,rdx
    cmp rax,16777214
    jg .bad_call
    movzx eax,word ptr [r13+72]
    cmp eax,65535
    je .out_tag_ok
    cmp eax,127
    ja .bad_call
.out_tag_ok:
    movzx r10d,word ptr [r13+68]
    cmp r10d,32
    ja .bad_call
    lea r11,[r13+74]
    lea rdx,[r14+2]
    mov rdi,rsp
    mov ebx,4096
    // Copy typed or raw arguments out of tape into private transport buffer.
.arg_loop:
    test r10d,r10d
    jz .args_done
    movzx eax,word ptr [r11+2]
    cmp eax,65535
    je .raw_arg
    cmp eax,127
    ja .bad_call
    sub ebx,1
    jb .bad_call
    stosb
.raw_arg:
    movzx ecx,word ptr [r11]
    sub ebx,ecx
    jb .bad_call
    mov rax,rdx
    sub rax,[r12+64]
    add rax,rcx
    cmp rax,16777216
    jg .bad_call
    mov rsi,rdx
    add rdx,rcx
    rep movsb
    add r11,4
    dec r10d
    jmp .arg_loop
.args_done:
    mov r15,rdi
    sub r15,rsp
    // Exact padded 64-byte package name, unique match. Only locked bytes enter this image.
    mov rax,[r12+72]
    mov r10d,[rax+28]
    mov r11,[r12+80]
    xor ebx,ebx
.route_loop:
    test r10d,r10d
    jz .route_done
    mov rsi,r11
    mov rdi,r13
    mov ecx,8
    repe cmpsq
    jne .route_next
    test rbx,rbx
    jnz .bad_call
    mov rbx,r11
.route_next:
    add r11,108
    dec r10d
    jmp .route_loop
.route_done:
    test rbx,rbx
    jz .bad_route
    cmp byte ptr [rbx],0
    je .bad_call
    movzx edi,word ptr [r13+64]
    movzx esi,word ptr [r13+66]
    test edi,edi
    jz .bad_route
    test esi,esi
    jz .bad_route
    mov qword ptr [rsp+69632],0
    mov word ptr [rsp+69640],0
    mov edx,[rbx+100]
    test edx,edx
    jz .builtin
    // Check the entry is within the named provider's interval. Upper bound
    // is the closest other provider start, or the end of code for the last.
    mov rax,[r12+72]
    mov r8d,[rax+20]
    add r8d,32
    mov r9d,[rbx+96]
    cmp r9d,32
    jbe .bad_call
    test r9d,15
    jnz .bad_call
    cmp edx,r9d
    jb .bad_call
    cmp edx,r8d
    jae .bad_call
    mov r11,[r12+80]
.provider_extent:
    cmp r11,[r12+88]
    jae .extent_done
    cmp r11,rbx
    je .extent_next
    mov ecx,[r11+96]
    test ecx,ecx
    jz .extent_next
    cmp ecx,r9d
    je .bad_call
    jb .extent_next
    cmp edx,ecx
    jae .bad_call
.extent_next:
    add r11,108
    jmp .provider_extent
.extent_done:
    cmp edi,11
    jbe .bad_route
    movzx ecx,word ptr [rbx+104]
    cmp edi,ecx
    jb .bad_route
    movzx ecx,word ptr [rbx+106]
    cmp edi,ecx
    ja .bad_route
    add rax,rdx
    mov rdx,rsp
    mov rcx,r15
    lea r8,[rsp+4096]
    lea r9,[rsp+69632]
    lea r10,[rsp+69640]
    sub rsp,16
    mov [rsp],r10
    call rax
    add rsp,16
    test eax,eax
    jnz .backend_failure
    jmp .check_result
.builtin:
    cmp qword ptr [rbx+96],0
    jne .bad_call
    cmp dword ptr [rbx+104],0
    jne .bad_call
    movabs rax,0x66696e752d6f6163
    cmp [rbx],rax
    jne .bad_route
    cmp qword ptr [rbx+8],0x646569
    jne .bad_route
    mov rax,[rbx+16]
    or rax,[rbx+24]
    or rax,[rbx+32]
    or rax,[rbx+40]
    or rax,[rbx+48]
    or rax,[rbx+56]
    jne .bad_route
    cmp dword ptr [rbx+64],0x2e342e30
    jne .bad_route
    cmp dword ptr [rbx+68],0x00000030
    jne .bad_route
    mov rax,[rbx+72]
    or rax,[rbx+80]
    or rax,[rbx+88]
    jne .bad_route
    cmp edi,1
    jne .pipe
    cmp esi,27
    jne .unsupported
    cmp r15,6
    jne .bad_layout
    cmp byte ptr [rsp],2
    jne .bad_layout
    cmp byte ptr [rsp+3],2
    jne .bad_layout
    movzx eax,word ptr [rsp+1]
    movzx ecx,word ptr [rsp+4]
    add eax,ecx
    cmp eax,65535
    ja .overflow
    mov byte ptr [rsp+4096],2
    mov [rsp+4097],ax
    mov qword ptr [rsp+69632],3
    jmp .check_result
.pipe:
    cmp edi,3
    jne .unsupported
    cmp esi,3
    jne .unsupported
    mov rcx,r15
    mov [rsp+69632],rcx
    lea rdi,[rsp+4096]
    mov rsi,rsp
    jrcxz .check_result
.invert_byte:
    lodsb
    not al
    stosb
    loop .invert_byte
.check_result:
    movzx eax,word ptr [rsp+69640]
    test eax,eax
    jnz .finish
    movzx ecx,word ptr [r13+70]
    mov edx,ecx
    lea rsi,[rsp+4096]
    movzx eax,word ptr [r13+72]
    cmp eax,65535
    je .length
    inc edx
.length:
    cmp [rsp+69632],rdx
    jne .bad_layout
    cmp eax,65535
    je .copy
    cmp [rsi],al
    jne .bad_layout
    inc rsi
.copy:
    lea rdi,[r14+2]
    rep movsb
    xor eax,eax
    jmp .finish
.overflow:
    mov eax,6
    jmp .finish
.unsupported:
    // This experimental runtime never presents an unimplemented standard route as usable.
    jmp .bad_route
.bad_route:
    mov eax,0xff01
    jmp .finish
.bad_layout:
    mov eax,0xff02
    jmp .finish
.backend_failure:
    mov eax,0xff03
.finish:
    mov [r14],ax
    xor eax,eax
    jmp .return
.bad_call:
    mov eax,1
.return:
    add rsp,69664
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbx
    ret
    .balign 32,0x90
slot:
    .ascii "CAOIMGLX64V4::::"
    .zero 16
