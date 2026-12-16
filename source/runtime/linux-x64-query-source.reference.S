// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.global _start
.equ BCAP,786435
.equ ACAP,1068052
.equ ABI,0xd0000
.equ OUT,0x1f0000
.equ DEC,0x210000
.equ PKG,0x211000
.equ EXPECT,0x212000
.equ ROW,0x213000
.equ QSTATE,0x214000
.equ ARGV,QSTATE
.equ MODE,QSTATE+8
.equ NARGS,QSTATE+12
.equ NQ,QSTATE+16
.equ NC,QSTATE+20
.equ NI,QSTATE+24
.equ NP,QSTATE+28
.equ DEST,QSTATE+32
.equ MASK,QSTATE+40
.equ SIG,QSTATE+44
.equ PLANARGV,QSTATE+48
.equ STAT,QSTATE+80
.equ SEEN_BIND,QSTATE+224
.equ SIGPTR,QSTATE+232
.equ WORDS,0x220000
.equ CONTRACTS,0x2a0000
.equ TYPEOUT,0x2b0000
.equ TYPED,0x371000
.equ OWNERS,0x387000
.equ SLOTS,0x387200
.equ PROVIDER,0x387220
_start:
    cld
    mov ebp,[rsp]
    cmp ebp,6
    jb fail
    cmp ebp,7
    ja fail
.argc:
    lea rbx,[rsp+8]
    xor edi,edi
    mov esi,0x388000
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r15,rax
    mov [r15+ARGV],rbx
    mov [r15+NARGS],ebp
    mov rax,[rbx+8]
    cmp word ptr [rax],0x6e
    je .builtin_meta
    cmp word ptr [rax],0x6d
    je .meta_mode
    cmp ebp,7
    ja fail
    cmp word ptr [rax],0x69
    je .import_mode
    cmp word ptr [rax],0x62
    je .method_mode
    cmp word ptr [rax],0x74
    jne fail
    mov byte ptr [r15+MODE],2
    jmp .import_mode
.builtin_meta:
    cmp ebp,7
    jne fail
    mov rsi,[rbx+48]
    cmp dword ptr [rsi],0x30303030
    jne fail
    cmp byte ptr [rsi+4],0
    jne fail
    dec dword ptr [r15+NARGS]
    jmp .raw_meta
.meta_mode:
    cmp ebp,7
    jne fail
.raw_meta:
    mov byte ptr [r15+MODE],3
    lea rax,[rip+raw_arg]
    jmp .plan_init
.method_mode:
    mov byte ptr [r15+MODE],1
.import_mode:
    mov rax,[rbx+40]
    cmp word ptr [rax],45
    je .plan_init
    cmp byte ptr [rax],47
    jne fail
.plan_init:
    mov [r15+PLANARGV],rax
    lea rcx,[rip+interop_arg]
    cmp byte ptr [r15+MODE],2
    jne .arg_set
    lea rcx,[rip+type_arg]
.arg_set:
    mov [r15+PLANARGV+8],rcx
    mov rdi,[rbx+16]
    mov rsi,r15
    mov edx,BCAP
    call file_in
    cmp eax,2
    jb fail
    cmp byte ptr [r15],0xc9
    jne fail
    lea r12,[r15+1]
    lea r13,[r15+rax]
.nonempty:
    call next_row
    test eax,eax
    js fail
    jz .nonempty
    cmp eax,3
    jne fail
    mov rdi,[r15+ROW]
    lea rsi,[rip+bind_magic]
    mov ecx,16
    cmp dword ptr [r15+ROW+8],15
    jne fail
    repe cmpsb
    jne fail
    lea rax,[r15+OUT+8]
    mov [r15+DEST],rax
.bind_rows:
    call next_row
    test eax,eax
    js .bind_done
    jz .bind_rows
    cmp eax,3
    jb fail
    mov rsi,[r15+ROW]
    cmp dword ptr [r15+ROW+8],6
    jne .method_row
    cmp dword ptr [rsi],0x6f706d69
    jne fail
    cmp word ptr [rsi+4],0x7472
    jne fail
    cmp eax,3
    jne fail
    cmp byte ptr [r15+SEEN_BIND],0
    jne fail
