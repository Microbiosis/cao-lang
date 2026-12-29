// SPDX-License-Identifier: MIT
// Readable reference for the opcodes in linux-x64-image-seed.cao.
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
    lea rdi,[rip+emit_bound]
    call streq
    test eax,eax
    jnz .is_image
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
.is_image:
    mov r15d,5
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
    jnz .image_has_app
    cmp r15d,5
    jne fail
    cmp dword ptr [rbx+16],0
    jne fail
    cmp qword ptr [rbx+24],0
    jne fail
    cmp byte ptr [rbx+32],0xcc
    jne fail
    lea r8,[rbx+32]
    xor edx,edx
    jmp .context
.image_has_app:
    mov ecx,[rbx+24]
    mov edx,[rbx+28]
    cmp ecx,512
    ja fail
    cmp edx,32
    ja fail
    lea r8,[rbx+rax+32]
    imul ecx,ecx,202
    imul edx,edx,108
    lea rdi,[rax+rcx+32]
    add rdi,rdx
    mov esi,-1
    cmp rdi,rsi
    ja fail
    cmp [rbx+16],edi
    jne fail
    mov esi,0x400000
    cmp qword ptr [rsi+32],64
    jne fail
    cmp word ptr [rsi+54],56
    jne fail
    movzx ecx,word ptr [rsi+56]
    cmp ecx,2
    jb fail
    cmp ecx,72
    ja fail
    lea r10,[rbx+rdi]          # end of metadata
    cmp ecx,2
    jne .split_extent
    mov rcx,[rsi+96]
    cmp rcx,[rsi+104]
    jne fail
    mov rax,r10
    sub rax,rsi
    cmp rax,rcx
    ja fail
    # Unsplit bound applications occupy their exact extent; compiler
    # installation retains the separate fixed bootstrap slot.
    cmp qword ptr [rbx+24],0
    je .extent_ok
    cmp rax,rcx
    jne fail
    jmp .extent_ok
.split_extent:
    # RW/dynamic post-link images have multiple segments; require the
    # entire metadata table to be inside a readable, file-backed PT_LOAD.
    lea rax,[rsi+64]
.check_load:
    cmp dword ptr [rax],1
    jne .next_load
    test dword ptr [rax+4],4
    jz .next_load
    mov r9,[rax+16]
    cmp r8,r9
    jb .next_load
    add r9,[rax+32]
    jc fail
    cmp r10,r9
    jbe .extent_ok
.next_load:
    add rax,56
    dec ecx
    jnz .check_load
    jmp fail
.extent_ok:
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
    mov esi,34092544           # 32 MiB tape + 529920 bytes of output + 4096-byte input
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    cmp r15d,5
    je build_bound_image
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
    mov r15d,529920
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
    cmp edi,7
    je .parallel
    cmp edi,8
    je .compute
    cmp edi,9
    je .byte
    cmp edi,2
    je .state
    cmp edi,10
    je .tensor
    cmp edi,11
    je .geometry
    cmp edi,4
    je .typecheck
    cmp edi,5
    je .coroutine
    cmp edi,6
    je .async
    cmp edi,1
    jne .pipe
    cmp esi,1
    jb .unsupported
    cmp esi,3
    jbe .big_decimal
    cmp esi,5
    je .float
    cmp esi,6
    je .float
    cmp esi,7
    je .float
    cmp esi,8
    je .float
    cmp esi,9
    je .float
    cmp esi,11
    je .float
    cmp esi,12
    je .float
    cmp esi,13
    je .float
    cmp esi,14
    je .float
    cmp esi,15
    je .float
    cmp esi,16
    je .float
    cmp esi,17
    je .float
    cmp esi,18
    je .float
    cmp esi,19
    je .float
    cmp esi,10
    je .matrix
    cmp esi,4
    je .vector
    cmp esi,34
    je .vector
    cmp esi,35
    je .vector
    cmp esi,36
    je .vector
    cmp esi,22
    je .compare_div
    cmp esi,23
    je .compare_div
    cmp esi,28
    je .compare_div
    cmp esi,29
    je .compare_div
    cmp esi,20
    je .arith20
    cmp esi,21
    je .arith21
    cmp esi,24
    je .arith24
    cmp esi,25
    je .arith25
    cmp esi,26
    je .arith26
    cmp esi,27
    je .arith27
    cmp esi,30
    je .arith30
    cmp esi,31
    je .arith31
    cmp esi,32
    je .arith32
    cmp esi,33
    je .arith33
    jmp .unsupported
 .parallel:
    cmp esi,1
    jne .unsupported
    mov rdi,rsp
    mov rsi,r15
    lea rdx,[rsp+4096]
    call parallel_native
    test eax,eax
    jnz .finish
    mov [rsp+69632],rdx
    jmp .check_result
.arith20:
    cmp r15,3
    jne .bad_layout
    cmp byte ptr [rsp],3
    jne .bad_layout
    movsx eax,word ptr [rsp+1]
    mov ecx,eax
    neg ecx
    test eax,eax
    cmovs eax,ecx
    jmp .signed_value
.arith21:
    cmp r15,6
    jne .bad_layout
    cmp byte ptr [rsp],3
    jne .bad_layout
    movsx eax,word ptr [rsp+1]
    cmp byte ptr [rsp+3],3
    jne .bad_layout
    movsx ecx,word ptr [rsp+4]
    add eax,ecx
    jmp .signed_value
.arith24:
    cmp r15,6
    jne .bad_layout
    cmp byte ptr [rsp],3
    jne .bad_layout
    movsx eax,word ptr [rsp+1]
    cmp byte ptr [rsp+3],3
    jne .bad_layout
    movsx ecx,word ptr [rsp+4]
    imul eax,ecx
    jmp .signed_value
.arith25:
    cmp r15,3
    jne .bad_layout
    cmp byte ptr [rsp],3
    jne .bad_layout
    movsx eax,word ptr [rsp+1]
    neg eax
    jmp .signed_value
.arith26:
    cmp r15,6
    jne .bad_layout
    cmp byte ptr [rsp],3
    jne .bad_layout
    movsx eax,word ptr [rsp+1]
    cmp byte ptr [rsp+3],3
    jne .bad_layout
    movsx ecx,word ptr [rsp+4]
    sub eax,ecx
    jmp .signed_value
.arith27:
    cmp r15,6
    jne .bad_layout
    cmp byte ptr [rsp],2
    jne .bad_layout
    movzx eax,word ptr [rsp+1]
    cmp byte ptr [rsp+3],2
    jne .bad_layout
    movzx ecx,word ptr [rsp+4]
    add eax,ecx
    jmp .unsigned_value
.arith30:
    cmp r15,6
    jne .bad_layout
    cmp byte ptr [rsp],2
    jne .bad_layout
    movzx eax,word ptr [rsp+1]
    cmp byte ptr [rsp+3],2
    jne .bad_layout
    movzx ecx,word ptr [rsp+4]
.gcd_loop:
    test ecx,ecx
    jz .unsigned_value
    xor edx,edx
    div ecx
    mov eax,ecx
    mov ecx,edx
    jmp .gcd_loop
    jmp .unsigned_value
.arith31:
    cmp r15,3
    jne .bad_layout
    cmp byte ptr [rsp],2
    jne .bad_layout
    movzx eax,word ptr [rsp+1]
    mov ecx,1
    xor edx,edx
.sqrt_loop:
    cmp eax,ecx
    jb .sqrt_done
    sub eax,ecx
    add ecx,2
    inc edx
    jmp .sqrt_loop
.sqrt_done:
    mov eax,edx
    jmp .unsigned_value
.arith32:
    cmp r15,6
    jne .bad_layout
    cmp byte ptr [rsp],2
    jne .bad_layout
    movzx eax,word ptr [rsp+1]
    cmp byte ptr [rsp+3],2
    jne .bad_layout
    movzx ecx,word ptr [rsp+4]
    imul eax,ecx
    jmp .unsigned_value
.arith33:
    cmp r15,6
    jne .bad_layout
    cmp byte ptr [rsp],2
    jne .bad_layout
    movzx eax,word ptr [rsp+1]
    cmp byte ptr [rsp+3],2
    jne .bad_layout
    movzx ecx,word ptr [rsp+4]
    sub eax,ecx
    jmp .unsigned_value
.signed_value:
    cmp eax,-32768
    jl .overflow
    cmp eax,32767
    jg .overflow
    mov byte ptr [rsp+4096],3
    jmp .store_value
.unsigned_value:
    cmp eax,65535
    ja .overflow
    mov byte ptr [rsp+4096],2
.store_value:
    mov [rsp+4097],ax
    mov qword ptr [rsp+69632],3
    jmp .check_result
.compare_div:
    cmp r15,6
    jne .invalid_request
    cmp esi,26
    ja .udiv_cmp
    cmp byte ptr [rsp],3
    jne .type_error
    cmp byte ptr [rsp+3],3
    jne .type_error
    movsx eax,word ptr [rsp+1]
    movsx ecx,word ptr [rsp+4]
    cmp esi,22
    je .order_signed
    test ecx,ecx
    jz .overflow
    cmp eax,-32768
    jne .idiv_ready
    cmp ecx,-1
    je .overflow
.idiv_ready:
    cdq
    idiv ecx
    mov byte ptr [rsp+4096],6
    jmp .pair_result
.udiv_cmp:
    cmp byte ptr [rsp],2
    jne .type_error
    cmp byte ptr [rsp+3],2
    jne .type_error
    movzx eax,word ptr [rsp+1]
    movzx ecx,word ptr [rsp+4]
    cmp esi,28
    je .order_signed
    test ecx,ecx
    jz .overflow
    xor edx,edx
    div ecx
    mov byte ptr [rsp+4096],5
.pair_result:
    mov [rsp+4097],ax
    mov [rsp+4099],dx
    mov qword ptr [rsp+69632],5
    jmp .check_result
.order_signed:
    cmp eax,ecx
    mov eax,0
    je .order_ret
    mov eax,255
    jl .order_ret
    mov eax,1
.order_ret:
    mov byte ptr [rsp+4096],7
    jmp .ret_byte
.compute:
    cmp esi,2
    je .float_root_square
    cmp esi,3
    je .row_dot
.compute_i16_gcd:
    cmp esi,1
    jne .unsupported
    cmp r15,6
    jne .invalid_request
    cmp byte ptr [rsp],3
    jne .type_error
    cmp byte ptr [rsp+3],3
    jne .type_error
    movsx eax,word ptr [rsp+1]
    mov edx,eax
    neg edx
    test eax,eax
    cmovs eax,edx
    movsx ecx,word ptr [rsp+4]
    mov edx,ecx
    neg edx
    test ecx,ecx
    cmovs ecx,edx
    jmp .gcd_loop
.byte:
    cmp esi,1
    jb .not_found
    cmp esi,7
    ja .not_found
    cmp esi,6
    je .byte_sum
    cmp esi,7
    je .byte_hex
    cmp r15,4
    jne .invalid_request
    cmp byte ptr [rsp],1
    jne .type_error
    cmp byte ptr [rsp+2],1
    jne .type_error
    movzx eax,byte ptr [rsp+1]
    movzx ecx,byte ptr [rsp+3]
    cmp esi,1
    je .byte_add
    cmp esi,2
    je .byte_sub
    cmp esi,3
    je .byte_mul
    cmp esi,5
    je .order_signed
    xor edx,edx
    test ecx,ecx
    jnz .byte_divide
    mov edx,eax
    xor eax,eax
    jmp .byte_div_return
.byte_divide:
    div ecx
.byte_div_return:
    mov byte ptr [rsp+4096],1
    mov [rsp+4097],al
    mov byte ptr [rsp+4098],1
    mov [rsp+4099],dl
    mov qword ptr [rsp+69632],4
    jmp .check_result
.byte_add:
    add eax,ecx
    jmp .ret_u8
.byte_sub:
    sub eax,ecx
    jmp .ret_u8
.byte_mul:
    imul eax,ecx
    jmp .ret_u8
.byte_sum:
    cmp r15,2
    jb .invalid_request
    cmp byte ptr [rsp],17
    jne .type_error
    movzx ecx,byte ptr [rsp+1]
    lea eax,[rcx+2]
    cmp r15,rax
    jne .invalid_request
    lea rsi,[rsp+2]
    xor eax,eax
    test ecx,ecx
    jz .ret_u8
.byte_sum_loop:
    add al,[rsi]
    inc rsi
    loop .byte_sum_loop
    jmp .ret_u8
.byte_hex:
    cmp r15,2
    jne .invalid_request
    cmp byte ptr [rsp],1
    jne .type_error
    movzx eax,byte ptr [rsp+1]
    lea rdx,[rip+.byte_hex_digits]
    mov ecx,eax
    shr ecx,4
    and eax,15
    mov cl,[rdx+rcx]
    mov al,[rdx+rax]
    mov [rsp+4096],cl
    mov [rsp+4097],al
    mov qword ptr [rsp+69632],2
    jmp .check_result
