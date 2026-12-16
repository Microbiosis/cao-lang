// SPDX-License-Identifier: MIT
// Readable reference for the opcodes in linux-x64-cli-seed.cao.
// This file is not an input to the Cao rebuild.
.intel_syntax noprefix
.text
.global _start
_start:
    cld
    xor r15d,r15d
    mov r12,rsp
    mov eax,[r12]
    cmp eax,1
    je .arguments_ok
    mov r15d,-1                # enable diagnostic for malformed CLI arguments
    cmp eax,3
    je .default_target
    cmp eax,4
    jne fail
    mov rsi,[r12+16]
    lea rdi,[rip+target_win]
    call streq
    test eax,eax
    jnz .is_win
    mov rsi,[r12+16]
    lea rdi,[rip+target_x64]
    call streq
    test eax,eax
    jnz .is_x64
    mov rsi,[r12+16]
    lea rdi,[rip+target_arm]
    call streq
    test eax,eax
    jnz .is_arm
    mov rsi,[r12+16]
    lea rdi,[rip+target_rv]
    call streq
    test eax,eax
    jz fail
    mov r15d,4
    jmp .explicit
.is_win:
    mov r15d,1
    jmp .explicit
.is_x64:
    mov r15d,2
    jmp .explicit
.is_arm:
    mov r15d,3
.explicit:
    add r12,8
    jmp .file_args
.default_target:
    mov r15d,2
.file_args:
    mov r13,[r12+16]
    mov r14,[r12+24]
.arguments_ok:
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
    // File mode is compiler-only; normal bound applications only take zero arguments.
    test r15d,r15d
    jz .context
    cmp qword ptr [rbx+24],0
    jne fail
.context:
    // Keep all original library ABI offsets. Compiler I/O state follows them.
    sub rsp,176
    mov r12,rsp
    mov [rsp+96],r15d
    mov [rsp+100],r15d
    mov qword ptr [rsp+104],0
    mov qword ptr [rsp+136],0
    mov qword ptr [rsp+144],0
    mov dword ptr [rsp+160],0
    mov dword ptr [rsp+112],0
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
    test r15d,r15d
    jz .allocate
    mov eax,257                # openat(AT_FDCWD, source, O_CLOEXEC|O_NONBLOCK)
    mov edi,-100
    mov rsi,r13
    mov edx,0x80800
    syscall
    test eax,eax
    js fail
    mov [r12+112],eax
    mov edi,eax
    sub rsp,144                # Linux x86-64 struct stat
    mov rsi,rsp
    mov eax,5                  # fstat
    syscall
    test eax,eax
    js fail
    mov eax,[rsp+24]
    and eax,0xf000
    cmp eax,0x8000
    jne fail
    add rsp,144
.allocate:
    xor edi,edi
    mov esi,34088448           # 32 MiB tape + 529920 bytes of output + 4096-byte input
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    lea rcx,[rax+16777216]
    mov [r12+64],rcx
    lea rcx,[rax+33554432]
    mov [r12+120],rcx
    lea rcx,[rax+34084352]
    mov [r12+152],rcx
    mov rdi,r12
    add rbx,32
    call rbx
    test r15d,r15d
    jz .app_exit
    test eax,eax
    jnz fail
    cmp qword ptr [r12+104],529920
    jne fail
    cmp dword ptr [r12+160],1
    jne fail
    mov r13,[r12+120]
    cmp r15d,1
    je .verify_pe
    cmp dword ptr [r13],0x464c457f
    jne fail
    cmp word ptr [r13+4],0x0102
    jne fail
    mov eax,62
    cmp r15d,2
    je .check_elf
    mov eax,183
    cmp r15d,3
    je .check_elf
    mov eax,243
.check_elf:
    cmp [r13+18],ax
    jne fail
    jmp .ready
.verify_pe:
    cmp word ptr [r13],0x5a4d
    jne fail
    mov eax,[r13+60]
    cmp eax,529894
    ja fail
    cmp dword ptr [r13+rax],0x4550
    jne fail
    cmp word ptr [r13+rax+4],0x8664
    jne fail
    cmp word ptr [r13+rax+24],0x20b
    jne fail
.ready:
    call publish_image
    test eax,eax
    jnz fail
.app_exit:
    mov edi,eax
    jmp exit
fail:
    cmp r15d,0
    je .failed_exit
    mov edi,2
    lea rsi,[rip+compile_error]
    mov edx,compile_error_end-compile_error
    mov eax,1
    syscall
.failed_exit:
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
    cmp dword ptr [rdi+96],0
    jne compiler_read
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
    cmp dword ptr [rdi+96],0
    jne compiler_emit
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
// SysV string equality; compare up to the first NUL, never read a longer suffix.
streq:
    lodsb
    scasb
    jne .different
    test al,al
    jnz streq
    mov eax,1
    ret