.import_row:
    mov eax,[r15+NI]
    cmp eax,32
    jae fail
    inc dword ptr [r15+NI]
    imul eax,eax,100
    lea rdi,[r15+EXPECT+rax]
    lea rsi,[r15+ROW+16]
    mov edx,1
    call add_key
    cmp byte ptr [r15+MODE],0
    jne .bind_rows
    mov rsi,rdi
    sub rsi,100
    mov rdi,[r15+DEST]
    mov ecx,100
    rep movsb
    mov [r15+DEST],rdi
    inc dword ptr [r15+NQ]
    jmp .bind_rows
.method_row:
    cmp dword ptr [r15+ROW+8],4
    jne fail
    cmp dword ptr [rsi],0x646e6962
    jne fail
    cmp dword ptr [r15+NI],0
    je fail
    mov byte ptr [r15+SEEN_BIND],1
    cmp byte ptr [r15+MODE],0
    je .bind_rows
    cmp dword ptr [r15+NQ],512
    jae fail
    cmp byte ptr [r15+MODE],2
    jne .bind_key
    cmp eax,35
    ja fail
    mov ebx,[r15+NQ]
    shl ebx,10
    lea rdi,[r15+WORDS+rbx]
    sub eax,2
    stosd
    lea rsi,[r15+ROW+32]
    lea ecx,[rax*4]
    rep movsd
.bind_key:
    inc dword ptr [r15+NQ]
    mov rdi,[r15+DEST]
    lea rsi,[r15+ROW+16]
    xor edx,edx
    call add_key
    mov [r15+DEST],rdi
    jmp .bind_rows
.bind_done:
    cmp byte ptr [r15+SEEN_BIND],0
    je fail
    cmp dword ptr [r15+NQ],0
    je fail
    cmp byte ptr [r15+MODE],0
    je .candidates
    mov rbx,[r15+ARGV]
    mov rdi,[rbx+32]
    lea rsi,[r15+DEC]
    mov edx,1097
    call file_in
    mov ecx,[r15+NI]
    xor ebx,ebx
    cmp byte ptr [r15+MODE],2
    jb .dec_size
    mov ebx,[r15+NQ]
.dec_size:
    lea edx,[rcx+rbx]
    lea edx,[rdx*2+9]
    cmp eax,edx
    jne fail
    cmp dword ptr [r15+DEC],0x31524243
    jne fail
    cmp word ptr [r15+DEC+4],cx
    jne fail
    cmp word ptr [r15+DEC+6],bx
    jne fail
    cmp byte ptr [r15+DEC+rax-1],0xa8
    jne fail
    xor eax,eax
.read_imports:
    movzx edx,word ptr [r15+DEC+8+rax*2]
    mov ecx,[r15+NARGS]
    sub ecx,5
    cmp edx,ecx
    jae fail
    bts dword ptr [r15+MASK],edx
    jc fail
    inc eax
    cmp eax,[r15+NI]
    jb .read_imports
.candidates:
    mov rbx,[r15+ARGV]
    mov rdi,[rbx+24]
    call abi_rows
    cmp dword ptr [r15+NARGS],6
    je .check_names
    mov rbx,[r15+ARGV]
    mov rdi,[rbx+48]
    call abi_rows
.check_names:
    cmp byte ptr [r15+MODE],0
    je .finish
    xor ebx,ebx
.compare:
    movzx eax,word ptr [r15+DEC+8+rbx*2]
    imul eax,eax,100
    lea rsi,[r15+PKG+rax]
    imul eax,ebx,100
    lea rdi,[r15+EXPECT+rax]
    mov ecx,100
    repe cmpsb
    jne fail
    inc ebx
    cmp ebx,[r15+NI]
    jb .compare
.finish:
    cmp dword ptr [r15+NC],0
    je fail
    cmp byte ptr [r15+MODE],3
    je .metadata
    cmp byte ptr [r15+MODE],2
    je .type_rows
    mov dword ptr [r15+OUT],0x31515143
    mov eax,[r15+NQ]
    mov word ptr [r15+OUT+4],ax
    mov eax,[r15+NC]
    mov word ptr [r15+OUT+6],ax
    mov rbx,[r15+DEST]
    lea r14,[r15+OUT]
    jmp .end_frame