.byte_hex_digits:
    .ascii "0123456789ABCDEF"
.vector:
    mov [rsp+69656],esi
    mov rsi,rsp
    mov rdi,r15
    call .scan_field
    test eax,eax
    jnz .finish
    mov [rsp+69648],ecx
    mov edi,r15d
    sub edi,ecx
    lea rsi,[rsp+rcx]
    call .scan_field
    test eax,eax
    jnz .finish
    cmp ecx,edi
    jne .invalid_request
    cmp byte ptr [rsp],17
    jne .type_error
    cmp byte ptr [rsi],17
    jne .type_error
    movzx ecx,byte ptr [rsp+1]
    test ecx,ecx
    jz .range_error
    cmp ecx,8
    ja .range_error
    cmp cl,[rsi+1]
    jne .range_error
    lea rdi,[rsp+2]
    add rsi,2
    mov edx,[rsp+69656]
    cmp edx,4
    je .cross
    cmp edx,35
    je .dot
    mov [rsp+4097],cl
    lea eax,[rcx*2+2]
    mov [rsp+69632],rax
    mov byte ptr [rsp+4096],18
    cmp edx,34
    je .vector_add
    mov byte ptr [rsp+4096],19
.vector_add:
    xor r8d,r8d
.vector_loop:
    movzx eax,byte ptr [rdi+r8]
    movzx ebx,byte ptr [rsi+r8]
    cmp edx,34
    jne .vector_sub
    add eax,ebx
    jmp .vector_store
.vector_sub:
    sub eax,ebx
.vector_store:
    mov [rsp+r8*2+4098],ax
    inc r8d
    cmp r8d,ecx
    jb .vector_loop
    jmp .check_result
.dot:
    xor r8d,r8d
    xor eax,eax
.dot_loop:
    movzx edx,byte ptr [rdi+r8]
    movzx ebx,byte ptr [rsi+r8]
    imul edx,ebx
    add eax,edx
    inc r8d
    cmp r8d,ecx
    jb .dot_loop
    jmp .unsigned_value
.cross:
    cmp ecx,3
    jne .range_error
    mov word ptr [rsp+4096],0x0314
    mov qword ptr [rsp+69632],14
    movzx eax,byte ptr [rdi+1]
    movzx ecx,byte ptr [rsi+2]
    imul eax,ecx
    movzx edx,byte ptr [rdi+2]
    movzx ecx,byte ptr [rsi+1]
    imul edx,ecx
    sub eax,edx
    mov [rsp+4098],eax
    movzx eax,byte ptr [rdi+2]
    movzx ecx,byte ptr [rsi+0]
    imul eax,ecx
    movzx edx,byte ptr [rdi+0]
    movzx ecx,byte ptr [rsi+2]
    imul edx,ecx
    sub eax,edx
    mov [rsp+4102],eax
    movzx eax,byte ptr [rdi+0]
    movzx ecx,byte ptr [rsi+1]
    imul eax,ecx
    movzx edx,byte ptr [rdi+1]
    movzx ecx,byte ptr [rsi+0]
    imul edx,ecx
    sub eax,edx
    mov [rsp+4106],eax
    jmp .check_result
// Native encoded-value field scanner. rsi=start, edi=remaining; ecx=width.
.scan_field:
    test edi,edi
    jz .scan_bad
    movzx eax,byte ptr [rsi]
    mov ecx,2
    cmp eax,1
    je .scan_done
    cmp eax,7
    je .scan_done
    cmp eax,8
    je .scan_done
    cmp eax,48
    je .scan_done
    mov ecx,3
    cmp eax,2
    jb .scan_type
    cmp eax,4
    jbe .scan_done
    mov ecx,5
    cmp eax,6
    jbe .scan_done
    mov ecx,6
    cmp eax,9
    je .scan_done
    cmp eax,17
    jb .scan_type
    cmp eax,20
    jbe .scan_vector
    cmp eax,22
    jbe .scan_matrix
    cmp eax,32
    je .scan_decimal
    cmp eax,33
    jne .scan_type
.scan_decimal:
    mov ecx,1
.scan_dec_loop:
    cmp ecx,edi
    jae .scan_bad
    cmp byte ptr [rsi+rcx],10
    lea ecx,[rcx+1]
    jne .scan_dec_loop
    jmp .scan_done
.scan_vector:
    cmp edi,2
    jb .scan_bad
    movzx ecx,byte ptr [rsi+1]
    cmp eax,17
    je .scan_vec_finish
    add ecx,ecx
    cmp eax,20
    jne .scan_vec_finish
    add ecx,ecx
.scan_vec_finish:
    add ecx,2
    jmp .scan_done
.scan_matrix:
    cmp edi,3
    jb .scan_bad
    movzx ecx,byte ptr [rsi+1]
    movzx edx,byte ptr [rsi+2]
    imul ecx,edx
    cmp eax,22
    jne .scan_mat_finish
    add ecx,ecx
.scan_mat_finish:
    add ecx,3
.scan_done:
    cmp ecx,edi
    ja .scan_bad
    xor eax,eax
    ret
.scan_bad:
    mov eax,2
    ret
.scan_type:
    mov eax,5
    ret
.types_raw:
    test r15,r15
    jz .invalid_request
    movzx eax,byte ptr [rsp]
    mov ecx,2
    cmp eax,1
    je .read_scalar
    cmp eax,8
    je .read_scalar
    inc ecx
    cmp eax,2
    je .read_scalar
    cmp eax,3
    jne .type_error
.read_scalar:
    cmp r15,rcx
    jb .invalid_request
    movzx edx,byte ptr [rsp+1]
    cmp eax,8
    jne .scalar_word
    cmp edx,1
    ja .invalid_request
.scalar_word:
    cmp ecx,3
    jne .raw_scalar_ready
    movzx edx,word ptr [rsp+1]
.raw_scalar_ready:
    cmp esi,73
    je .cast_scalar
    cmp r15,rcx
    jne .invalid_request
    jmp .write_scalar
.cast_scalar:
    lea r8,[rcx+2]
    cmp r15,r8
    jne .invalid_request
    cmp byte ptr [rsp+rcx],1
    jne .type_error
    cmp eax,3
    jne .cast_tag
    movsx edx,dx
.cast_tag:
    movzx eax,byte ptr [rsp+rcx+1]
    mov ecx,2
    cmp eax,1
    je .cast_u8
    cmp eax,8
    je .cast_bool
    inc ecx
    cmp eax,2
    je .cast_u16
    cmp eax,3
    jne .type_error
    cmp edx,32767
    jg .range_error
    jmp .write_scalar
.cast_u8:
    cmp edx,255
    ja .range_error
    jmp .write_scalar
.cast_bool:
    cmp edx,1
    ja .range_error
    jmp .write_scalar
.cast_u16:
    test edx,edx
    js .range_error
.write_scalar:
    mov [rsp+4096],al
    mov [rsp+4097],dx
    mov [rsp+69632],rcx
    jmp .check_result
.row_dot:
    cmp esi,3
    jne .unsupported
    mov byte ptr [rsp+4532],1
    jmp .matrix_scan
.matrix:
    mov byte ptr [rsp+4532],0
.matrix_scan:
    mov rsi,rsp
    mov edi,r15d
    call .scan_field
    test eax,eax
    jnz .finish
    sub edi,ecx
    add rsi,rcx
    mov [rsp+4504],rsi
    call .scan_field
    test eax,eax
    jnz .finish
    sub edi,ecx
    add rsi,rcx
    cmp byte ptr [rsp+4532],0
    je .matrix_scan_end
    mov [rsp+4512],rsi
    call .scan_field
    test eax,eax
    jnz .finish
    sub edi,ecx
    add rsi,rcx
    mov [rsp+4520],rsi
    call .scan_field
    test eax,eax
    jnz .finish
    sub edi,ecx
.matrix_scan_end:
    test edi,edi
    jnz .invalid_request
    cmp byte ptr [rsp],21
    jne .type_error
    mov r9,[rsp+4504]
    cmp byte ptr [r9],21
    jne .type_error
    movzx r10d,byte ptr [rsp+1]
    movzx r11d,byte ptr [rsp+2]
    movzx ebx,byte ptr [r9+2]
    cmp byte ptr [rsp+4532],0
    je .matrix_dim
    mov rax,[rsp+4512]
    cmp byte ptr [rax],1
    jne .type_error
    mov rdx,[rsp+4520]
    cmp byte ptr [rdx],17
    jne .type_error
    movzx ecx,byte ptr [rax+1]
    mov [rsp+4528],ecx
    cmp ecx,r10d
    jae .range_error
    cmp bl,[rdx+1]
    jne .range_error
.matrix_dim:
    test r10d,r10d
    jz .range_error
    cmp r10d,8
    ja .range_error
    test r11d,r11d
    jz .range_error
    cmp r11d,8
    ja .range_error
    test ebx,ebx
    jz .range_error
    cmp ebx,8
    ja .range_error
    cmp r11b,[r9+1]
    jne .range_error
    mov byte ptr [rsp+4096],22
    mov [rsp+4097],r10b
    mov [rsp+4098],bl
    mov eax,r10d
    imul eax,ebx
    lea eax,[rax*2+3]
    mov [rsp+69632],rax
    lea r8,[rsp+3]
    add r9,3
    xor esi,esi
.matrix_i:
    xor edi,edi
.matrix_j:
    xor ecx,ecx
    xor edx,edx
.matrix_k:
    mov eax,esi
    imul eax,r11d
    add eax,ecx
    movzx r15d,byte ptr [r8+rax]
    mov eax,ecx
    imul eax,ebx
    add eax,edi
    movzx eax,byte ptr [r9+rax]
    imul eax,r15d
    add edx,eax
    inc ecx
    cmp ecx,r11d
    jb .matrix_k
    cmp edx,65535
    ja .overflow
    mov eax,esi
    imul eax,ebx
    add eax,edi
    mov [rsp+rax*2+4099],dx
    inc edi
    cmp edi,ebx
    jb .matrix_j
    inc esi
    cmp esi,r10d
    jb .matrix_i
    cmp byte ptr [rsp+4532],0
    je .check_result
    mov ecx,[rsp+4528]
    imul ecx,ebx
    lea rsi,[rsp+rcx*2+4099]
    mov rdi,[rsp+4520]
    xor ecx,ecx
    xor eax,eax
.row_dot_loop:
    movzx edx,word ptr [rsi+rcx*2]
    cmp edx,255
    ja .range_error
    movzx r8d,byte ptr [rdi+rcx+2]
    imul edx,r8d
    add eax,edx
    inc ecx
    cmp ecx,ebx
    jb .row_dot_loop
    jmp .unsigned_value
.float_root_square:
    mov dword ptr [rsp+4732],100
    cmp r15,3
    jne .invalid_request
    cmp byte ptr [rsp],4
    jne .type_error
    jmp .float_decode_a
.float:
    mov [rsp+4732],esi
    mov rsi,rsp
    mov edi,r15d
    call .scan_field
    test eax,eax
    jnz .finish
    sub edi,ecx
    add rsi,rcx
    mov [rsp+4744],rsi
    cmp dword ptr [rsp+4732],9
    ja .float_scan_end
    call .scan_field
    test eax,eax
    jnz .finish
    sub edi,ecx
.float_scan_end:
    test edi,edi
    jnz .invalid_request
    cmp dword ptr [rsp+4732],13
    jne .float_check_tags
    cmp byte ptr [rsp],1
    jne .type_error
    movzx eax,byte ptr [rsp+1]
    sub eax,1
    cmp eax,4
    ja .range_error
    lea rdx,[rip+.float_constants]
    movzx eax,word ptr [rdx+rax*2]
    jmp .float_ret
.float_constants:
    .word 0x41c9,0x41ae,0x40b5,0x3fb1,0x40cf
.float_check_tags:
    cmp byte ptr [rsp],4
    jne .type_error
    cmp dword ptr [rsp+4732],9
    ja .float_decode_a
    mov rax,[rsp+4744]
    cmp byte ptr [rax],4
    jne .type_error
.float_decode_a:
    movzx eax,word ptr [rsp+1]
    lea rdi,[rsp+4700]
    call .float_decode
    test eax,eax
    jnz .finish
    cmp dword ptr [rsp+4732],9
    ja .float_unary
    mov rax,[rsp+4744]
    movzx eax,word ptr [rax+1]
    lea rdi,[rsp+4712]
    call .float_decode
    test eax,eax
    jnz .finish
    mov edi,[rsp+4732]
    cmp edi,6
    je .float_cmp
    cmp edi,7
    je .float_div
    cmp edi,8
    je .float_mul
    cmp edi,9
    jne .float_add
    cmp dword ptr [rsp+4712],0
    je .float_add
    xor dword ptr [rsp+4720],1
