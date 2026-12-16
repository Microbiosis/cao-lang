// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.global _start
.equ CAP,0x102000
.equ OUT,0x110000
.equ QLEFT,0x100100
.equ NC,0x100104
.equ CP,0x100108
.equ INPUT_ONLY,0x102100
.equ EXTERNAL_IN,0x2100000
.equ PACK_IN,0x2300000
.equ PACK_MAX,0x120000
.equ PACK_FLAGS,0x102120
.equ EXTERNAL_PATH,0x102128
.equ PACK_SLOT,0x102140
.equ PACK_SERVICE,0x102144
_start:
    cld
    xor ebp,ebp
    mov r12,rsp
    cmp qword ptr [rsp],7
    jne .not_z
    mov rax,[rsp+16]
    cmp word ptr [rax],0x7a
    jne fail
    mov ebp,8
    jmp .startup
.not_z:
    cmp qword ptr [rsp],5
    jne .other
    mov rax,[rsp+16]
    cmp word ptr [rax],0x62
    jne .file_external
    mov ebp,5
    jmp .startup
.other:
    cmp qword ptr [rsp],3
    jne .normal
    mov rax,[rsp+16]
.file_external:
    cmp qword ptr [rsp],3
    jne fail
    cmp word ptr [rax],0x79
    jne fail
    mov rax,[rsp+24]
    cmp byte ptr [rax],47
    jne fail
    mov ebp,7
    jmp .startup
.normal:
    cmp qword ptr [rsp],1
    je .startup
    cmp qword ptr [rsp],2
    jne fail
    mov rax,[rsp+16]
    cmp word ptr [rax],0x71
    je .qq
    cmp word ptr [rax],0x78
    je .external_arg
    cmp word ptr [rax],0x77
    je .wire_arg
    cmp word ptr [rax],0x74
    jne fail
    inc ebp
.qq:
    inc ebp
    jmp .startup
.external_arg:
    mov ebp,6
    jmp .startup
.wire_arg:
    mov ebp,4
.startup:
    xor edi,edi
    mov esi,0x2430000
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r15,rax
    mov [r15+INPUT_ONLY],ebp
    cmp ebp,7
    jne .select
    mov rax,[r12+24]
    mov [r15+EXTERNAL_PATH],rax
.select:
    cmp ebp,8
    je external_files
    cmp ebp,5
    je builtin_files
    cmp ebp,6
    jae external_frames
    xor edi,edi
    mov rsi,r15
    mov edx,CAP+1
    cmp ebp,3
    jb .legacy
    lea rsi,[r15+PACK_IN]
    mov edx,PACK_MAX+1
    call read_bounded
    jmp pack_image
.legacy:
    call read_bounded
    cmp rax,9
    jb fail
    cmp rax,CAP
    ja fail
    cmp byte ptr [r15+rax-1],0xa7
    jne fail
    cmp ebp,1
    je .only_cqq
    cmp dword ptr [r15],0x31515443 # CTQ1
    je type_query
    test ebp,ebp
    jnz fail
    cmp dword ptr [r15],0x31504943 # CIP1
    je image
 .only_cqq:
    cmp dword ptr [r15],0x31515143 # CQQ1
    jne fail
    movzx r8d,word ptr [r15+4]
    movzx r9d,word ptr [r15+6]
    test r8d,r8d
    jz fail
    cmp r8d,512
    ja fail
    test r9d,r9d
    jz fail
    cmp r9d,512
    ja fail
    lea ecx,[r8+r9]
    imul ecx,100
    add ecx,9
    cmp rax,rcx
    jne fail
    mov [r15+QLEFT],r8d
    mov [r15+NC],r9d
    imul ecx,r8d,100
    lea rax,[r15+rcx+8]
    mov [r15+CP],rax
    lea rbx,[r15+8]
    lea rdi,[r15+OUT]
    mov al,0xa6
    stosb
.query:
    movzx r13d,byte ptr [rbx]
    cmp r13d,63
    ja .long_key
    jmp .key_width