.type_rows:
    lea r14,[r15+TYPEOUT]
    mov rdi,r14
    mov eax,0x31515443
    stosd
    mov eax,[r15+NQ]
    stosw
    mov r11d,[r15+NI]
    lea r11,[r15+DEC+8+r11*2]
    lea r12,[r15+OUT+8]
    lea r13,[r15+WORDS]
    mov ebp,[r15+NQ]
.type_row:
    movzx eax,word ptr [r11]
    add r11,2
    cmp eax,[r15+NC]
    jae fail
    imul edx,eax,38
    lea rdx,[r15+CONTRACTS+rdx]
    add eax,[r15+NQ]
    imul eax,eax,100
    lea rsi,[r15+OUT+8+rax]
    cmp byte ptr [rsi+2],1
    jne fail
    push rdi
    mov rdi,r12
    mov ecx,100
    repe cmpsb
    pop rdi
    jne fail
    movzx ecx,byte ptr [rdx+4]
    cmp ecx,32
    ja fail
    mov al,cl
    stosb
    mov al,[rdx+5]
    cmp al,6
    ja fail
    stosb
    mov r10d,[r13]
    mov eax,r10d
    stosb
    lea rsi,[rdx+6]
    rep movsb
    lea r8,[r13+4]
.type_token:
    mov ecx,[r8+8]
    test ecx,ecx
    jz fail
    lea rax,[rdi+rcx+4]
    sub rax,r14
    cmp rax,BCAP
    jae fail
    mov eax,ecx
    stosd
    mov rsi,[r8]
    rep movsb
    add r8,16
    dec r10d
    jnz .type_token
    add r13,1024
    add r12,100
    dec ebp
    jnz .type_row
    mov rbx,rdi
    jmp .end_frame
// Map ABI package order to compact slots; emit package and call records
// only after reading both sealed decisions and checked type receipts.
.metadata:
    cmp dword ptr [r15+NP],1
    je .metadata_records
    cmp dword ptr [r15+NP],2
    jne fail
    test dword ptr [r15+MASK],2
    jz fail
    lea rdi,[r15+PKG+100]
    cmp byte ptr [rdi+1],7
    jne .provider_unified
    lea rsi,[rip+lab_name]
    add rdi,3
    mov ecx,7
    repe cmpsb
    je fail
    jmp .provider_contracts
.provider_unified:
    cmp byte ptr [rdi+1],11
    jne .provider_contracts
    lea rsi,[rip+unified_name]
    add rdi,3
    mov ecx,11
    repe cmpsb
    je fail
.provider_contracts:
    # Scan all provider declarations, including methods never called.
    mov ecx,[r15+NC]
    lea rsi,[r15+CONTRACTS]
    xor edx,edx
    xor r8d,r8d
.next_contract:
    cmp byte ptr [r15+OWNERS+rdx],1
    jne .advance_contract
    movzx eax,word ptr [rsi]
    cmp eax,11
    jbe fail
    test r8d,r8d
    jz .save_service
    cmp eax,r8d
    jne fail
.save_service:
    mov r8d,eax
.advance_contract:
    add rsi,38
    inc edx
    dec ecx
    jnz .next_contract
    test r8d,r8d
    jz fail
    mov [r15+PROVIDER],r8w
.metadata_records:
    mov rbx,[r15+ARGV]
    mov rdi,[rbx+40]
    lea rsi,[r15+TYPED]
    mov edx,86017
    call file_in
    cmp eax,9
    jb fail
    lea r13,[r15+TYPED+rax-1]
    cmp byte ptr [r13],0xa8
    jne fail
    lea r14,[r15+TYPEOUT]
    mov rdi,r14
    mov eax,0x31524243
    stosd
    mov eax,[r15+NI]
    stosw
    mov eax,[r15+NQ]
    stosw
    xor r8d,r8d
    xor r9d,r9d