.float_add:
    mov eax,[rsp+4700]
    test eax,eax
    jz .float_b
    mov ecx,[rsp+4712]
    test ecx,ecx
    jz .float_a
    mov r8d,[rsp+4704]
    mov edi,[rsp+4716]
    mov r9d,[rsp+4708]
    mov esi,[rsp+4720]
    cmp r8d,edi
    jge .float_align
    xchg r8d,edi
    xchg eax,ecx
    xchg r9d,esi
.float_align:
    sub r8d,edi
    cmp r8d,10
    jae .float_encode_pair
    xchg ecx,r8d
    shl eax,cl
    test r9d,r9d
    jz .float_add_b
    neg eax
.float_add_b:
    test esi,esi
    jz .float_sum
    neg r8d
.float_sum:
    add eax,r8d
    xor r9d,r9d
    test eax,eax
    setl r9b
    jge .float_norm_add
    neg eax
.float_norm_add:
    lea r8d,[rdi-7]
    mov ecx,1
    jmp .float_normal
.float_encode_pair:
    add edi,r8d
    mov r8d,edi
    jmp .float_pack_ret
.float_a:
    mov eax,[rsp+4700]
    mov r8d,[rsp+4704]
    mov r9d,[rsp+4708]
    jmp .float_pack_ret
.float_b:
    mov eax,[rsp+4712]
    mov r8d,[rsp+4716]
    mov r9d,[rsp+4720]
    jmp .float_pack_ret
.float_cmp:
    movzx eax,word ptr [rsp+1]
    mov rdx,[rsp+4744]
    movzx ecx,word ptr [rdx+1]
    cmp eax,ecx
    je .float_cmp_same
    cmp eax,32768
    jae .float_cmp_neg_a
    cmp ecx,32768
    jae .float_cmp_above
    jmp .order_signed
.float_cmp_neg_a:
    cmp ecx,32768
    jb .float_cmp_below
    xchg eax,ecx
    jmp .order_signed
.float_cmp_same:
    mov eax,0
    jmp .order_ret
.float_cmp_above:
    mov eax,1
    jmp .order_ret
.float_cmp_below:
    mov eax,255
    jmp .order_ret
.float_div:
    mov ecx,[rsp+4712]
    test ecx,ecx
    jz .overflow
    mov eax,[rsp+4700]
    mov r8d,[rsp+4704]
    sub r8d,[rsp+4716]
    jmp .float_sign
.float_mul:
    mov eax,[rsp+4700]
    imul eax,[rsp+4712]
    mov ecx,1
    mov r8d,[rsp+4704]
    add r8d,[rsp+4716]
    sub r8d,14
.float_sign:
    mov r9d,[rsp+4708]
    xor r9d,[rsp+4720]
    jmp .float_normal
.float_unary:
    mov edi,[rsp+4732]
    mov eax,[rsp+4700]
    mov r8d,[rsp+4704]
    mov r9d,[rsp+4708]
    cmp edi,11
    je .float_abs
    cmp edi,15
    je .float_neg
    cmp edi,17
    je .float_unit
    cmp edi,18
    je .float_sqrt
    cmp edi,100
    je .float_sqrt
    test eax,eax
    jz .float_pack_ret
    cmp r8d,7
    jge .float_pack_ret
    mov ecx,7
    sub ecx,r8d
    mov edx,eax
    mov esi,512
    xor eax,eax
    cmp ecx,8
    ja .float_round_modes
    mov esi,1
    shl esi,cl
    mov eax,edx
    shr eax,cl
    lea ecx,[rsi-1]
    and edx,ecx
.float_round_modes:
    test edx,edx
    jz .float_round_done
    cmp edi,12
    jne .float_floor
    test r9d,r9d
    jz .float_round_inc
    jmp .float_round_done
.float_floor:
    cmp edi,14
    jne .float_round_even
    test r9d,r9d
    jnz .float_round_inc
    jmp .float_round_done
.float_round_even:
    cmp edi,16
    jne .float_round_done
    add edx,edx
    cmp edx,esi
    ja .float_round_inc
    jb .float_round_done
    test eax,1
    jz .float_round_done
.float_round_inc:
    inc eax
.float_round_done:
    mov ecx,1
    xor r8d,r8d
    jmp .float_normal
.float_abs:
    xor r9d,r9d
    jmp .float_pack_ret
.float_neg:
    xor r9d,1
    jmp .float_pack_ret
.float_unit:
    test eax,eax
    jz .float_pack_ret
    mov eax,128
    xor r8d,r8d
    jmp .float_pack_ret
.float_sqrt:
    test r9d,r9d
    jnz .float_negative_root
    test eax,eax
    jz .float_square_tail
    mov edi,r8d
    sar r8d,1
    and edi,1
    lea ecx,[rdi+7]
    shl eax,cl
    mov edi,eax
    mov ecx,128
    mov edx,256
.float_sqrt_search:
    lea eax,[rcx+1]
    cmp eax,edx
    jae .float_sqrt_round
    lea esi,[rcx+rdx]
    shr esi,1
    mov eax,esi
    imul eax,esi
    cmp eax,edi
    ja .float_sqrt_high
    mov ecx,esi
    jmp .float_sqrt_search
.float_sqrt_high:
    mov edx,esi
    jmp .float_sqrt_search
.float_sqrt_round:
    lea eax,[rcx*2+1]
    imul eax,eax
    shl edi,2
    cmp edi,eax
    jbe .float_sqrt_normal
    inc ecx
.float_sqrt_normal:
    mov eax,ecx
    cmp eax,256
    jne .float_square_tail
    mov eax,128
    inc r8d
.float_square_tail:
    cmp dword ptr [rsp+4732],100
    jne .float_pack_ret
    mov [rsp+4736],eax
    mov [rsp+4740],r8d
    call .float_pack
    mov byte ptr [rsp+4096],4
    mov [rsp+4097],ax
    mov eax,[rsp+4736]
    imul eax,eax
    mov r8d,[rsp+4740]
    lea r8d,[r8*2-14]
    mov ecx,1
    xor r9d,r9d
    call .float_norm
    test edx,edx
    jnz .overflow
    mov byte ptr [rsp+4099],4
    mov [rsp+4100],ax
    mov qword ptr [rsp+69632],6
    jmp .check_result
.float_negative_root:
    cmp dword ptr [rsp+4732],100
    je .overflow
    jmp .range_error
.float_normal:
    call .float_norm
    test edx,edx
    jnz .overflow
    jmp .float_ret
.float_pack_ret:
    call .float_pack
.float_ret:
    mov byte ptr [rsp+4096],4
    jmp .store_value
// EAX packed input, RDI output (mantissa i32, exponent i32, sign i32).
.float_decode:
    mov dword ptr [rdi],0
    mov qword ptr [rdi+4],0
    test eax,eax
    jz .float_decode_ok
    movzx ecx,al
    cmp ecx,128
    jb .float_decode_fail
    shr eax,8
    mov edx,eax
    shr edx,7
    and eax,127
    jz .float_decode_fail
    sub eax,64
    mov [rdi],ecx
    mov [rdi+4],eax
    mov [rdi+8],edx
.float_decode_ok:
    xor eax,eax
    ret
.float_decode_fail:
    mov eax,2
    ret
// EAX mantissa, R8D exponent, R9D sign -> EAX packed.
.float_pack:
    test eax,eax
    jz .float_pack_done
    lea edx,[r8+64]
    shl r9d,7
    or edx,r9d
    shl edx,8
    or eax,edx
.float_pack_done:
    ret
// RAX num, RCX den, R8D power, R9D sign -> EAX packed, EDX error flag.
.float_norm:
    test eax,eax
    jz .float_norm_zero
.float_norm_up:
    cmp rax,rcx
    jae .float_norm_down
    add rax,rax
    dec r8d
    jmp .float_norm_up
.float_norm_down:
    lea rdx,[rcx*2]
    cmp rax,rdx
    jb .float_norm_ratio
    mov rcx,rdx
    inc r8d
    jmp .float_norm_down
.float_norm_ratio:
    shl rax,7
    xor edx,edx
    div rcx
    add rdx,rdx
    cmp rdx,rcx
    ja .float_norm_inc
    jb .float_norm_mantissa
    test eax,1
    jz .float_norm_mantissa
.float_norm_inc:
    inc eax
.float_norm_mantissa:
    cmp eax,256
    jne .float_norm_exponent
    mov eax,128
    inc r8d
.float_norm_exponent:
    cmp r8d,-63
    jl .float_norm_fail
    cmp r8d,63
    jg .float_norm_fail
    call .float_pack
.float_norm_zero:
    xor edx,edx
    ret
.float_norm_fail:
    mov edx,1
    ret
.geometry:
    cmp esi,5
    je .affine
    cmp esi,1
    jb .not_found
    cmp esi,4
    ja .not_found
    mov [rsp+4930],esi
    mov dword ptr [rsp+4934],4
    mov dword ptr [rsp+4938],2
    cmp esi,1
    jne .geo_not_pair
    mov dword ptr [rsp+4934],3
.geo_not_pair:
    cmp esi,2
    jne .geo_parse
    mov dword ptr [rsp+4938],3
.geo_parse:
    mov rsi,rsp
    mov edi,r15d
    lea rbx,[rsp+4800]
.geo_point:
    call .geom_tensor
    test eax,eax
    jnz .finish
    cmp byte ptr [rdx+1],3
    jne .type_error
    cmp byte ptr [rdx+2],1
    jne .range_error
    mov ecx,[rsp+4938]
    movzx eax,word ptr [rdx+3]
    cmp ecx,eax
    jne .range_error
    movsx eax,word ptr [rdx+5]
    mov [rbx],eax
    movsx eax,word ptr [rdx+7]
    mov [rbx+4],eax
    cmp ecx,3
    jne .geo_next
    movsx eax,word ptr [rdx+9]
    mov [rbx+8],eax
.geo_next:
    add rbx,12
    dec dword ptr [rsp+4934]
    jnz .geo_point
    test edi,edi
    jnz .invalid_request
    cmp dword ptr [rsp+4930],2
    je .geo_orient3
    lea rdi,[rsp+4800]
    lea rsi,[rsp+4812]
    lea rdx,[rsp+4824]
    call .geo_orient2
    cmp dword ptr [rsp+4930],1
    je .order_ret
    mov [rsp+4944],eax
    lea rdx,[rsp+4836]
    call .geo_orient2
    mov [rsp+4948],eax
    cmp dword ptr [rsp+4930],4
    je .geo_triangle
    lea rdi,[rsp+4824]
    lea rsi,[rsp+4836]
    lea rdx,[rsp+4800]
    call .geo_orient2
    mov [rsp+4952],eax
    lea rdx,[rsp+4812]
    call .geo_orient2
    mov [rsp+4956],eax
    imul eax,[rsp+4952]
    cmp eax,0
    jge .geo_touch
    mov eax,[rsp+4944]
    imul eax,[rsp+4948]
    cmp eax,0
    jl .geo_true
.geo_touch:
    lea rdi,[rsp+4800]
    lea rsi,[rsp+4812]
    lea rdx,[rsp+4824]
    cmp dword ptr [rsp+4944],0
    jne .geo_touch_d
    call .geo_between
    test eax,eax
    jnz .geo_true
.geo_touch_d:
    lea rdx,[rsp+4836]
    cmp dword ptr [rsp+4948],0
    jne .geo_touch_a
    call .geo_between
    test eax,eax
    jnz .geo_true
.geo_touch_a:
    lea rdi,[rsp+4824]
    lea rsi,[rsp+4836]
    lea rdx,[rsp+4800]
    cmp dword ptr [rsp+4952],0
    jne .geo_touch_b
    call .geo_between
    test eax,eax
    jnz .geo_true
.geo_touch_b:
    lea rdx,[rsp+4812]
    cmp dword ptr [rsp+4956],0
    jne .geo_false
    call .geo_between
    jmp .geo_bool
.geo_triangle:
    cmp dword ptr [rsp+4944],0
    je .range_error
    imul eax,[rsp+4944]
    test eax,eax
    js .geo_false
    lea rdi,[rsp+4812]
    lea rsi,[rsp+4824]
    lea rdx,[rsp+4836]
    call .geo_orient2
    imul eax,[rsp+4944]
    test eax,eax
    js .geo_false
    lea rdi,[rsp+4824]
    lea rsi,[rsp+4800]
    call .geo_orient2
    imul eax,[rsp+4944]
    test eax,eax
    js .geo_false
.geo_true:
    mov eax,1
    jmp .geo_bool
.geo_false:
    xor eax,eax
.geo_bool:
    mov byte ptr [rsp+4096],8
    jmp .ret_byte
.geo_orient2:
    movsxd r8,dword ptr [rsi]
    movsxd r9,dword ptr [rsi+4]
    movsxd rax,dword ptr [rdi]
    movsxd rcx,dword ptr [rdi+4]
    sub r8,rax
    sub r9,rcx
    movsxd r10,dword ptr [rdx]
    movsxd r11,dword ptr [rdx+4]
    sub r10,rax
    sub r11,rcx
    imul r8,r11
    imul r9,r10
    sub r8,r9
    mov eax,0
    jz .geo_o2_ret
    mov eax,1
    jg .geo_o2_ret
    mov eax,-1