.long_key:
    cmp dword ptr [r15+QLEFT],32
    ja fail
    cmp dword ptr [r15+NC],32
    ja fail
    cmp byte ptr [rbx+1],0
    je fail
.key_width:
    test r13d,r13d
    jz fail
    cmp r13d,95
    ja fail
    movzx eax,byte ptr [rbx+1]
    cmp eax,r13d
    jae fail
    mov al,0xb0
    stosb
    mov r12,[r15+CP]
    xor r14d,r14d
.candidate:
    cmp byte ptr [r12+2],0
    je .next
    mov ax,[r12]
    cmp ax,[rbx]
    jne .next
    mov al,0xb2
    stosb
    mov eax,r14d
    stosw
    mov eax,r13d
    stosb
    xor ecx,ecx
.zip:
    mov al,[rbx+3+rcx]
    stosb
    mov al,[r12+3+rcx]
    stosb
    inc ecx
    cmp ecx,r13d
    jb .zip
.next:
    add r12,100
    inc r14d
    cmp r14d,[r15+NC]
    jb .candidate
    mov al,0xb1
    stosb
    add rbx,100
    dec dword ptr [r15+QLEFT]
    jnz .query
    mov ax,0xa8a7
    stosb
    cmp dword ptr [r15+INPUT_ONLY],0
    jne .query_output
    mov al,0xa8
    stosb
.query_output:
    lea rsi,[r15+OUT]
    mov rdx,rdi
    sub rdx,rsi
    jmp emit
type_query:
    movzx ebp,word ptr [r15+4]
    test ebp,ebp
    jz fail
    cmp ebp,512
    ja fail
    lea r14,[r15+rax-1]
    lea rbx,[r15+6]
    lea rdi,[r15+OUT]
    mov al,0xa6
    stosb
.type_row:
    lea rax,[rbx+3]
    cmp rax,r14
    ja fail
    movzx r12d,byte ptr [rbx]
    cmp r12d,32
    ja fail
    movzx r9d,byte ptr [rbx+1] # result kind
    cmp r9d,6
    ja fail
    movzx r13d,byte ptr [rbx+2]
    test r13d,r13d
    jz fail
    cmp r13d,33
    ja fail
    lea r11,[rbx+3]
    lea rbx,[r11+r12]
    cmp rbx,r14
    ja fail
    mov al,0xb0
    stosb
    mov eax,r12d
    stosb
    mov eax,r9d
    stosb
    cmp r9d,1
    je .result_bytes
    call type_token
    cmp edx,1
    jne fail
    cmp byte ptr [rsi],45
    jne fail
    mov eax,65535
    jmp .put_result
.result_bytes:
    call type_width
.put_result:
    stosw
    xor r10d,r10d
.type_arg:
    cmp r10d,r12d
    jae .type_end
    movzx eax,byte ptr [r11+r10]
    test eax,eax
    jz fail
    cmp eax,2
    je fail
    cmp eax,6
    ja fail
    stosb
    cmp eax,1
    je .arg_bytes
    mov eax,65535
    jmp .put_arg
.arg_bytes:
    call type_width
.put_arg:
    stosw
    inc r10d
    jmp .type_arg
.type_end:
    test r13d,r13d
    jnz fail
    mov al,0xb1
    stosb
    dec ebp
    jnz .type_row
    cmp rbx,r14
    jne fail
    mov ax,0xa8a7
    cmp dword ptr [r15+INPUT_ONLY],2
    jne .type_seal
    stosb
    jmp .type_output
.type_seal:
    stosw
.type_output:
    lea rsi,[r15+OUT]
    mov rdx,rdi
    sub rdx,rsi
    jmp emit
type_width:
    call type_token
    xor eax,eax
.width_digit:
    movzx ecx,byte ptr [rsi]
    inc rsi
    sub ecx,48
    cmp ecx,9
    ja fail
    imul eax,eax,10
    add eax,ecx
    cmp eax,16384
    ja fail
    dec edx
    jnz .width_digit
    ret