.package_row:
    bt dword ptr [r15+MASK],r8d
    jnc .next_pkg
    mov [r15+SLOTS+r8],r9b
    inc r9d
    imul eax,r8d,100
    lea rsi,[r15+PKG+rax]
    movzx ecx,byte ptr [rsi+1]
    test ecx,ecx
    jz fail
    movzx eax,byte ptr [rsi]
    sub eax,ecx
    dec eax
    jle fail
    mov r10d,eax
    mov [rdi],cl
    mov [rdi+1],al
    push rdi
    add rdi,2
    add rsi,3
    rep movsb
    inc rsi
    lea rdi,[rsp]
    mov rdi,[rdi]
    add rdi,66
    mov ecx,r10d
    rep movsb
    pop rdi
    test r8d,r8d
    jz .pkg_emitted
    mov ax,[r15+PROVIDER]
    test ax,ax
    jz fail
    mov [rdi+98],ax
    mov [rdi+100],ax
.pkg_emitted:
    add rdi,102
.next_pkg:
    inc r8d
    cmp r8d,[r15+NP]
    jb .package_row
    cmp r9d,[r15+NI]
    jne fail
    cmp dword ptr [r15+NP],2
    jne .meta_loop_setup
    test dword ptr [r15+MASK],2
    jz fail
.meta_loop_setup:
    mov eax,[r15+NI]
    lea r11,[r15+DEC+8+rax*2]
    lea r12,[r15+OUT+8]
    lea rbx,[r15+TYPED]
    mov ebp,[r15+NQ]
.meta_row:
    movzx eax,word ptr [r11]
    add r11,2
    cmp eax,[r15+NC]
    jae fail
    movzx r9d,byte ptr [r15+OWNERS+rax]
    imul edx,eax,38
    lea rdx,[r15+CONTRACTS+rdx]
    add eax,[r15+NQ]
    imul eax,eax,100
    lea rsi,[r15+OUT+8+rax]
    cmp byte ptr [rsi+2],1
    jne fail
    push rdi
    mov rdi,r12
    mov ecx,100
    repe cmpsb
    pop rdi
    jne fail
    movzx r8d,byte ptr [rdx+4]
    cmp r8d,32
    ja fail
    lea rax,[r8+r8*4]
    lea rax,[rbx+rax+8]
    cmp rax,r13
    ja fail
    cmp byte ptr [rbx],0xb0
    jne fail
    cmp byte ptr [rbx+1],r8b
    jne fail
    movzx eax,byte ptr [rdx+5]
    cmp eax,6
    ja fail
    cmp byte ptr [rbx+2],al
    jne fail
    movzx eax,byte ptr [r15+SLOTS+r9]
    mov [rdi],ax
    mov eax,[rdx]
    test r9d,r9d
    jz .write_route
    cmp ax,[r15+PROVIDER]
    jne fail
.write_route:
    mov [rdi+2],eax
    mov [rdi+6],r8w
    lea rsi,[rbx+3]
    xor ecx,ecx
.meta_argument:
    cmp ecx,r8d
    je .meta_result
    movzx eax,byte ptr [rsi]
    cmp al,[rdx+rcx+6]
    jne fail
    cmp eax,1
    je .meta_arg_bytes
    cmp eax,3
    jb fail
    cmp eax,6
    ja fail
    cmp word ptr [rsi+3],127
    ja fail
    jmp .meta_arg_width
.meta_arg_bytes:
    cmp word ptr [rsi+3],0xffff
    jne fail
.meta_arg_width:
    cmp word ptr [rsi+1],4096
    ja fail
    mov eax,[rsi+1]
    mov [rdi+12+rcx*4],eax
    add rsi,5
    inc ecx
    jmp .meta_argument
.meta_result:
    cmp byte ptr [rsi+4],0xb1
    jne fail
    cmp word ptr [rsi],4096
    ja fail
    cmp byte ptr [rdx+5],3
    jb .meta_result_raw
    cmp word ptr [rsi+2],127
    ja fail
    jmp .meta_result_write
.meta_result_raw:
    cmp word ptr [rsi+2],0xffff
    jne fail