.geo_o2_ret:
    ret
.geo_between:
    mov eax,[rdi]
    mov ecx,[rsi]
    mov r8d,eax
    cmp eax,ecx
    cmovg eax,ecx
    cmovg ecx,r8d
    cmp [rdx],eax
    jl .geo_b_no
    cmp [rdx],ecx
    jg .geo_b_no
    mov eax,[rdi+4]
    mov ecx,[rsi+4]
    mov r8d,eax
    cmp eax,ecx
    cmovg eax,ecx
    cmovg ecx,r8d
    cmp [rdx+4],eax
    jl .geo_b_no
    cmp [rdx+4],ecx
    jg .geo_b_no
    mov eax,1
    ret
.geo_b_no:
    xor eax,eax
    ret
.geo_orient3:
    mov eax,[rsp+4812]
    sub eax,[rsp+4800]
    mov [rsp+4850],eax
    mov eax,[rsp+4816]
    sub eax,[rsp+4804]
    mov [rsp+4854],eax
    mov eax,[rsp+4820]
    sub eax,[rsp+4808]
    mov [rsp+4858],eax
    mov eax,[rsp+4824]
    sub eax,[rsp+4800]
    mov [rsp+4862],eax
    mov eax,[rsp+4828]
    sub eax,[rsp+4804]
    mov [rsp+4866],eax
    mov eax,[rsp+4832]
    sub eax,[rsp+4808]
    mov [rsp+4870],eax
    mov eax,[rsp+4836]
    sub eax,[rsp+4800]
    mov [rsp+4874],eax
    mov eax,[rsp+4840]
    sub eax,[rsp+4804]
    mov [rsp+4878],eax
    mov eax,[rsp+4844]
    sub eax,[rsp+4808]
    mov [rsp+4882],eax
    xor r10d,r10d
    movsxd rax,dword ptr [rsp+4866]
    movsxd rcx,dword ptr [rsp+4882]
    imul rax,rcx
    movsxd rdx,dword ptr [rsp+4870]
    movsxd rcx,dword ptr [rsp+4878]
    imul rdx,rcx
    sub rax,rdx
    movsxd rcx,dword ptr [rsp+4850]
    imul rax,rcx
    add r10,rax
    movsxd rax,dword ptr [rsp+4870]
    movsxd rcx,dword ptr [rsp+4874]
    imul rax,rcx
    movsxd rdx,dword ptr [rsp+4862]
    movsxd rcx,dword ptr [rsp+4882]
    imul rdx,rcx
    sub rax,rdx
    movsxd rcx,dword ptr [rsp+4854]
    imul rax,rcx
    add r10,rax
    movsxd rax,dword ptr [rsp+4862]
    movsxd rcx,dword ptr [rsp+4878]
    imul rax,rcx
    movsxd rdx,dword ptr [rsp+4866]
    movsxd rcx,dword ptr [rsp+4874]
    imul rdx,rcx
    sub rax,rdx
    movsxd rcx,dword ptr [rsp+4858]
    imul rax,rcx
    add r10,rax
    xor eax,eax
    test r10,r10
    jz .order_ret
    mov eax,1
    jg .order_ret
    mov eax,255
    jmp .order_ret
// Decode a dense tensor. RSI/EDI are advanced only on success, RDX old start.
// Validate extents in reverse order, and F16 values before method restrictions.
.geom_tensor:
    cmp edi,3
    jb .geom_tensor_bad
    cmp byte ptr [rsi],23
    jne .geom_tensor_type
    movzx eax,byte ptr [rsi+1]
    cmp eax,3
    je .geom_rank
    cmp eax,4
    jne .geom_tensor_type
.geom_rank:
    movzx ecx,byte ptr [rsi+2]
    test ecx,ecx
    jz .geom_tensor_range
    cmp ecx,4
    ja .geom_tensor_range
    lea r9d,[rcx*2+3]
    cmp edi,r9d
    jb .geom_tensor_bad
    mov r8d,1
.geom_tensor_extent:
    movzx eax,word ptr [rsi+rcx*2+1]
    test eax,eax
    jz .geom_tensor_range
    imul r8d,eax
    cmp r8d,2048
    ja .geom_tensor_limit
    dec ecx
    jnz .geom_tensor_extent
    lea r10d,[r9+r8*2]
    cmp edi,r10d
    jb .geom_tensor_bad
    cmp byte ptr [rsi+1],4
    jne .geom_tensor_done
    lea r11,[rsi+r9]
.geom_tensor_float:
    movzx eax,word ptr [r11]
    test eax,eax
    jz .geom_tensor_fp_next
    cmp al,128
    jb .geom_tensor_bad
    test ah,127
    jz .geom_tensor_bad
.geom_tensor_fp_next:
    add r11,2
    dec r8d
    jnz .geom_tensor_float
.geom_tensor_done:
    mov rdx,rsi
    sub edi,r10d
    add rsi,r10
    xor eax,eax
    ret
.geom_tensor_bad:
    mov eax,2
    ret
.geom_tensor_range:
    mov eax,3
    ret
.geom_tensor_type:
    mov eax,5
    ret
.geom_tensor_limit:
    mov eax,8
    ret
// Packed F16 binary: EAX lhs, ECX rhs, EDI op add=1/mul=2/sub=3.
// Result EAX packed, EDX status. No caller-side frame offsets.
.tensor_scalar:
    sub rsp,40
    mov [rsp+24],ecx
    mov [rsp+28],edi
    lea rdi,[rsp]
    call .float_decode
    test eax,eax
    jnz .ts_error
    mov eax,[rsp+24]
    lea rdi,[rsp+12]
    call .float_decode
    test eax,eax
    jnz .ts_error
    cmp dword ptr [rsp+28],2
    je .ts_mul
    cmp dword ptr [rsp+28],3
    jne .ts_add
    cmp dword ptr [rsp+12],0
    je .ts_add
    xor dword ptr [rsp+20],1
.ts_add:
    mov eax,[rsp]
    test eax,eax
    jz .ts_b
    mov ecx,[rsp+12]
    test ecx,ecx
    jz .ts_a
    mov r8d,[rsp+4]
    mov edi,[rsp+16]
    mov r9d,[rsp+8]
    mov esi,[rsp+20]
    cmp r8d,edi
    jge .ts_align
    xchg r8d,edi
    xchg eax,ecx
    xchg r9d,esi
.ts_align:
    sub r8d,edi
    cmp r8d,10
    jae .ts_pack_higher
    xchg ecx,r8d
    shl eax,cl
    test r9d,r9d
    jz .ts_add_b
    neg eax
.ts_add_b:
    test esi,esi
    jz .ts_sum
    neg r8d
.ts_sum:
    add eax,r8d
    xor r9d,r9d
    test eax,eax
    setl r9b
    jge .ts_norm_add
    neg eax
.ts_norm_add:
    lea r8d,[rdi-7]
    mov ecx,1
    jmp .ts_norm
.ts_pack_higher:
    add r8d,edi
    jmp .ts_pack
.ts_a:
    mov eax,[rsp]
    mov r8d,[rsp+4]
    mov r9d,[rsp+8]
    jmp .ts_pack
.ts_b:
    mov eax,[rsp+12]
    mov r8d,[rsp+16]
    mov r9d,[rsp+20]
.ts_pack:
    call .float_pack
    xor edx,edx
    jmp .ts_exit
.ts_mul:
    mov eax,[rsp]
    imul eax,[rsp+12]
    mov ecx,1
    mov r8d,[rsp+4]
    add r8d,[rsp+16]
    sub r8d,14
    mov r9d,[rsp+8]
    xor r9d,[rsp+20]
.ts_norm:
    call .float_norm
    test edx,edx
    jz .ts_exit
    mov edx,6
    jmp .ts_exit
.ts_error:
    mov edx,eax
.ts_exit:
    add rsp,40
    ret
// Scratch 10000+ is past the permitted result width and within provider output.
.tensor:
    cmp esi,1
    jb .not_found
    cmp esi,5
    ja .tensor_reduce
    mov [rsp+10000],esi
    mov rsi,rsp
    mov edi,r15d
    call .geom_tensor
    test eax,eax
    jnz .finish
    mov [rsp+10004],r9d
    mov [rsp+10008],r10d
    cmp dword ptr [rsp+10000],4
    jae .tensor_shape
    call .geom_tensor
    test eax,eax
    jnz .finish
    mov al,[rsp+1]
    cmp al,[rdx+1]
    jne .type_error
    mov ecx,[rsp+10004]
    cmp ecx,r9d
    jne .range_error
    mov rsi,rsp
    mov r8,rdi
    mov rdi,rdx
    repe cmpsb
    jne .range_error
    test r8d,r8d
    jnz .invalid_request
    mov r10d,[rsp+10004]
    lea rsi,[rsp+r10]
    lea rdi,[rdx+r10]
    mov [rsp+10016],rsi
    mov [rsp+10024],rdi
    mov ecx,r10d
    mov rsi,rsp
    lea rdi,[rsp+4096]
    rep movsb
    mov [rsp+10032],rdi
    mov eax,[rsp+10008]
    mov [rsp+69632],rax
    sub eax,r10d
    shr eax,1
    mov ebx,eax
    xor r15d,r15d
.tensor_binary:
    mov r8,[rsp+10016]
    mov r9,[rsp+10024]
    cmp byte ptr [rsp+1],4
    je .tensor_binary_float
    movsx eax,word ptr [r8+r15*2]
    movsx ecx,word ptr [r9+r15*2]
    mov edi,[rsp+10000]
    cmp edi,1
    je .tensor_iadd
    cmp edi,2
    je .tensor_imul
    sub eax,ecx
    jmp .tensor_i_result
.tensor_iadd:
    add eax,ecx
    jmp .tensor_i_result
.tensor_imul:
    imul eax,ecx
.tensor_i_result:
    cmp eax,-32768
    jl .overflow
    cmp eax,32767
    jg .overflow
    jmp .tensor_binary_store
.tensor_binary_float:
    movzx eax,word ptr [r8+r15*2]
    movzx ecx,word ptr [r9+r15*2]
    mov edi,[rsp+10000]
    call .tensor_scalar
    test edx,edx
    jnz .tensor_scalar_error
.tensor_binary_store:
    mov rdi,[rsp+10032]
    mov [rdi+r15*2],ax
    inc r15d
    cmp r15d,ebx
    jb .tensor_binary
    jmp .check_result
.tensor_scalar_error:
    mov eax,edx
    jmp .finish
.tensor_shape:
    cmp edi,2
    jb .invalid_request
    mov eax,18
    cmp dword ptr [rsp+10000],4
    je .tensor_shape_tag
    mov eax,17
.tensor_shape_tag:
    cmp [rsi],al
    jne .type_error
    movzx ecx,byte ptr [rsi+1]
    test ecx,ecx
    jz .range_error
    cmp ecx,4
    ja .range_error
    mov eax,ecx
    cmp dword ptr [rsp+10000],4
    jne .tensor_shape_bytes
    add eax,eax
.tensor_shape_bytes:
    add eax,2
    cmp edi,eax
    jne .invalid_request
    mov al,[rsp+1]
    mov byte ptr [rsp+4096],23
    mov [rsp+4097],al
    mov [rsp+4098],cl
    mov [rsp+10036],ecx
    cmp dword ptr [rsp+10000],4
    jne .tensor_permute
    mov ebx,1
.tensor_reshape_extent:
    movzx eax,word ptr [rsi+rcx*2]
    test eax,eax
    jz .range_error
    imul ebx,eax
    cmp ebx,2048
    ja .geom_limit_error
    dec ecx
    jnz .tensor_reshape_extent
    lea eax,[rbx*2]
    mov edx,[rsp+10008]
    sub edx,[rsp+10004]
    cmp eax,edx
    jne .range_error
    mov ecx,[rsp+10036]
    add ecx,ecx
    lea r11d,[rcx+3+rax]
    mov [rsp+69632],r11
    add rsi,2
    lea rdi,[rsp+4099]
    rep movsb
    mov r10d,[rsp+10004]
    lea rsi,[rsp+r10]
    mov ecx,eax
    rep movsb
    jmp .check_result
.tensor_permute:
    cmp cl,[rsp+2]
    jne .range_error
    mov ebx,1
    mov r8d,ecx
.tensor_old_strides:
    dec r8d
    mov [rsp+r8*4+10040],ebx
    movzx eax,word ptr [rsp+r8*2+3]
    imul ebx,eax
    test r8d,r8d
    jnz .tensor_old_strides
    xor r11d,r11d
    xor r8d,r8d
