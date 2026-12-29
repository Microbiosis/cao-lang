// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.global _start
.equ RAW,4096
.equ HDR,256
.equ IM,512
.equ MT,640
_start:
    cld
    mov r12,rsp
    cmp qword ptr [r12],3
    jb fail
    cmp qword ptr [r12],4
    ja fail
    xor edi,edi
    mov esi,0x200000
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r15,rax
    mov rsi,[r12+16]
    cmp byte ptr [rsi+1],0
    jne fail
    movzx ebp,byte ptr [rsi]
    cmp ebp,'c'
    je count_bindings
    cmp ebp,'d'
    je decisions
    cmp ebp,'i'
    je object_identity
    cmp qword ptr [r12],3
    jne fail
    mov r13d,262144
    cmp ebp,'a'
    je .snapshot
    cmp ebp,'f'
    je .snapshot
    mov r13d,1048576
    cmp ebp,'o'
    je .snapshot
    cmp ebp,'s'
    jne fail
    // The SHA padding frame carries a u24 byte length. Stream the
    // exact source snapshot up to that representable byte length;
    // do not impose the former primitive expansion or 4 MiB file cap.
    jmp source_snapshot
.snapshot:
    mov rdi,[r12+24]
    call open_regular
    mov r14d,edi
    mov rbx,[r15+48]            # original fstat size
    cmp rbx,r13
    ja fail
    lea rsi,[r15+RAW]
    lea rdx,[r13+1]
    call read_bounded
    cmp rax,rbx
    jne fail
    mov edi,r14d
    mov eax,3
    syscall
    test rax,rax
    jne fail
    cmp ebp,'f'
    jne .write_snapshot
    lea rdi,[r15+RAW]
    mov rcx,rbx
    test rcx,rcx
    jz .add_suffix
    mov al,0xff
    repne scasb
    je fail
.add_suffix:
    mov byte ptr [r15+RAW+rbx],0xff
    inc rbx
.write_snapshot:
    mov edi,1
    lea rsi,[r15+RAW]
    mov rdx,rbx
    call write_all
    jmp done
source_snapshot:
    mov rdi,[r12+24]
    call open_regular
    mov r14d,edi
    mov rbx,[r15+48]
    cmp rbx,0xffffff
    ja sha_length_fail
.source_loop:
    test rbx,rbx
    jz .source_eof
    mov edx,65536
    cmp rbx,65536
    cmovb edx,ebx
    mov edi,r14d
    lea rsi,[r15+RAW]
    xor eax,eax
    syscall
    cmp rax,-4
    je .source_loop
    test rax,rax
    jle fail
    sub rbx,rax
    mov rdx,rax
    mov edi,1
    lea rsi,[r15+RAW]
    call write_all
    jmp .source_loop
.source_eof:
    mov edi,r14d
    lea rsi,[r15+RAW]
    mov edx,1
    xor eax,eax
    syscall
    cmp rax,-4
    je .source_eof
    test rax,rax
    jne fail
    mov edi,r14d
    mov eax,3
    syscall
    test rax,rax
    jne fail
    jmp done
sha_length_fail:
    lea rsi,[rip+sha_length_msg]
    mov edx,sha_length_end-sha_length_msg
    mov edi,2
    mov eax,1
    syscall
    mov edi,1
    jmp exit_now
object_identity:
    cmp qword ptr [r12],4
    jne fail
    mov rdi,[r12+24]
    call open_regular
    mov r14d,edi
    lea rsi,[r15+RAW]
    mov edx,97
    call read_bounded
    cmp rax,96
    jne fail
    mov edi,r14d
    mov eax,3
    syscall
    test rax,rax
    jne fail
    mov rdi,[r12+32]
    call open_regular
    mov r14d,edi
    lea rsi,[r15+RAW+96]
    mov edx,34
    call read_bounded
    cmp rax,33
    jne fail
    cmp byte ptr [r15+RAW+128],0xa6
    jne fail
    mov edi,r14d
    mov eax,3
    syscall
    test rax,rax
    jne fail
    mov edi,1
    lea rsi,[r15+RAW]
    mov edx,128
    call write_all
    jmp done
decisions:
    mov rdi,[r12+24]
    call open_regular
    mov r14d,edi
    lea rsi,[r15+IM]
    mov edx,66
    call read_bounded
    cmp rax,3
    jb fail
    test al,1
    jz fail
    cmp byte ptr [r15+IM+rax-1],0xa8
    jne fail
    dec eax
    mov ebx,eax
    mov edi,r14d
    mov eax,3
    syscall
    test rax,rax
    jne fail
    xor ecx,ecx
    xor edx,edx
.import:
    movzx eax,word ptr [r15+IM+rcx]
    cmp eax,32
    jae fail
    bts edx,eax
    jc fail
    add ecx,2
    cmp ecx,ebx
    jb .import
    xor ebp,ebp
    cmp qword ptr [r12],3
    je .emit_dec
    mov rdi,[r12+32]
    call open_regular
    mov r14d,edi
    lea rsi,[r15+MT]
    mov edx,1026
    call read_bounded
    cmp rax,3
    jb fail
    test al,1
    jz fail
    cmp byte ptr [r15+MT+rax-1],0xa8
    jne fail
    dec eax
    mov ebp,eax
    mov edi,r14d
    mov eax,3
    syscall
    test rax,rax
    jne fail
    // Multiple callsites may legitimately resolve to the same method.
    xor ecx,ecx