.meta_result_write:
    mov eax,[rsi]
    mov [rdi+8],eax
    lea rbx,[rsi+5]
    add rdi,140
    add r12,100
    dec ebp
    jnz .meta_row
    cmp rbx,r13
    jne fail
    mov byte ptr [rdi],0xa7
    mov rbx,[r15+ARGV]
    mov rbx,[rbx+8]
    cmp word ptr [rbx],0x6e
    mov rbx,rdi
    je .output_frame
    lea rbx,[rdi+1]
    mov byte ptr [rbx],0xa8
    jmp .output_frame
.end_frame:
    mov byte ptr [rbx],0xa7
.output_frame:
    mov rax,[r15+PLANARGV]
    cmp word ptr [rax],45
    je .raw_output
    lea rdi,[rip+memname]
    xor esi,esi
    mov eax,319
    syscall
    test rax,rax
    js fail
    mov ebp,eax
    jmp .write_setup
.raw_output:
    mov ebp,1
.write_setup:
    mov rsi,r14
    lea rdx,[rbx+1]
    sub rdx,rsi
.write:
    mov edi,ebp
    mov eax,1
    syscall
    cmp rax,-4
    je .write
    test rax,rax
    jle fail
    add rsi,rax
    sub rdx,rax
    jnz .write
    mov rax,[r15+PLANARGV]
    cmp word ptr [rax],45
    je .raw_success
    mov edi,ebp
    xor esi,esi
    xor edx,edx
    mov eax,8
    syscall
    test rax,rax
    jnz fail
    test ebp,ebp
    jz .execute
    mov edi,ebp
    xor esi,esi
    mov eax,33
    syscall
    test rax,rax
    js fail
    mov edi,ebp
    mov eax,3
    syscall
.execute:
    mov rdi,[r15+PLANARGV]
    lea rsi,[r15+PLANARGV]
    lea rdx,[r15+PLANARGV+16]
    mov eax,59
    syscall
    jmp fail
.raw_success:
    xor edi,edi
    mov eax,60
    syscall
abi_rows:
    lea rsi,[r15+ABI]
    mov edx,ACAP
    call file_in
    cmp eax,16
    jb fail
    cmp dword ptr [r15+ABI],0x34424143
    jne fail
    mov ecx,[r15+ABI+4]
    test ecx,ecx
    jz fail
    cmp ecx,262144
    ja fail
    mov edx,[r15+ABI+8]
    cmp edx,2
    jb fail
    cmp edx,BCAP
    ja fail
    mov edi,[r15+ABI+12]
    cmp edi,39
    jb fail
    cmp edi,19457
    ja fail
    lea esi,[rcx+rdx+16]
    add edi,esi
    cmp edi,eax
    jne fail
    cmp byte ptr [r15+ABI+rax-1],0xa8
    jne fail
    sub eax,esi
    dec eax
    xor edx,edx
    mov ebx,38
    div ebx
    test edx,edx
    jnz fail
    mov [r15+SIG],eax
    lea r12,[r15+ABI+rcx+16]
    lea r13,[r15+ABI+rsi]
    mov [r15+SIGPTR],r13
    cmp byte ptr [r12],0xc9
    jne fail
    inc r12
    call next_row
    cmp eax,5
    jne fail
    cmp dword ptr [r15+ROW+8],14
    jne fail
    mov rdi,[r15+ROW]
    lea rsi,[rip+abi_magic]
    mov ecx,15
    repe cmpsb
    jne fail
    mov eax,[r15+NP]
    imul eax,eax,100
    lea rdi,[r15+PKG+rax]
    lea rsi,[r15+ROW+32]
    mov edx,1
    call add_key
    cmp byte ptr [r15+MODE],0
    jne .methods
    lea rsi,[rdi-100]
    mov rdi,[r15+DEST]
    mov ecx,100
    rep movsb
    mov [r15+DEST],rdi
    inc dword ptr [r15+NC]
.methods:
    call next_row
    test eax,eax
    js .abi_done
    jz .methods
    cmp eax,5
    jne fail
    sub dword ptr [r15+SIG],1
    jc fail
    mov rdx,[r15+SIGPTR]
    add qword ptr [r15+SIGPTR],38
    cmp byte ptr [r15+MODE],2
    jb .not_type
    mov eax,[r15+NC]
    cmp eax,512
    jae fail
    mov ecx,[r15+NP]
    mov [r15+OWNERS+rax],cl
    imul eax,eax,38
    lea rdi,[r15+CONTRACTS+rax]
    mov rsi,rdx
    mov ecx,38
    rep movsb