.tensor_permute_axes:
    movzx eax,byte ptr [rsi+r8+2]
    cmp eax,ecx
    jae .range_error
    bts r11d,eax
    jc .range_error
    mov dx,[rsp+rax*2+3]
    mov [rsp+r8*2+4099],dx
    mov edx,[rsp+rax*4+10040]
    mov [rsp+r8*4+10056],edx
    inc r8d
    cmp r8d,ecx
    jb .tensor_permute_axes
    mov r8d,[rsp+10004]
    lea rsi,[rsp+r8]
    lea rdi,[rsp+r8+4096]
    mov eax,[rsp+10008]
    mov [rsp+69632],rax
    xor r15d,r15d
.tensor_permute_items:
    mov eax,r15d
    xor r8d,r8d
    mov r11d,[rsp+10036]
.tensor_permute_item:
    dec r11d
    xor edx,edx
    movzx ecx,word ptr [rsp+r11*2+4099]
    div ecx
    imul edx,[rsp+r11*4+10056]
    add r8d,edx
    test r11d,r11d
    jnz .tensor_permute_item
    mov ax,[rsi+r8*2]
    mov [rdi+r15*2],ax
    inc r15d
    cmp r15d,ebx
    jb .tensor_permute_items
    jmp .check_result
.geom_limit_error:
    mov eax,8
    jmp .finish
.affine:
    mov rsi,rsp
    mov edi,r15d
    call .geom_tensor
    test eax,eax
    jnz .finish
    call .geom_tensor
    test eax,eax
    jnz .finish
    test edi,edi
    jnz .invalid_request
    mov al,[rsp+1]
    cmp al,[rdx+1]
    jne .type_error
    cmp byte ptr [rsp+2],2
    jne .range_error
    cmp dword ptr [rsp+3],0x00030002
    jne .range_error
    cmp byte ptr [rdx+2],1
    jne .range_error
    cmp word ptr [rdx+3],2
    jne .range_error
    mov dword ptr [rsp+4096],0x02010017
    mov [rsp+4097],al
    mov byte ptr [rsp+4100],0
    mov qword ptr [rsp+69632],9
    lea rdx,[rdx+5]
    mov [rsp+10016],rdx
    xor r15d,r15d
.affine_rows:
    lea ebx,[r15+r15*2]
    cmp byte ptr [rsp+1],4
    je .affine_f16
    movsx rax,word ptr [rsp+rbx*2+7]
    movsx rcx,word ptr [rdx]
    imul rax,rcx
    movsx rcx,word ptr [rsp+rbx*2+9]
    movsx r8,word ptr [rdx+2]
    imul rcx,r8
    add rax,rcx
    movsx rcx,word ptr [rsp+rbx*2+11]
    add rax,rcx
    cmp rax,-32768
    jl .overflow
    cmp rax,32767
    jg .overflow
    jmp .affine_store
.affine_f16:
    movzx eax,word ptr [rsp+rbx*2+7]
    movzx ecx,word ptr [rdx]
    mov edi,2
    call .tensor_scalar
    test edx,edx
    jnz .tensor_scalar_error
    mov [rsp+10024],eax
    mov rdx,[rsp+10016]
    movzx eax,word ptr [rsp+rbx*2+9]
    movzx ecx,word ptr [rdx+2]
    mov edi,2
    call .tensor_scalar
    test edx,edx
    jnz .tensor_scalar_error
    mov ecx,[rsp+10024]
    mov edi,1
    call .tensor_scalar
    test edx,edx
    jnz .tensor_scalar_error
    movzx ecx,word ptr [rsp+rbx*2+11]
    mov edi,1
    call .tensor_scalar
    test edx,edx
    jnz .tensor_scalar_error
    mov rdx,[rsp+10016]
.affine_store:
    mov [rsp+r15*2+4101],ax
    inc r15d
    cmp r15d,2
    jb .affine_rows
    jmp .check_result
// Descriptors at 10100(A), 10164(B): data ptr +0; rank +8; type +12;
// dims +16; strides +32. Scalars/options at 10240+ (above output payload).
.tensor_reduce:
    cmp esi,7
    ja .not_found
    mov [rsp+10240],esi
    mov rsi,rsp
    mov edi,r15d
    call .geom_tensor
    test eax,eax
    jnz .finish
    lea r11,[rsp+10100]
    call .reduce_desc
    cmp dword ptr [rsp+10240],7
    jne .reduce_axis_a
    call .geom_tensor
    test eax,eax
    jnz .finish
    lea r11,[rsp+10164]
    call .reduce_desc
    mov eax,[rsp+10112]
    cmp eax,[rsp+10176]
    jne .type_error
.reduce_axis_a:
    mov ecx,[rsp+10108]
    call .reduce_axis
    test eax,eax
    jnz .finish
    mov [rsp+10244],ecx
    mov eax,[rsp+rcx*4+10116]
    mov [rsp+10252],eax
    mov eax,[rsp+rcx*4+10132]
    mov [rsp+10256],eax
    cmp dword ptr [rsp+10240],7
    jne .reduce_shape_a
    mov ecx,[rsp+10172]
    call .reduce_axis
    test eax,eax
    jnz .finish
    mov [rsp+10248],ecx
    mov eax,[rsp+rcx*4+10180]
    cmp eax,[rsp+10252]
    jne .range_error
    mov eax,[rsp+rcx*4+10196]
    mov [rsp+10260],eax
.reduce_shape_a:
    mov ecx,[rsp+10108]
    dec ecx
    cmp dword ptr [rsp+10240],7
    jne .reduce_rank
    add ecx,[rsp+10172]
    dec ecx
.reduce_rank:
    cmp ecx,4
    ja .range_error
    mov [rsp+10264],ecx
    mov ebx,1
    xor r8d,r8d
    lea r11,[rsp+10100]
    mov r10d,[rsp+10244]
    call .reduce_shape
    cmp dword ptr [rsp+10240],7
    jne .reduce_remaining
    lea r11,[rsp+10164]
    mov r10d,[rsp+10248]
    call .reduce_shape
.reduce_remaining:
    // Validate output extent in reverse axis order; axes are all nonzero.
    mov ecx,[rsp+10264]
    test ecx,ecx
    jz .reduce_no_shape
.reduce_extents:
    movzx eax,word ptr [rsp+rcx*2+4097]
    imul ebx,eax
    cmp ebx,2048
    ja .geom_limit_error
    dec ecx
    jnz .reduce_extents
.reduce_no_shape:
    test edi,edi
    jnz .invalid_request
    mov ecx,[rsp+10264]
    mov eax,[rsp+10112]
    test ecx,ecx
    jnz .reduce_tensor_header
    mov [rsp+4096],al
    lea r8,[rsp+4097]
    mov qword ptr [rsp+69632],3
    jmp .reduce_items_init
.reduce_tensor_header:
    mov byte ptr [rsp+4096],23
    mov [rsp+4097],al
    mov [rsp+4098],cl
    lea r8,[rsp+rcx*2+4099]
    lea eax,[rcx*2+3]
    lea eax,[rax+rbx*2]
    mov [rsp+69632],rax
.reduce_items_init:
    mov [rsp+10272],r8
    xor r15d,r15d
.reduce_items:
    mov eax,r15d
    cmp dword ptr [rsp+10240],7
    jne .reduce_base_a
    lea r11,[rsp+10164]
    mov r10d,[rsp+10248]
    call .reduce_base
    mov [rsp+10304],r8
.reduce_base_a:
    lea r11,[rsp+10100]
    mov r10d,[rsp+10244]
    call .reduce_base
    mov [rsp+10312],r8
    mov dword ptr [rsp+10320],0
    mov qword ptr [rsp+10328],0
.reduce_linear:
    mov eax,[rsp+10320]
    mov ecx,eax
    imul eax,[rsp+10256]
    mov r8,[rsp+10312]
    cmp dword ptr [rsp+10112],3
    jne .reduce_float
    movsx rax,word ptr [r8+rax*2]
    cmp dword ptr [rsp+10240],7
    jne .reduce_int_acc
    imul ecx,[rsp+10260]
    mov r8,[rsp+10304]
    movsx rcx,word ptr [r8+rcx*2]
    imul rax,rcx
.reduce_int_acc:
    add [rsp+10328],rax
    jmp .reduce_linear_next
.reduce_float:
    movzx eax,word ptr [r8+rax*2]
    cmp dword ptr [rsp+10240],7
    jne .reduce_float_acc
    imul ecx,[rsp+10260]
    mov r8,[rsp+10304]
    movzx ecx,word ptr [r8+rcx*2]
    mov edi,2
    call .tensor_scalar
    test edx,edx
    jnz .tensor_scalar_error
.reduce_float_acc:
    movzx ecx,word ptr [rsp+10328]
    mov edi,1
    call .tensor_scalar
    test edx,edx
    jnz .tensor_scalar_error
    mov [rsp+10328],ax
.reduce_linear_next:
    inc dword ptr [rsp+10320]
    mov eax,[rsp+10320]
    cmp eax,[rsp+10252]
    jb .reduce_linear
    mov rax,[rsp+10328]
    cmp dword ptr [rsp+10112],3
    jne .reduce_store
    cmp rax,-32768
    jl .overflow
    cmp rax,32767
    jg .overflow
.reduce_store:
    mov r8,[rsp+10272]
    mov [r8+r15*2],ax
    inc r15d
    cmp r15d,ebx
    jb .reduce_items
    jmp .check_result
.reduce_desc:
    lea rax,[rdx+r9]
    mov [r11],rax
    movzx eax,byte ptr [rdx+1]
    mov [r11+12],eax
    movzx ecx,byte ptr [rdx+2]
    mov [r11+8],ecx
    mov r8d,1
.reduce_desc_loop:
    dec ecx
    movzx eax,word ptr [rdx+rcx*2+3]
    mov [r11+rcx*4+16],eax
    mov [r11+rcx*4+32],r8d
    imul r8d,eax
    test ecx,ecx
    jnz .reduce_desc_loop
    ret
.reduce_axis:
    cmp edi,2
    jb .reduce_axis_short
    cmp byte ptr [rsi],1
    jne .reduce_axis_type
    movzx eax,byte ptr [rsi+1]
    cmp eax,ecx
    jae .reduce_axis_range
    mov ecx,eax
    xor eax,eax
    add rsi,2
    sub edi,2
    ret
.reduce_axis_short:
    mov eax,2
    ret
.reduce_axis_range:
    mov eax,3
    ret
.reduce_axis_type:
    mov eax,5
    ret
// R11 descriptor, R10D omitted axis, R8D output dimension cursor.
.reduce_shape:
    xor ecx,ecx
.reduce_shape_loop:
    cmp ecx,r10d
    je .reduce_shape_next
    mov ax,[r11+rcx*4+16]
    mov [rsp+r8*2+4107],ax
    inc r8d
.reduce_shape_next:
    inc ecx
    cmp ecx,[r11+8]
    jb .reduce_shape_loop
    ret
// R11 descriptor, R10D omitted axis; EAX residual output index, R8 data pointer.
.reduce_base:
    mov ecx,[r11+8]
    xor r8d,r8d
.reduce_base_loop:
    dec ecx
    cmp ecx,r10d
    je .reduce_base_next
    xor edx,edx
    div dword ptr [r11+rcx*4+16]
    imul edx,[r11+rcx*4+32]
    add r8d,edx
.reduce_base_next:
    test ecx,ecx
    jnz .reduce_base_loop
    lea r8,[r8*2]
    add r8,[r11]
    ret
.big_decimal:
    mov [rsp+10400],esi
    mov rsi,rsp
    mov edi,r15d
    call .scan_field
    test eax,eax
    jnz .finish
    mov r10d,ecx
    sub edi,ecx
    add rsi,rcx
    call .scan_field
    test eax,eax
    jnz .finish
    cmp ecx,edi
    jne .invalid_request
    cmp byte ptr [rsp],32
    jne .type_error
    cmp byte ptr [rsi],32
    jne .type_error
    sub r10d,2
    jz .invalid_request
    mov r11d,ecx
    sub r11d,2
    jz .invalid_request
    lea r8,[rsp+1]
    lea r9,[rsi+1]
    xor ecx,ecx
.big_valid_x:
    mov al,[r8+rcx]
    sub al,48
    cmp al,9
    ja .invalid_request
    inc ecx
    cmp ecx,r10d
    jb .big_valid_x
    xor ecx,ecx
.big_valid_y:
    mov al,[r9+rcx]
    sub al,48
    cmp al,9
    ja .invalid_request
    inc ecx
    cmp ecx,r11d
    jb .big_valid_y
.big_trim_x:
    cmp r10d,1
    jbe .big_trim_y
    cmp byte ptr [r8],48
    jne .big_trim_y
    inc r8
    dec r10d
    jmp .big_trim_x
.big_trim_y:
    cmp r11d,1
    jbe .big_compare
    cmp byte ptr [r9],48
    jne .big_compare
    inc r9
    dec r11d
    jmp .big_trim_y
.big_compare:
    cmp r10d,r11d
    jb .big_less
    ja .big_greater
    mov ecx,r10d
    mov rsi,r8
    mov rdi,r9
    repe cmpsb
    jb .big_less
    ja .big_greater
    xor eax,eax
    jmp .big_select