.method:
    cmp word ptr [r15+MT+rcx],512
    jae fail
    add ecx,2
    cmp ecx,ebp
    jb .method
.emit_dec:
    mov dword ptr [r15+HDR],0x31524243 # CBR1
    mov eax,ebx
    shr eax,1
    mov [r15+HDR+4],ax
    mov eax,ebp
    shr eax,1
    mov [r15+HDR+6],ax
    mov edi,1
    lea rsi,[r15+HDR]
    mov edx,8
    call write_all
    mov edi,1
    lea rsi,[r15+IM]
    mov edx,ebx
    call write_all
    mov edi,1
    lea rsi,[r15+MT]
    mov edx,ebp
    call write_all
    mov edi,1
    lea rsi,[rip+marker]
    mov edx,1
    call write_all
    jmp done
// Count only after CBL1 has matched the source and ABI locks, and
// CBQ3 has resolved the selected methods and run the native type validator.
// Both receipts are mandatory and must have exactly the same row count.
count_bindings:
    cmp qword ptr [r12],4
    jne fail
    mov rdi,[r12+24]
    lea rsi,[r15+IM]
    mov edx,1098
    call receipt_file
    cmp eax,13
    jb fail
    cmp dword ptr [r15+IM],0x31524243
    jne fail
    movzx ecx,word ptr [r15+IM+4]
    test ecx,ecx
    jz fail
    cmp ecx,32
    ja fail
    movzx ebp,word ptr [r15+IM+6]
    test ebp,ebp
    jz fail
    cmp ebp,512
    ja fail
    lea edx,[rcx+rbp]
    lea edx,[rdx*2+9]
    cmp eax,edx
    jne fail
    cmp byte ptr [r15+IM+rax-1],0xa8
    jne fail
    lea rbx,[r15+IM+8]
    xor edx,edx
.count_imports:
    movzx eax,word ptr [rbx]
    cmp eax,32
    jae fail
    bts edx,eax
    jc fail
    add rbx,2
    dec ecx
    jnz .count_imports
    mov ecx,ebp
.count_methods:
    cmp word ptr [rbx],512
    jae fail
    add rbx,2
    dec ecx
    jnz .count_methods
    mov rdi,[r12+32]
    lea rsi,[r15+RAW]
    mov edx,86018
    call receipt_file
    cmp eax,9
    jb fail
    lea r13,[r15+RAW+rax-1]
    cmp byte ptr [r13],0xa8
    jne fail
    mov r14d,ebp
    lea rbx,[r15+RAW]
.type_row:
    lea rax,[rbx+8]
    cmp rax,r13
    ja fail
    cmp byte ptr [rbx],0xb0
    jne fail
    movzx r10d,byte ptr [rbx+1]
    cmp r10d,32
    ja fail
    movzx r11d,byte ptr [rbx+2]
    cmp r11d,6
    ja fail
    lea rsi,[rbx+3]
    lea rax,[r10+r10*4]
    lea rax,[rsi+rax+5]
    cmp rax,r13
    ja fail
    test r10d,r10d
    jz .type_result
.type_arg:
    movzx ecx,byte ptr [rsi]
    cmp ecx,1
    je .arg_raw
    cmp ecx,3
    jb fail
    cmp ecx,6
    ja fail
    cmp word ptr [rsi+3],127
    ja fail
    jmp .arg_width
.arg_raw:
    cmp word ptr [rsi+3],0xffff
    jne fail
.arg_width:
    cmp word ptr [rsi+1],4096
    ja fail
    add rsi,5
    dec r10d
    jnz .type_arg
.type_result:
    cmp word ptr [rsi],4096
    ja fail
    cmp r11d,3
    jb .result_raw
    cmp word ptr [rsi+2],127
    ja fail
    jmp .type_end
.result_raw:
    cmp word ptr [rsi+2],0xffff
    jne fail
.type_end:
    cmp byte ptr [rsi+4],0xb1
    jne fail
    lea rbx,[rsi+5]
    dec r14d
    jnz .type_row
    cmp rbx,r13
    jne fail
    mov word ptr [r15+HDR],bp
    mov byte ptr [r15+HDR+2],0xa3
    mov edi,1
    lea rsi,[r15+HDR]
    mov edx,3
    call write_all
    jmp done
receipt_file:
    cmp byte ptr [rdi],'/'
    jne fail
    push rsi
    push rdx
    call open_regular
    pop rdx
    pop rsi
    mov r14d,edi
    call read_bounded
    mov rbx,rax
    mov edi,r14d
    mov eax,3
    syscall
    test rax,rax
    jne fail
    mov rax,rbx
    ret
done:
    xor edi,edi
    jmp exit_now
open_regular:
    mov esi,0x80800              # CLOEXEC | NONBLOCK
    xor edx,edx
    mov eax,2
    syscall
    test rax,rax
    js fail
    mov edi,eax
    mov rsi,r15
    mov eax,5
    syscall
    test rax,rax
    jne fail
    mov eax,[r15+24]
    and eax,0xf000
    cmp eax,0x8000
    jne fail
    ret
fail:
    lea rsi,[rip+msg]
    mov edx,msg_end-msg
    mov edi,2
    mov eax,1
    syscall
    mov edi,1
exit_now:
    mov eax,60
    syscall
marker: .byte 0xa8
sha_length_msg: .ascii "cao-front-data: source exceeds u24 SHA snapshot length\n"
sha_length_end:
msg: .ascii "cao-front-data: invalid snapshot or binding receipt\n"
msg_end:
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