type_token:
    test r13d,r13d
    jz fail
    dec r13d
    lea rsi,[rbx+4]
    cmp rsi,r14
    ja fail
    mov edx,[rbx]
    test edx,edx
    jz fail
    lea rbx,[rsi+rdx]
    cmp rbx,r14
    ja fail
    ret
// Consume raw code and the sealed metadata written by the native binder.
builtin_files:
    mov rdi,[r12+32]
    lea rsi,[r15+0x200000]
    mov edx,86018
    call read_named
    cmp eax,9
    jb fail
    cmp byte ptr [r15+0x200000+rax-1],0xa8
    jne fail
    mov r13,rax
    mov rdi,[r12+40]
    lea rsi,[r15+0x220000]
    mov edx,86018
    call read_named
    cmp rax,r13
    jne fail
    mov ecx,eax
    lea rsi,[r15+0x200000]
    lea rdi,[r15+0x220000]
    repe cmpsb
    jne fail
    lea rbx,[r15+PACK_IN]
    mov rdi,[r12+24]
    lea rsi,[rbx+20]
    mov edx,80002
    call read_named
    cmp eax,9
    jb fail
    cmp byte ptr [rbx+20+rax-1],0xa7
    jne fail
    mov byte ptr [rbx+20+rax],0xa8
    inc eax
    mov [rbx+4],eax
    lea rsi,[rbx+20+rax]
    xor edi,edi
    mov edx,1048578
    call read_bounded
    cmp eax,14
    jb fail
    mov ecx,[rbx+4]
    lea rsi,[rbx+20+rcx]
    cmp byte ptr [rsi+rax-1],0xa8
    jne fail
    mov byte ptr [rsi+rax-1],0xa7
    dec eax
    mov [rbx+8],eax
    mov dword ptr [rbx],0x31464943
    lea eax,[rax+rcx+21]
    jmp pack_image
read_named:
    cmp byte ptr [rdi],47
    jne fail
    push rsi
    push rdx
    mov esi,0xa0800                # O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK
    xor edx,edx
    mov eax,2
    syscall
    test eax,eax
    js fail
    mov edi,eax
    pop rdx
    pop rsi
    push rdi
    # Scratch input must be a regular file, never a pipe/device.
    sub rsp,160
    push rsi
    mov eax,5
    lea rsi,[rsp+8]
    syscall
    test eax,eax
    jne fail
    mov eax,[rsp+32]
    and eax,0xf000
    cmp eax,0x8000
    jne fail
    pop rsi
    add rsp,160
    call read_bounded
    pop rdi
    push rax
    mov eax,3
    syscall
    test eax,eax
    jne fail
    pop rax
    ret
# z CPC1_ROWS CBR1_ROWS MACHINE TYPED RECOMPUTED_TYPED
# independently named snapshots, exact compiler type receipt equality.
external_files:
    mov rdi,[r12+48]
    lea rsi,[r15+0x200000]
    mov edx,86018
    call read_named
    cmp eax,9
    jb fail
    cmp byte ptr [r15+0x200000+rax-1],0xa8
    jne fail
    mov r13,rax
    mov rdi,[r12+56]
    lea rsi,[r15+0x220000]
    mov edx,86018
    call read_named
    cmp rax,r13
    jne fail
    mov ecx,eax
    lea rsi,[r15+0x200000]
    lea rdi,[r15+0x220000]
    repe cmpsb
    jne fail
    mov rdi,[r12+16+8]   # CPR1
    lea rsi,[r15+EXTERNAL_IN]
    mov edx,1048558
    call read_named
    cmp eax,14
    jb fail
    cmp dword ptr [r15+EXTERNAL_IN],0x31525043
    jne fail
    mov edx,[r15+EXTERNAL_IN+4]
    add rdx,13
    cmp rax,rdx
    jne fail
    mov r13,rax
    mov rdi,[r12+32]     # CBR1
    lea rsi,[r15+EXTERNAL_IN+r13]
    mov edx,80002
    call read_named
    cmp eax,10
    jb fail
    lea rsi,[r15+EXTERNAL_IN+r13]
    movzx ecx,word ptr [rsi+4]
    imul ecx,102
    movzx edx,word ptr [rsi+6]
    imul edx,140
    lea rdx,[rcx+rdx+10]
    cmp rax,rdx
    jne fail
    add r13,rax
    mov rdi,[r12+40]
    lea rsi,[r15+EXTERNAL_IN+r13]
    mov edx,PACK_MAX+1
    sub edx,r13d
    jbe fail
    call read_named
    add rax,r13
    jmp external_loaded