.different:
    xor eax,eax
    ret
compiler_read:
    mov eax,[rdi+100]
    test eax,eax
    jz .read_file
    mov dword ptr [rdi+100],0
    mov [rsi],al
    xor eax,eax
    ret
.read_file:
    mov r8,rsi                # current tape cell, untouched by syscall
    mov r9,rdi                # context
    mov rdx,[r9+136]
    cmp rdx,[r9+144]
    jb .take_input
    cmp dword ptr [r9+160],0
    jne .eof_byte
    mov edi,[r9+112]
    mov rsi,[r9+152]
    mov edx,4096
.read_file_again:
    xor eax,eax
    syscall
    cmp rax,-4
    je .read_file_again
    test rax,rax
    js op_fail
    jz .set_eof
    mov [r9+144],rax
    xor edx,edx
.take_input:
    mov rax,[r9+152]
    mov al,[rax+rdx]
    test al,al
    jz op_fail                # actual NUL in a regular .cao file is invalid
    mov [r8],al
    inc rdx
    mov [r9+136],rdx
    xor eax,eax
    ret
.set_eof:
    mov dword ptr [r9+160],1
.eof_byte:
    mov byte ptr [r8],0
    xor eax,eax
    ret
compiler_emit:
    test esi,esi
    jnz op_fail
    mov rcx,[rdi+104]
    cmp rcx,529920
    jae op_fail
    mov dl,[rax]
    mov rax,[rdi+120]
    mov [rax+rcx],dl
    inc qword ptr [rdi+104]
    xor eax,eax
    ret
// r13: validated image bytes; r14: output pathname.
// Stage in the same directory, publish via hard link without replacement.
publish_image:
    push rbx
    push rbp
    sub rsp,4112
    mov rsi,r14
    mov rdi,rsp
    mov rbp,rsp
    xor ecx,ecx
.path:
    lodsb
    test al,al
    jz .path_end
    cmp ecx,4095
    jae .publish_fail
    stosb
    inc ecx
    cmp al,47
    cmove rbp,rdi
    jmp .path
.path_end:
    cmp rdi,rbp
    je .publish_fail
    lea rax,[rsp+4073]
    cmp rbp,rax
    ja .publish_fail
    lea rdi,[rsp+4096]
    mov esi,8
    xor edx,edx
.random:
    mov eax,318
    syscall
    cmp rax,-4
    je .random
    cmp eax,8
    jne .publish_fail
    mov dword ptr [rbp],0x6f61632e
    mov byte ptr [rbp+4],45
    lea rdi,[rbp+5]
    mov rax,[rsp+4096]
    lea rsi,[rip+hex_digits]
    mov ecx,16
.hex:
    mov edx,eax
    and edx,15
    mov dl,[rsi+rdx]
    mov [rdi],dl
    inc rdi
    shr rax,4
    loop .hex
    mov byte ptr [rdi],0
    mov rdi,rsp
    mov esi,0x800c1
    mov edx,384               # 0600 staging
    mov eax,2
    syscall
    test eax,eax
    js .publish_fail
    mov ebx,eax
    mov edi,ebx
    mov rsi,r13
    mov edx,529920
.write_image:
    mov eax,1
    syscall
    cmp rax,-4
    je .write_image
    test rax,rax
    jle .close_error
    add rsi,rax
    sub rdx,rax
    jnz .write_image
    mov esi,493               # 0755 final mode, independent of umask
    mov eax,91                # fchmod
    syscall
    test eax,eax
    jnz .close_error
    mov eax,3
    syscall
    test eax,eax
    jnz .remove_error
    mov rdi,rsp
    mov rsi,r14
    mov eax,86                # link; never replace an existing destination
    syscall
    test eax,eax
    setne bl
    jmp .remove_stage
.close_error:
    mov edi,ebx
    mov eax,3
    syscall
.remove_error:
    mov bl,1
.remove_stage:
    mov rdi,rsp
    mov eax,87
    syscall
    movzx eax,bl
    jmp .publish_done
.publish_fail:
    mov eax,1
.publish_done:
    add rsp,4112
    pop rbp
    pop rbx
    ret
target_win: .asciz "win64"
target_x64: .asciz "linux-x64"
target_arm: .asciz "linux-arm64"
target_rv: .asciz "linux-riscv64"
hex_digits: .ascii "0123456789abcdef"
compile_error: .ascii "cao: invalid source, incomplete emission, or output unavailable\n"
compile_error_end:
    .balign 32,0x90
slot:
    .ascii "CAOIMGLX64V4::::"
    .zero 16