.big_less:
    mov eax,255
    jmp .big_select
.big_greater:
    mov eax,1
.big_select:
    mov ebx,[rsp+10400]
    cmp ebx,2
    je .order_ret
    xor r15d,r15d
    cmp ebx,3
    jne .big_arith
    cmp eax,255
    jne .big_arith
    xchg r8,r9
    xchg r10d,r11d
    mov r15d,1
.big_arith:
    lea rdi,[rsp+16000]
    mov byte ptr [rdi],10
    mov rsi,rdi
    xor edx,edx
.big_digit_loop:
    mov ecx,r10d
    or ecx,r11d
    jz .big_final
    xor eax,eax
    test r10d,r10d
    jz .big_y
    dec r10d
    movzx eax,byte ptr [r8+r10]
    sub eax,48
.big_y:
    xor ecx,ecx
    test r11d,r11d
    jz .big_evaluate
    dec r11d
    movzx ecx,byte ptr [r9+r11]
    sub ecx,48
.big_evaluate:
    cmp ebx,1
    jne .big_sub
    add eax,ecx
    add eax,edx
    xor edx,edx
    cmp eax,10
    jb .big_digit_store
    sub eax,10
    mov edx,1
    jmp .big_digit_store
.big_sub:
    sub eax,ecx
    sub eax,edx
    xor edx,edx
    test eax,eax
    jns .big_digit_store
    add eax,10
    mov edx,1
.big_digit_store:
    add al,48
    dec rdi
    mov [rdi],al
    jmp .big_digit_loop
.big_final:
    cmp ebx,1
    jne .big_trim_result
    test edx,edx
    jz .big_trim_result
    dec rdi
    mov byte ptr [rdi],49
.big_trim_result:
    lea rax,[rdi+1]
    cmp rax,rsi
    jae .big_result_sign
    cmp byte ptr [rdi],48
    jne .big_result_sign
    inc rdi
    jmp .big_trim_result
.big_result_sign:
    test r15d,r15d
    jz .big_store
    dec rdi
    mov byte ptr [rdi],45
.big_store:
    dec rdi
    mov byte ptr [rdi],33
    mov rcx,rsi
    sub rcx,rdi
    inc rcx
    mov [rsp+69632],rcx
    mov rsi,rdi
    lea rdi,[rsp+4096]
    rep movsb
    jmp .check_result
.typecheck:
    cmp esi,1
    jne .not_found
    lea r9,[rsp+r15]
    mov r8,rsp
.ct_validate:
    cmp r8,r9
    je .ct_setup
    lea rcx,[r8+6]
    cmp rcx,r9
    ja .invalid_request
    cmp byte ptr [r8],1
    jb .invalid_request
    cmp byte ptr [r8],5
    ja .invalid_request
    cmp byte ptr [r8+5],165
    jne .invalid_request
    mov r8,rcx
    jmp .ct_validate
.ct_setup:
    mov qword ptr [rsp+10400],0
    mov qword ptr [rsp+10408],0
    mov r8,rsp
.ct_loop:
    cmp r8,r9
    je .check_result
    movzx ebx,byte ptr [r8]
    movzx eax,byte ptr [r8+1]
    cmp eax,8
    jae .range_error
    lea r10,[rsp+rax*2+10400]
    movzx ecx,byte ptr [r8+2]
    movzx edx,byte ptr [r8+3]
    movzx edi,byte ptr [r8+4]
    cmp ebx,1
    je .ct_declare
    cmp byte ptr [r10],0
    je .state_error
    cmp ebx,2
    je .ct_literal
    cmp ebx,5
    je .ct_contract
    cmp edx,8
    jae .range_error
    cmp byte ptr [rsp+rdx*2+10401],0
    je .state_error
    movzx r11d,byte ptr [rsp+rdx*2+10400]
    cmp ebx,3
    je .ct_assign
    cmp edi,8
    jae .range_error
    cmp byte ptr [rsp+rdi*2+10401],0
    je .state_error
    movzx eax,byte ptr [rsp+rdi*2+10400]
    test ecx,ecx
    jz .not_found
    cmp ecx,4
    ja .not_found
    lea rsi,[rip+.ct_signatures]
    cmp r11b,[rsi+rcx*2]
    jne .type_error
    cmp al,[rsi+rcx*2]
    jne .type_error
    mov al,[rsi+rcx*2+1]
    cmp al,[r10]
    jne .type_error
    jmp .ct_init
.ct_signatures:
    .byte 0,0, 2,2, 3,8, 8,8, 1,1
.ct_declare:
    call .ct_valid_type
    test eax,eax
    jz .type_error
    or edx,edi
    jnz .invalid_request
    cmp byte ptr [r10],0
    jne .state_error
    mov [r10],cl
    jmp .ct_next
.ct_literal:
    call .ct_valid_type
    test eax,eax
    jz .type_error
    cmp cl,[r10]
    jne .type_error
    cmp ecx,1
    je .ct_check_high
    cmp ecx,8
    jne .ct_init
    cmp edx,1
    ja .range_error
.ct_check_high:
    test edi,edi
    jnz .range_error
    jmp .ct_init
.ct_assign:
    or ecx,edi
    jnz .invalid_request
    cmp r11b,[r10]
    jne .type_error
    jmp .ct_init
.ct_contract:
    call .ct_valid_type
    test eax,eax
    jz .type_error
    or edx,edi
    jnz .invalid_request
    cmp byte ptr [r10+1],0
    je .state_error
    cmp cl,[r10]
    jne .type_error
    jmp .ct_next
.ct_init:
    mov byte ptr [r10+1],1
.ct_next:
    add r8,6
    jmp .ct_loop
.ct_valid_type:
    mov eax,1
    cmp ecx,1
    je .ct_type_done
    cmp ecx,2
    je .ct_type_done
    cmp ecx,3
    je .ct_type_done
    cmp ecx,8
    je .ct_type_done
    xor eax,eax
.ct_type_done:
    ret
.coroutine:
    cmp esi,1
    jne .not_found
    cmp r15,24
    jne .invalid_request
    xor ecx,ecx
.cr_validate:
    cmp byte ptr [rsp+rcx*2],3
    ja .invalid_request
    inc ecx
    cmp ecx,12
    jb .cr_validate
    mov dword ptr [rsp+10400],0
    lea rdi,[rsp+4096]
.cr_round:
    cmp byte ptr [rsp+10400],6
    jb .cr_turn
    cmp byte ptr [rsp+10401],6
    jae .cr_done
.cr_turn:
    xor ecx,ecx
.cr_task:
    imul r8d,ecx,12
.cr_step:
    movzx eax,byte ptr [rsp+rcx+10400]
    cmp eax,6
    jae .cr_next_task
    inc byte ptr [rsp+rcx+10400]
    lea eax,[r8+rax*2]
    mov dl,[rsp+rax]
    test dl,dl
    jz .cr_halt
    cmp dl,1
    je .cr_next_task
    cmp dl,2
    je .cr_add
    mov [rdi],cl
    mov al,[rsp+rcx+10402]
    mov [rdi+1],al
    add rdi,2
    jmp .cr_step
.cr_add:
    mov al,[rsp+rax+1]
    add [rsp+rcx+10402],al
    jmp .cr_step
.cr_halt:
    mov byte ptr [rsp+rcx+10400],6
.cr_next_task:
    inc ecx
    cmp ecx,2
    jb .cr_task
    jmp .cr_round
.cr_done:
    lea rax,[rsp+4096]
    sub rdi,rax
    mov [rsp+69632],rdi
    jmp .check_result
// async.batch uses two Linux clone workers with their own RW/NX stacks.
// Shared layout: lock 0, sequence 4, closing 8, queue head 12,
// queue count 16, queue bytes 20, 8*16-byte slots at 64.
.async:
    cmp esi,1
    jne .not_found
    cmp r15,512
    ja .geom_limit_error
    test r15b,7
    jnz .invalid_request
    test r15,r15
    jz .check_result
    xor ecx,ecx
    lea rdx,[r15-8]
.at_pre:
    cmp rcx,rdx
    jae .at_allocate
    cmp qword ptr [rsp+rcx],0xff04
    je .invalid_request
    add ecx,8
    jmp .at_pre
.at_allocate:
    xor edi,edi
    mov esi,135168
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae .at_map_error
    mov rbx,rax
    mov qword ptr [rsp+10520],0
    mov dword ptr [rsp+10540],0
    mov dword ptr [rsp+10548],0
    lea rsi,[rbx+69632]
    call .at_spawn
    test eax,eax
    js .at_failed
    mov [rsp+10520],eax
    lea rsi,[rbx+135168]
    call .at_spawn
    test eax,eax
    js .at_failed
    mov [rsp+10524],eax
    mov qword ptr [rsp+10528],0
.at_map_error_skip:
    jmp .at_main
.at_map_error:
    mov eax,7
    jmp .finish
.at_main:
    mov r9,[rsp+10528]
    cmp r9,r15
    jae .at_success
    movzx eax,word ptr [rsp+r9]
    mov [rsp+r9+4096],ax
    mov word ptr [rsp+r9+4098],0
    mov dword ptr [rsp+r9+4100],0
    cmp qword ptr [rsp+r9],0xff04
    je .at_next
    movzx eax,byte ptr [rsp+r9+1]
    cmp eax,8
    jae .at_invalid
    lea r8,[rax*8]
    lea r8,[rbx+r8*2+64]
    movzx ecx,byte ptr [rsp+r9]
    cmp ecx,1
    je .at_submit
    cmp ecx,17
    je .at_submit
    cmp ecx,18
    je .at_submit
    cmp ecx,2
    je .at_query
    cmp ecx,3
    jne .at_invalid
.at_query:
    cmp word ptr [rsp+r9+2],0
    jne .at_invalid
    cmp dword ptr [rsp+r9+4],0
    jne .at_invalid
.at_query_again:
    call .at_lock
    mov eax,[r8]
    test eax,eax
    jz .at_state
    cmp eax,3
    je .at_done
    cmp byte ptr [rsp+r9],3
    je .at_join_wait
    mov byte ptr [rsp+r9+4098],1
    call .at_unlock
    jmp .at_next
.at_join_wait:
    mov eax,[rbx+4]
    mov [rsp+10536],eax
    call .at_unlock
    mov edx,[rsp+10536]
    call .at_wait
    jmp .at_query_again
.at_done:
    mov byte ptr [rsp+r9+4098],2
    mov eax,[r8+12]
    mov [rsp+r9+4100],eax
    cmp byte ptr [rsp+r9],3
    jne .at_done_unlock
    mov dword ptr [r8],0
.at_done_unlock:
    call .at_unlock
    jmp .at_next
.at_submit:
    cmp word ptr [rsp+r9+2],2000
    ja .at_invalid
    call .at_lock
    cmp dword ptr [r8],0
    jne .at_state
    mov dword ptr [r8],1
    movzx eax,word ptr [rsp+r9+2]
    mov [r8+4],eax
    movzx eax,byte ptr [rsp+r9]
    mov [r8+8],eax
    mov eax,[rsp+r9+4]
    mov [r8+12],eax
    mov eax,[rbx+12]
    add eax,[rbx+16]
    and eax,7
    mov dl,[rsp+r9+1]
    mov [rbx+rax+20],dl
    inc dword ptr [rbx+16]
    call .at_notify
    call .at_unlock
    jmp .at_next
.at_state:
    mov byte ptr [rsp+r9+4099],4
    call .at_unlock
    jmp .at_next
.at_invalid:
    mov byte ptr [rsp+r9+4099],2
.at_next:
    add qword ptr [rsp+10528],8
    jmp .at_main
.at_success:
    mov dword ptr [rsp+10540],0
    jmp .at_drain
.at_failed:
    mov dword ptr [rsp+10540],7
.at_drain:
    call .at_lock
    mov dword ptr [rbx+8],1
    call .at_notify
    call .at_unlock
    mov edi,[rsp+10520]
    call .at_reap
    mov edi,[rsp+10524]
    call .at_reap
    cmp dword ptr [rsp+10540],7
    jne .at_unmap
    cmp dword ptr [rsp+10548],0
    jne .at_after_unmap
.at_unmap:
    mov rdi,rbx
    mov esi,135168
    mov eax,11
    syscall
 .at_after_unmap:
    mov eax,[rsp+10540]
    test eax,eax
    jnz .finish
    mov [rsp+69632],r15
    jmp .check_result
.at_reap:
    test edi,edi
    jz .at_reaped
    xor esi,esi
    xor edx,edx
    xor r10d,r10d
.at_reap_retry:
    mov eax,61
    syscall
    cmp eax,-4
    je .at_reap_retry
    test eax,eax
    jns .at_reaped
    // Linux wait4 should succeed for a spawned child. Preserve a backend error
    // if violated; do not allow child memory to be unmapped while it may run.
    mov dword ptr [rsp+10548],7
    mov dword ptr [rsp+10540],7
.at_reaped:
    ret