# Take intact CPR1, CBR1 and app code, in that order. All sizes are
# derived here, and common image planning checks the aggregate budget.
external_frames:
    xor edi,edi
    lea rsi,[r15+EXTERNAL_IN]
    mov edx,PACK_MAX+1
    call read_bounded
external_loaded:
    cmp rax,37
    jb fail
    cmp rax,PACK_MAX
    ja fail
    lea rbx,[r15+EXTERNAL_IN]
    lea r14,[rbx+rax]
    cmp dword ptr [rbx],0x31525043     # CPR1
    jne fail
    mov r9d,[rbx+4]
    test r9d,r9d
    jz fail
    cmp r9d,1048544
    ja fail
    mov r10d,[rbx+8]
    cmp r10d,r9d
    jae fail
    lea rsi,[rbx+r9+13]
    lea rcx,[rsi+10]
    cmp rcx,r14
    ja fail
    cmp byte ptr [rsi-1],0xa8
    jne fail
    cmp dword ptr [rsi],0x31524243     # CBR1
    jne fail
    movzx eax,word ptr [rsi+4]
    dec eax
    cmp eax,31
    ja fail
    movzx ecx,word ptr [rsi+6]
    dec ecx
    cmp ecx,511
    ja fail
    inc eax
    inc ecx
    imul eax,eax,102
    imul ecx,ecx,140
    lea r11d,[rax+rcx+10]
    lea rdx,[rsi+r11]
    cmp rdx,r14
    jae fail
    cmp word ptr [rdx-2],0xa8a7
    jne fail
    mov r8,r14
    sub r8,rdx
    dec r8
    cmp r8,13
    jb fail
    cmp byte ptr [r14-1],0xa8
    jne fail
    lea rdi,[r15+PACK_IN]
    mov eax,0x31464943             # construct internal CIF1 only in Cao
    stosd
    mov eax,r11d
    stosd
    mov eax,r8d
    stosd
    mov eax,r9d
    stosd
    mov eax,r10d
    stosd
    mov ecx,r11d
    rep movsb
    mov ecx,r8d
    rep movsb
    lea rsi,[rbx+12]
    mov ecx,r9d
    rep movsb
    mov al,0xa7
    stosb
    lea rax,[r15+PACK_IN]
    sub rdi,rax
    mov rax,rdi
    jmp pack_image
pack_image:
    cmp rax,21
    jb fail
    cmp rax,PACK_MAX
    ja fail
    lea rbx,[r15+PACK_IN]
    cmp dword ptr [rbx],0x31464943
    jne fail
    cmp byte ptr [rbx+rax-1],0xa7
    jne fail
    mov edx,[rbx+4]
    mov r8d,[rbx+8]
    mov r9d,[rbx+12]
    mov r10d,[rbx+16]
    cmp edx,10
    jb fail
    cmp edx,80001
    ja fail
    cmp r8d,13
    jb fail
    cmp r8d,1048576
    ja fail
    cmp r9d,1048576
    ja fail
    lea ecx,[rdx+r8+21]
    add ecx,r9d
    cmp rax,rcx
    jne fail
    lea rsi,[rbx+20]
    lea rbp,[rsi+rdx]
    cmp word ptr [rbp-2],0xa8a7
    jne fail
    cmp dword ptr [rsi],0x31524243
    jne fail
    movzx r13d,word ptr [rsi+4]
    movzx r12d,word ptr [rsi+6]
    lea eax,[r13-1]
    cmp eax,31
    ja fail
    lea eax,[r12-1]
    cmp eax,511
    ja fail
    imul eax,r13d,102
    imul ecx,r12d,140
    lea eax,[rax+rcx+10]
    cmp eax,edx
    jne fail
    lea eax,[r12+r12*4+21]
    add eax,r8d
    add eax,r9d
    cmp eax,CAP
    ja fail
    add rsi,8
    mov byte ptr [r15+PACK_SLOT],255
    xor ecx,ecx