.not_type:
    cmp byte ptr [r15+MODE],0
    je .methods
    cmp dword ptr [r15+NC],512
    jae fail
    inc dword ptr [r15+NC]
    mov rdi,[r15+DEST]
    lea rsi,[r15+ROW]
    xor edx,edx
    call add_key
    mov eax,[r15+NP]
    bt dword ptr [r15+MASK],eax
    setc byte ptr [rdi-98]
    mov [r15+DEST],rdi
    jmp .methods
.abi_done:
    cmp dword ptr [r15+SIG],0
    jne fail
    inc dword ptr [r15+NP]
    ret
// add_key: RDI output (advances 100), RSI address of token descriptor,
// EDX requests the version field. Anonymous mapped output starts as zeros.
add_key:
    push rdi
    mov r8,rsi
    mov r9d,edx
    mov ecx,[r8+8]
    cmp ecx,63
    ja fail
    mov [rdi],cl
    mov byte ptr [rdi+2],1
    mov rsi,[r8]
    add rdi,3
    rep movsb
    test r9d,r9d
    jz .key_done
    mov rax,[rsp]
    mov dl,[rax]
    mov [rax+1],dl
    mov al,1
    stosb
    mov ecx,[r8+24]
    cmp ecx,31
    ja fail
    mov rsi,[r8+16]
    mov rax,[rsp]
    inc dl
    add dl,cl
    mov [rax],dl
    rep movsb
.key_done:
    pop rdi
    add rdi,100
    ret
// next_row returns count, or -1 on canonical terminal byte.
next_row:
    xor r8d,r8d
    lea r9,[r15+ROW]
    lea rax,[r12+1]
    cmp rax,r13
    ja fail
    jne .field
    cmp byte ptr [r12],0xa8
    jne fail
    mov eax,-1
    ret
.field:
    cmp r12,r13
    jae fail
    cmp byte ptr [r12],0
    je .row_end
    cmp r8d,48
    jae fail
    mov [r9],r12
    xor ecx,ecx
.scan:
    cmp r12,r13
    jae fail
    cmp byte ptr [r12],0
    lea r12,[r12+1]
    je .field_end
    inc ecx
    jmp .scan
.field_end:
    mov [r9+8],ecx
    add r9,16
    inc r8d
    jmp .field
.row_end:
    inc r12
    mov eax,r8d
    ret
// file_in: absolute regular file into RSI, max bytes EDX, return RAX size.
file_in:
    cmp byte ptr [rdi],47
    jne fail
    push rsi
    push rdx
    mov esi,0xa0800
    xor edx,edx
    mov eax,2
    syscall
    test rax,rax
    js fail
    mov edi,eax
    lea rsi,[r15+STAT]
    mov eax,5
    syscall
    test rax,rax
    js fail
    mov eax,[r15+STAT+24]
    and eax,0xf000
    cmp eax,0x8000
    jne fail
    pop r8
    pop r9
    inc r8
    xor ebp,ebp
.read:
    xor eax,eax
    lea rsi,[r9+rbp]
    mov rdx,r8
    sub rdx,rbp
    syscall
    cmp rax,-4
    je .read
    test rax,rax
    js fail
    jz .read_done
    add rbp,rax
    cmp rbp,r8
    jae fail
    jmp .read
.read_done:
    mov eax,3
    syscall
    mov rax,rbp
    ret
fail:
    mov edi,2
    lea rsi,[rip+message]
    mov edx,message_end-message
    mov eax,1
    syscall
    mov edi,1
    mov eax,60
    syscall
bind_magic: .asciz "CAO-SOURCE-BIND"
abi_magic: .asciz "CAO-NATIVE-ABI"
interop_arg: .asciz "q"
type_arg: .asciz "t"
raw_arg: .asciz "-"
memname: .asciz "cao-query-source"
message: .ascii "cao-query-source: invalid namespace input\n"
message_end:

lab_name: .ascii "cao-lab"
unified_name: .ascii "cao-unified"