.at_spawn:
    mov edi,273
    xor edx,edx
    xor r10d,r10d
    xor r8d,r8d
    mov eax,56
    syscall
    test eax,eax
    jz .at_worker
    ret
.at_lock:
    xor eax,eax
    mov edx,1
    lock cmpxchg dword ptr [rbx],edx
    jz .at_locked
    mov rdi,rbx
    xor esi,esi
    xor r10d,r10d
    mov eax,202
    syscall
    jmp .at_lock
.at_locked:
    ret
.at_unlock:
    xor eax,eax
    xchg [rbx],eax
    mov rdi,rbx
    mov esi,1
    mov edx,1
    mov eax,202
    syscall
    ret
.at_notify:
    inc dword ptr [rbx+4]
    lea rdi,[rbx+4]
    mov esi,1
    mov edx,2147483647
    mov eax,202
    syscall
    ret
.at_wait:
    lea rdi,[rbx+4]
    xor esi,esi
    xor r10d,r10d
    mov eax,202
    syscall
    ret
.at_worker:
    sub rsp,32
.at_worker_next:
    call .at_lock
    cmp dword ptr [rbx+16],0
    jne .at_worker_take
    cmp dword ptr [rbx+8],0
    jne .at_worker_exit
    mov eax,[rbx+4]
    mov [rsp+24],eax
    call .at_unlock
    mov edx,[rsp+24]
    call .at_wait
    jmp .at_worker_next
.at_worker_take:
    mov eax,[rbx+12]
    movzx ecx,byte ptr [rbx+rax+20]
    inc eax
    and eax,7
    mov [rbx+12],eax
    dec dword ptr [rbx+16]
    lea r13,[rcx*8]
    lea r13,[rbx+r13*2+64]
    mov dword ptr [r13],2
    mov eax,[r13+4]
    mov r14d,[r13+8]
    mov r15d,[r13+12]
    mov [rsp+24],eax
    call .at_unlock
    mov eax,[rsp+24]
    test eax,eax
    jz .at_compute
    mov ecx,1000
    xor edx,edx
    div ecx
    imul edx,edx,1000000
    mov [rsp],rax
    mov [rsp+8],rdx
.at_sleep:
    mov rdi,rsp
    mov rsi,rsp
    mov eax,35
    syscall
    cmp eax,-4
    je .at_sleep
.at_compute:
    cmp r14d,1
    je .at_square
    cmp r14d,17
    je .at_popcount
    mov eax,2166136261
    mov ecx,4
.at_fnv:
    movzx edx,r15b
    xor eax,edx
    imul eax,eax,16777619
    shr r15d,8
    dec ecx
    jnz .at_fnv
    mov r15d,eax
    jmp .at_worker_done
.at_popcount:
    mov eax,r15d
    xor r15d,r15d
.at_pop:
    test eax,eax
    jz .at_worker_done
    lea edx,[rax-1]
    and eax,edx
    inc r15d
    jmp .at_pop
.at_square:
    imul r15d,r15d
.at_worker_done:
    call .at_lock
    mov [r13+12],r15d
    mov dword ptr [r13],3
    call .at_notify
    call .at_unlock
    jmp .at_worker_next
.at_worker_exit:
    call .at_unlock
    xor edi,edi
    mov eax,60
    syscall
    ud2
.state:
    cmp esi,72
    je .types_raw
    cmp esi,73
    je .types_raw
    cmp esi,88
    jne .not_interop
    cmp r15,6
    jne .invalid_request
    cmp byte ptr [rsp],2
    jne .type_error
    cmp byte ptr [rsp+3],2
    jne .type_error
    movzx eax,word ptr [rsp+1]
    movzx ecx,word ptr [rsp+4]
    add eax,ecx
    cmp eax,65535
    ja .range_error
    jmp .unsigned_value
.not_interop:
    cmp esi,74
    jne .not_width
    cmp r15,2
    jne .invalid_request
    cmp byte ptr [rsp],1
    jne .type_error
    mov al,[rsp+1]
    cmp al,1
    je .width_one
    cmp al,8
    je .width_one
    cmp al,2
    je .width_two
    cmp al,3
    jne .type_error
.width_two:
    mov eax,2
    jmp .ret_u8
.width_one:
    mov eax,1
.ret_u8:
    mov byte ptr [rsp+4096],1
    jmp .ret_byte
.not_width:
    cmp esi,80
    je .fn
    cmp esi,64
    jb .unsupported
    cmp esi,69
    ja .unsupported
    mov r8,[r12+64]
    add r8,17311232
    cmp esi,69
    jne .slot_index
    test r15,r15
    jne .invalid_request
    mov qword ptr [r8+32],0
    mov qword ptr [r8+40],0
    jmp .check_result
.slot_index:
    mov eax,2
    cmp esi,64
    jne .size_copy
    mov eax,5
.size_copy:
    cmp esi,68
    jne .size_ready
    mov eax,4
.size_ready:
    cmp r15,rax
    jne .invalid_request
    cmp byte ptr [rsp],1
    jne .type_error
    movzx ecx,byte ptr [rsp+1]
    cmp ecx,16
    jae .range_error
    cmp esi,64
    je .var_set
    cmp esi,66
    je .var_clear
    cmp esi,67
    je .var_has
    cmp esi,68
    jne .var_get
    cmp byte ptr [rsp+2],1
    jne .type_error
    movzx edx,byte ptr [rsp+3]
    cmp edx,16
    jae .range_error
    cmp byte ptr [r8+rcx+32],0
    je .state_error
    movzx eax,word ptr [r8+rcx*2]
    mov ecx,edx
    jmp .var_store
.var_get:
    cmp byte ptr [r8+rcx+32],0
    je .state_error
    movzx eax,word ptr [r8+rcx*2]
    jmp .unsigned_value
.var_clear:
    mov byte ptr [r8+rcx+32],0
    xor eax,eax
    jmp .unsigned_value
.var_has:
    movzx eax,byte ptr [r8+rcx+32]
    mov byte ptr [rsp+4096],8
.ret_byte:
    mov [rsp+4097],al
    mov qword ptr [rsp+69632],2
    jmp .check_result
.var_set:
    cmp byte ptr [rsp+2],2
    jne .type_error
    movzx eax,word ptr [rsp+3]
.var_store:
    mov [r8+rcx*2],ax
    mov byte ptr [r8+rcx+32],1
    jmp .unsigned_value
.fn:
    cmp r15,8
    jne .invalid_request
    cmp byte ptr [rsp],1
    jne .type_error
    cmp byte ptr [rsp+2],2
    jne .type_error
    cmp byte ptr [rsp+5],2
    jne .type_error
    movzx eax,word ptr [rsp+3]
    movzx ecx,word ptr [rsp+6]
    xor edx,edx
    xor r8d,r8d
    movzx esi,byte ptr [rsp+1]
    cmp esi,1
    je .fn_add
    cmp esi,2
    je .fn_sub
    cmp esi,3
    je .fn_mul
    cmp esi,4
    je .fn_cmp
    cmp esi,5
    je .fn_done
    cmp esi,6
    jne .not_found
    mov edx,eax
    mov eax,ecx
    jmp .fn_done
.fn_add:
    add eax,ecx
    cmp eax,65535
    seta r8b
    jmp .fn_done
.fn_sub:
    sub eax,ecx
    setb r8b
    jmp .fn_done
.fn_mul:
    imul eax,ecx
    jmp .fn_done
.fn_cmp:
    cmp eax,ecx
    mov eax,0
    je .fn_done
    mov eax,1
    jb .fn_done
    mov eax,2
.fn_done:
    mov byte ptr [rsp+4096],9
    mov [rsp+4097],ax
    mov [rsp+4099],dx
    mov [rsp+4101],r8b
    mov qword ptr [rsp+69632],6
    jmp .check_result
.not_found:
    mov eax,1
    jmp .finish
.invalid_request:
    mov eax,2
    jmp .finish
.range_error:
    mov eax,3
    jmp .finish
.state_error:
    mov eax,4
    jmp .finish
.type_error:
    mov eax,5
    jmp .finish
.pipe:
    cmp edi,3
    jne .unsupported
    mov rcx,r15
    lea rdi,[rsp+4096]
    mov edx,esi
    mov rsi,rsp
    cmp edx,1
    je .copy_bytes
    cmp edx,2
    je .drop_zero
    cmp edx,4
    je .from_hex
    cmp edx,3
    jne .unsupported
    mov [rsp+69632],rcx
    test rcx,rcx
    jz .check_result
.invert_byte:
    lodsb
    not al
    stosb
    loop .invert_byte
    jmp .check_result
.copy_bytes:
    mov [rsp+69632],rcx
    rep movsb
    jmp .check_result
.drop_zero:
    jrcxz .drop_done
.drop_loop:
    lodsb
    test al,al
    jz .drop_next
    stosb
.drop_next:
    loop .drop_loop
.drop_done:
    lea rax,[rsp+4096]
    sub rdi,rax
    mov [rsp+69632],rdi
    jmp .check_result
.from_hex:
    mov edx,-1
    test rcx,rcx
    jz .hex_done
.hex_loop:
    lodsb
    cmp al,32
    je .hex_next
    cmp al,9
    je .hex_next
    cmp al,10
    je .hex_next
    cmp al,13
    je .hex_next
    cmp al,48
    jb .invalid_request
    cmp al,57
    ja .hex_letters
    sub al,48
    jmp .hex_value
.hex_letters:
    or al,32
    cmp al,97
    jb .invalid_request
    cmp al,102
    ja .invalid_request
    sub al,87
.hex_value:
    test edx,edx
    js .hex_first
    or al,dl
    stosb
    mov edx,-1
    jmp .hex_next
.hex_first:
    movzx edx,al
    shl edx,4
.hex_next:
    dec rcx
    jnz .hex_loop
.hex_done:
    test edx,edx
    jns .invalid_request
    jmp .drop_done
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
// r13: validated image bytes; r14: output pathname; r15d: image size.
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
    mov edx,r15d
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
// CAOBLD1 frame: header, application code, relocated provider, tables, A7/EOF.
// Handles placement and writing, never treats unscreened provider code as sandboxed.
build_bound_image:
    mov r13,rax
    sub rsp,80
    # local header [0..23]; provider start 24; code-end 28; total 32.
    mov rsi,rsp
    mov edx,24
    call bound_read_exact
    movabs rax,0x0031444c424f4143
    cmp [rsp],rax
    jne fail
    mov eax,[rsp+8]
    cmp eax,13
    jb fail
    add rax,32
    mov dword ptr [rsp+24],0
    mov edx,[rsp+12]
    mov ecx,[rsp+16]
    movzx edi,word ptr [rsp+20]
    test edi,edi
    jz fail
    cmp edi,512
    ja fail
    movzx esi,byte ptr [rsp+22]
    test esi,esi
    jz fail
    cmp esi,32
    ja fail
    movzx r8d,byte ptr [rsp+23]
    cmp r8d,255
    jne .has_provider
    or edx,ecx
    jne fail
    jmp .total_bound
.has_provider:
    cmp r8d,esi
    jae fail
    cmp edx,1048544
    ja fail
    cmp ecx,edx
    jae fail
    add rax,15
    and rax,-16
    mov r9d,-1
    cmp rax,r9
    ja fail
    mov [rsp+24],eax
    add rax,rdx
.total_bound:
    mov r9d,-1
    cmp rax,r9
    ja fail
    mov [rsp+28],eax
    imul edx,edi,202
    imul ecx,esi,108
    add edx,ecx
    mov [rsp+36],edx
    add rax,rdx
    mov r9d,-1
    cmp rax,r9
    ja fail
    mov [rsp+32],eax
    # Require exact frame extent before any image allocation.
    mov eax,[rsp+8]
    mov edx,[rsp+12]
    lea rbx,[rax+rdx+25]
    mov edx,[rsp+36]
    add rbx,rdx
    mov edi,[r12+112]
    sub rsp,144
    mov rsi,rsp
    mov eax,5
    syscall
    test rax,rax
    jne fail
    cmp [rsp+48],rbx
    jne fail
    add rsp,144
    # Copy the runtime prefix into an image sized to actual payload.
    lea rbx,[rip+slot]
    sub rbx,0x400000
    mov [rsp+40],ebx
    mov esi,[rsp+32]
    add rsi,rbx
    mov eax,-1
    cmp rsi,rax
    ja fail
    mov [rsp+68],esi
    xor edi,edi
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r13,rax
    mov rdi,r13
    mov esi,0x400000
    mov ecx,[rsp+40]
    rep movsb
    mov rbp,rdi
    mov eax,[rsp+68]
    mov [r13+96],rax
    mov [r13+104],rax
    mov ecx,[rsp+32]
    mov al,0xcc
    rep stosb
    lea rsi,[rip+slot]
    mov rdi,rbp
    mov ecx,16
    rep movsb
    lea rsi,[rbp+32]
    mov edx,[rsp+8]
    call bound_read_exact
    cmp dword ptr [rbp+32],0x89495441
    jne fail
    cmp byte ptr [rbp+36],0xfc
    jne fail
    mov edx,[rsp+12]
    test edx,edx
    jz .bound_tables
    mov esi,[rsp+24]
    add rsi,rbp
    call bound_read_exact