.pack_pkg:
    movzx eax,byte ptr [rsi]
    dec eax
    cmp eax,62
    ja fail
    movzx edx,byte ptr [rsi+1]
    dec edx
    cmp edx,30
    ja fail
    cmp eax,10
    jne .pack_service
    mov rax,0x66696e752d6f6163
    cmp [rsi+2],rax
    jne .pack_service
    cmp word ptr [rsi+10],0x6569
    jne .pack_service
    cmp byte ptr [rsi+12],0x64
    jne .pack_service
    mov byte ptr [r15+PACK_FLAGS+rcx],1
.pack_service:
    movzx eax,word ptr [rsi+98]
    cmp ax,[rsi+100]
    jne fail
    test eax,eax
    jz .pack_next
    cmp eax,11
    jbe fail
    cmp byte ptr [r15+PACK_FLAGS+rcx],0
    jne fail
    cmp byte ptr [r15+PACK_SLOT],255
    jne fail
    mov byte ptr [r15+PACK_SLOT],cl
    mov word ptr [r15+PACK_SERVICE],ax
.pack_next:
    add rsi,102
    inc ecx
    cmp ecx,r13d
    jb .pack_pkg
    mov rdi,r15
    mov eax,0x31504943
    stosd
    mov eax,r8d
    stosd
    mov eax,r9d
    stosd
    mov eax,r10d
    stosd
    mov eax,r12d
    stosw
    mov eax,r13d
    stosb
    mov al,[r15+PACK_SLOT]
    stosb
    mov ecx,r12d
.pack_route:
    movzx edx,word ptr [rsi]
    cmp edx,r13d
    jae fail
    cmp word ptr [rsi+6],32
    ja fail
    cmp word ptr [rsi+2],0
    je fail
    cmp word ptr [rsi+4],0
    je fail
    mov eax,[rsi+2]
    cmp dl,[r15+PACK_SLOT]
    jne .pack_write
    cmp ax,[r15+PACK_SERVICE]
    jne fail
.pack_write:
    stosd
    mov al,[r15+PACK_FLAGS+rdx]
    stosb
    add rsi,140
    dec ecx
    jnz .pack_route
    mov rsi,rbp
    lea ecx,[r8+r9]
    rep movsb
    mov al,0xa7
    stosb
    mov rax,rdi
    sub rax,r15
image:
    cmp rax,21
    jb fail
    mov r8d,[r15+4]             # code length
    mov r9d,[r15+8]             # provider span
    mov r10d,[r15+12]           # entry
    movzx r12d,word ptr [r15+16]
    movzx r13d,byte ptr [r15+18]
    movzx r14d,byte ptr [r15+19]
    cmp r8d,13
    jb fail
    cmp r8d,1048576
    ja fail
    cmp r9d,1048576
    ja fail
    test r12d,r12d
    jz fail
    cmp r12d,512
    ja fail
    test r13d,r13d
    jz fail
    cmp r13d,32
    ja fail
    test r9d,r9d
    jz .no_provider
    cmp r10d,r9d
    jae fail
    cmp r14d,r13d
    jae fail
    mov ecx,15
    jmp .budget
.no_provider:
    test r10d,r10d
    jnz fail
    cmp r14d,255
    jne fail
    xor ecx,ecx
.budget:
    imul edx,r12d,202
    imul esi,r13d,108
    add edx,esi
    add edx,ecx
    lea edx,[rdx+r8+32]
    add edx,r9d
    cmp edx,1048576
    ja fail
    lea ecx,[r12+r12*4+20]
    lea rdx,[rcx+r8+1]
    add rdx,r9
    cmp rax,rdx
    jne fail
    lea rbx,[r15+20]
    mov ebp,r12d
.route:
    cmp byte ptr [rbx+4],1
    ja fail
    jne .route_ok
    movzx eax,word ptr [rbx]
    movzx edx,word ptr [rbx+2]
    test eax,eax
    jz fail
    cmp eax,11
    ja fail
    cmp eax,2
    je .number2
    test edx,edx
    jz fail
    lea rsi,[rip+highest]
    cmp dl,[rsi+rax]
    ja fail
    cmp edx,255
    ja fail
    jmp .route_ok
.number2:
    cmp edx,64
    jb fail
    cmp edx,69
    jbe .route_ok
    cmp edx,72
    jb fail
    cmp edx,74
    jbe .route_ok
    cmp edx,80
    je .route_ok
    cmp edx,88
    jne fail
.route_ok:
    add rbx,5
    dec ebp
    jnz .route
    cmp dword ptr [r15+INPUT_ONLY],4
    je .packed_wire
    lea rdi,[r15+OUT]
    mov rax,0x0031444c424f4143
    stosq
    mov eax,r8d
    stosd
    mov eax,r9d
    stosd
    mov eax,r10d
    stosd
    mov eax,r12d
    stosw
    mov eax,r13d
    stosb
    mov eax,r14d
    stosb
    mov rsi,rbx
    lea ecx,[r8+r9]
    rep movsb
    mov al,0xa8
    stosb
    lea rsi,[r15+OUT]
    mov rdx,rdi
    sub rdx,rsi
    cmp dword ptr [r15+INPUT_ONLY],7
    je external_write
    cmp dword ptr [r15+INPUT_ONLY],8
    je .unsealed_emit
    cmp dword ptr [r15+INPUT_ONLY],5
    jne emit
.unsealed_emit:
    dec rdx                        # finalizer reads the unsealed image plan
    jmp emit
.packed_wire:
    lea edx,[rcx+r8+1]
    add edx,r9d
    mov rsi,r15
emit:
    mov edi,1
    call write_all
    xor edi,edi
    jmp exit_now
# The destination is a private scratch plan, never a final executable.
# Do not replace a colliding plan or acknowledge a partial write.
external_write:
    dec rdx
    push rsi
    push rdx
    mov rdi,[r15+EXTERNAL_PATH]
    mov esi,0xa00c1               # O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC
    mov edx,384                   # 0600
    mov eax,2
    syscall
    test rax,rax
    js fail
    mov edi,eax
    pop rdx
    pop rsi
    push rdi
    call write_all
    pop rdi
    mov eax,3
    syscall
    test rax,rax
    jne fail
    lea rsi,[rip+plan_ack]
    mov edx,1
    jmp emit
plan_ack: .byte 0xa8
highest: .byte 0,36,0,4,1,1,1,1,3,7,7,5
fail:
    mov edi,1
exit_now:
    mov eax,60
    syscall
read_bounded:
    mov r8,rsi
    mov r9,rdx
.rb:
    test rdx,rdx
    jz fail
    xor eax,eax
    syscall
    cmp rax,-4
    je .rb
    test rax,rax
    js fail
    jz .rdone
    add rsi,rax
    sub rdx,rax
    jmp .rb
.rdone:
    mov rax,r9
    sub rax,rdx
    ret
write_all:
    test rdx,rdx
    jz .wdone
    mov eax,1
    syscall
    cmp rax,-4
    je write_all
    test rax,rax
    jle fail
    add rsi,rax
    sub rdx,rax
    jmp write_all
.wdone:
    ret