.bound_tables:
    mov esi,[rsp+28]
    add rsi,rbp
    mov [rsp+48],rsi
    mov edx,[rsp+36]
    call bound_read_exact
    lea rsi,[rsp+64]
    mov edx,1
    call bound_read_exact
    cmp byte ptr [rsp+64],0xa7
    jne fail
.bound_eof:
    mov edi,[r12+112]
    lea rsi,[rsp+64]
    mov edx,1
    xor eax,eax
    syscall
    cmp rax,-4
    je .bound_eof
    test rax,rax
    jne fail
    # Package identities are padded printable ASCII; reject aliases or duplicated rows.
    mov rbx,[rsp+48]
    xor r11d,r11d
.package:
    cmp r11b,[rsp+22]
    jae .bind_start
    mov rdi,rbx
    mov ecx,64
    call padded_field
    lea rdi,[rbx+64]
    mov ecx,32
    call padded_field
    mov r9,[rsp+48]
.unique:
    cmp r9,rbx
    jae .provider_fields
    mov rsi,r9
    mov rdi,rbx
    mov ecx,8
    repe cmpsq
    je fail
    add r9,108
    jmp .unique
.provider_fields:
    cmp qword ptr [rbx+96],0
    jne fail
    cmp r11b,[rsp+23]
    jne .builtin_fields
    movzx eax,word ptr [rbx+104]
    cmp eax,11
    jbe fail
    cmp ax,[rbx+106]
    jne fail
    mov eax,[rsp+24]
    mov [rbx+96],eax
    add eax,[rsp+16]
    mov [rbx+100],eax
    jmp .next_package
.builtin_fields:
    cmp dword ptr [rbx+104],0
    jne fail
    movabs rax,0x66696e752d6f6163
    cmp [rbx],rax
    jne fail
    cmp qword ptr [rbx+8],0x646569
    jne fail
    mov rax,[rbx+16]
    or rax,[rbx+24]
    or rax,[rbx+32]
    or rax,[rbx+40]
    or rax,[rbx+48]
    or rax,[rbx+56]
    jne fail
    cmp dword ptr [rbx+64],0x2e342e30
    jne fail
    cmp dword ptr [rbx+68],0x30
    jne fail
    mov rax,[rbx+72]
    or rax,[rbx+80]
    or rax,[rbx+88]
    jne fail
.next_package:
    add rbx,108
    inc r11d
    jmp .package
.bind_start:
    mov [rsp+56],rbx
    movzx r11d,word ptr [rsp+20]
.bind_record:
    mov r9,[rsp+48]
.find_owner:
    cmp r9,[rsp+56]
    jae fail
    mov rsi,r9
    mov rdi,rbx
    mov ecx,8
    repe cmpsq
    je .owner
    add r9,108
    jmp .find_owner
.owner:
    cmp word ptr [rbx+66],0
    je fail
    movzx eax,word ptr [rbx+64]
    test eax,eax
    jz fail
    cmp dword ptr [r9+100],0
    jne .provider_service
    cmp eax,11
    ja fail
    jmp .width
.provider_service:
    cmp ax,[r9+104]
    jne fail
.width:
    cmp word ptr [rbx+70],4096
    ja fail
    movzx eax,word ptr [rbx+72]
    call valid_tag
    movzx r10d,word ptr [rbx+68]
    cmp r10d,32
    ja fail
    lea r9,[rbx+74]
    xor edx,edx
.arg_shape:
    test r10d,r10d
    jz .next_binding
    movzx eax,word ptr [r9+2]
    call valid_tag
    cmp eax,65535
    je .arg_width
    inc edx
.arg_width:
    movzx eax,word ptr [r9]
    add edx,eax
    cmp edx,4096
    ja fail
    add r9,4
    dec r10d
    jmp .arg_shape
.next_binding:
    add rbx,202
    dec r11d
    jnz .bind_record
    mov eax,[rsp+32]
    mov [rbp+16],eax
    mov eax,[rsp+28]
    sub eax,32
    mov [rbp+20],eax
    movzx eax,word ptr [rsp+20]
    mov [rbp+24],eax
    movzx eax,byte ptr [rsp+22]
    mov [rbp+28],eax
    mov r15d,[rsp+68]
    call publish_image
    test eax,eax
    jnz fail
    xor edi,edi
    jmp exit
valid_tag:
    cmp eax,127
    jbe .tag_ok
    cmp eax,65535
    jne fail
.tag_ok:
    ret
padded_field:
    cmp byte ptr [rdi],0
    je fail
.read_ascii:
    mov al,[rdi]
    inc rdi
    dec ecx
    test al,al
    jz .padding
    cmp al,33
    jb fail
    cmp al,126
    ja fail
    test ecx,ecx
    jnz .read_ascii
    jmp fail
.padding:
    xor eax,eax
    repe scasb
    jne fail
    ret
bound_read_exact:
    mov edi,[r12+112]
.bound_read_again:
    xor eax,eax
    syscall
    cmp rax,-4
    je .bound_read_again
    test rax,rax
    jle fail
    add rsi,rax
    sub rdx,rax
    jnz .bound_read_again
    ret
emit_bound: .asciz "--emit-bound"
target_win: .asciz "win64"
target_x64: .asciz "linux-x64"
target_arm: .asciz "linux-arm64"
target_rv: .asciz "linux-riscv64"
hex_digits: .ascii "0123456789abcdef"
compile_error: .ascii "cao: invalid source, incomplete emission, or output unavailable\n"
compile_error_end:
// rdi=UA payload, rsi=size, rdx=result (>= 4*count+5), eax=status, edx=result size.
parallel_native:
    push rbp
    push rbx
    push r12
    push r13
    push r14
    push r15
    sub rsp,512
    mov r12,rdi
    mov r13,rdx
    cmp rsi,8
    jb .pn_bad
    mov ebp,[r12+4]
    movzx r15d,byte ptr [r12+2]
    cmp ebp,1048576
    ja .pn_range
    cmp r15d,64
    ja .pn_range
    lea rax,[r15*8+8]
    lea rdx,[rax+rbp*4]
    cmp rdx,rsi
    jne .pn_bad
    cmp byte ptr [r12],4
    ja .pn_bad
    cmp byte ptr [r12+3],0
    jne .pn_bad
    movzx ebx,byte ptr [r12+1]
    lea edx,[rbx-1]
    cmp edx,7
    ja .pn_range
    test ebp,ebp
    jnz .pn_validate
    cmp byte ptr [r12],3
    jae .pn_range
.pn_validate:
    lea rdi,[r12+8]
    lea r8,[r12+rax]
.pn_stepcheck:
    cmp rdi,r8
    je .pn_plan
    mov eax,[rdi]
    lea edx,[rax-1]
    cmp edx,7
    ja .pn_bad
    cmp eax,5
    jb .pn_next
    cmp eax,6
    ja .pn_zeroarg
    cmp dword ptr [rdi+4],31
    ja .pn_range
    jmp .pn_next
.pn_zeroarg:
    cmp dword ptr [rdi+4],0
    jne .pn_range
.pn_next:
    add rdi,8
    jmp .pn_stepcheck
.pn_plan:
    cmp ebx,ebp
    cmova ebx,ebp
    mov [r13],bl
    mov eax,1
    cmp byte ptr [r12],0
    cmove eax,ebp
    mov [r13+1],eax
    test ebx,ebx
    jz .pn_merge
    mov rsi,rsp
    xor ecx,ecx
.pn_desc:
    mov [rsi],r12
    mov [rsi+8],r13
    mov [rsi+16],r8
    mov eax,ebp
    mul ecx
    div ebx
    mov [rsi+24],eax
    inc ecx
    mov eax,ebp
    mul ecx
    div ebx
    mov [rsi+28],eax
    mov qword ptr [rsi+32],0
    add rsi,64
    cmp ecx,ebx
    jb .pn_desc
    cmp ebx,1
    jne .pn_mmap
    mov rdi,rsp
    call parallel_worker
    jmp .pn_merge
.pn_mmap:
    xor edi,edi
    mov esi,131072
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae .pn_host
    mov r14,rax
    mov rbp,rsp
    xor r15d,r15d
.pn_clone:
    mov esi,r15d
    inc esi
    shl esi,14
    add rsi,r14
    sub rsi,16
    mov [rsi],rbp
    lea rdx,[rbp+36]
    mov r10,rdx
    xor r8d,r8d
    mov edi,0x350f00
    mov eax,56
    syscall
    test eax,eax
    js .pn_join
    jz .pn_child
    inc r15d
    add rbp,64
    cmp r15d,ebx
    jb .pn_clone
.pn_join:
    mov rbp,rsp
.pn_join_each:
    cmp rbp,rsp
    jb .pn_host
    mov rax,rbp
    sub rax,rsp
    shr rax,6
    cmp eax,r15d
    jae .pn_unmap
    lea rdi,[rbp+36]
.pn_wait:
    mov edx,[rdi]
    test edx,edx
    jz .pn_join_next
    xor esi,esi
    xor r10d,r10d
    mov eax,202
    syscall
    jmp .pn_wait
.pn_join_next:
    add rbp,64
    jmp .pn_join_each
.pn_unmap:
    mov rdi,r14
    mov esi,131072
    mov eax,11
    syscall
    cmp r15d,ebx
    jne .pn_host
.pn_merge:
    mov eax,[r13+1]
    lea edx,[rax*4+5]
    movzx r9d,byte ptr [r12]
    test r9d,r9d
    jz .pn_ok
    xor r8d,r8d
    cmp r9d,3
    jne .pn_reduce
    dec r8d
.pn_reduce:
    mov rsi,rsp
    mov ecx,ebx
.pn_merge_loop:
    test ecx,ecx
    jz .pn_merged
    mov eax,[rsi+32]
    call parallel_combine
    add rsi,64
    dec ecx
    jmp .pn_merge_loop
.pn_merged:
    mov [r13+5],r8d
.pn_ok:
    xor eax,eax
    jmp .pn_return
.pn_bad:
    mov eax,2
    jmp .pn_err
.pn_range:
    mov eax,3
    jmp .pn_err
.pn_host:
    mov eax,7
.pn_err:
    xor edx,edx
.pn_return:
    add rsp,512
    pop r15
    pop r14
    pop r13
    pop r12
    pop rbx
    pop rbp
    ret
.pn_child:
    pop rdi
    call parallel_worker
    xor edi,edi
    mov eax,60
    syscall
    ud2

parallel_worker:
    mov r10,rdi
    mov r11,[r10]
    movzx r9d,byte ptr [r11]
    xor r8d,r8d
    cmp r9d,3
    jne .pw_init
    dec r8d
.pw_init:
    mov edx,[r10+24]
.pw_item:
    cmp edx,[r10+28]
    jae .pw_end
    mov rsi,[r10+16]
    mov eax,[rsi+rdx*4]
    lea rsi,[r11+8]
.pw_op:
    cmp rsi,[r10+16]
    jae .pw_store
    mov ecx,[rsi+4]
    movzx edi,byte ptr [rsi]
    cmp edi,4
    ja .pw_hi
    cmp edi,2
    ja .pw_midhi
    je .pw_mul
    add eax,ecx
    jmp .pw_next
.pw_mul:
    imul eax,ecx
    jmp .pw_next
.pw_midhi:
    cmp edi,4
    jz .pw_and
    xor eax,ecx
    jmp .pw_next
.pw_and:
    and eax,ecx
    jmp .pw_next
.pw_hi:
    cmp edi,6
    ja .pw_index
    je .pw_shr
    rol eax,cl
    jmp .pw_next
.pw_shr:
    shr eax,cl
    jmp .pw_next
.pw_index:
    cmp edi,7
    je .pw_iadd
    xor eax,edx
    jmp .pw_next
.pw_iadd:
    add eax,edx
.pw_next:
    add rsi,8
    jmp .pw_op
.pw_store:
    test r9d,r9d
    jnz .pw_reduce
    mov rsi,[r10+8]
    mov [rsi+rdx*4+5],eax
    jmp .pw_advance
.pw_reduce:
    call parallel_combine
.pw_advance:
    inc edx
    jmp .pw_item
.pw_end:
    mov [r10+32],r8d
    ret
parallel_combine:
    cmp r9d,2
    jb .pc_sum
    je .pc_xor
    cmp r9d,3
    je .pc_min
    cmp r8d,eax
    cmovb r8d,eax
    ret
.pc_min:
    cmp r8d,eax
    cmova r8d,eax
    ret
.pc_xor:
    xor r8d,eax
    ret
.pc_sum:
    add r8d,eax
    ret
    .balign 32,0x90
slot:
    .ascii "CAOIMGLX64V4::::"
    .zero 16
