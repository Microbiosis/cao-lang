// SPDX-License-Identifier: MIT
// Instruction reference; the .cao source emits this Linux executable.
.intel_syntax noprefix
.text
.global _start
.equ ROOT,0
.equ ENV,24
.equ ARGV,40
.equ IN,56
.equ OUT,60
.equ STATUS,64
.equ PID,68
.equ ID_FILE,104
.equ RAW_LEN,112
.equ LEX_LEN,120
.equ SHAPE_LEN,128
.equ BUILTIN,136
.equ GRAMMAR_ROWS,140
.equ STAT,256
.equ HEADER,512
.equ ID,2048
.equ TOKEN,2208
.equ PATH,8192
.equ RAW,65536
.equ LEX,0x60000
.equ ABI_MAX,262144
.equ SIGNATURES,0x124000
.equ SIG_WIDTH,38
.equ SIG_LIMIT,512
_start:
    cld
    mov r12,rsp
    cmp qword ptr [r12],4
    jne usage
    xor edi,edi
    mov esi,0x132000
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r15,rax
    mov rax,[r12+16]
    cmp byte ptr [rax],0
    je usage
    mov [r15+ROOT],rax
    mov rax,[r12+32]
    mov [r15+ID_FILE],rax
    lea rax,[rip+env_path]
    mov [r15+ENV],rax

    mov rdi,[r12+24]
    call open_regular
    lea rsi,[r15+RAW]
    mov edx,ABI_MAX+1
    call read_bounded
    test rax,rax
    jz fail
    cmp rax,ABI_MAX
    ja fail
    mov [r15+RAW_LEN],rax
    // Preserve the historical ABI validator input bounds and receipt.
    cmp eax,2
    jb fail
    cmp eax,65536
    jae fail
    lea rsi,[r15+RAW]
    cmp byte ptr [rsi+rax-1],10
    jne fail
    mov ecx,eax
    xor edx,edx
.count_newlines:
    cmp byte ptr [rsi],10
    sete bl
    movzx ebx,bl
    add edx,ebx
    inc rsi
    dec ecx
    jnz .count_newlines
    cmp edx,2
    jb fail
    cmp edx,256
    ja fail
    dec edx
    lea edx,[rdx+rdx*2+1]
    mov [r15+GRAMMAR_ROWS],edx
    mov rcx,rax
    lea rdi,[r15+RAW]
    mov eax,255
    repne scasb
    je fail
    mov rbx,[r15+RAW_LEN]
    call newfd
    mov r12d,eax
    mov [r15+HEADER],bx
    mov byte ptr [r15+HEADER+2],0xa6
    mov edi,r12d
    lea rsi,[r15+HEADER]
    mov edx,3
    call write_all
    mov edi,r12d
    lea rsi,[r15+RAW]
    mov rdx,rbx
    call write_all
    mov edi,r12d
    lea rsi,[rip+grammar_end_mark]
    mov edx,1
    call write_all
    lea rdi,[rip+grammar]
    mov esi,r12d
    call filter
    mov edi,eax
    lea rsi,[r15+LEX]
    mov edx,[r15+GRAMMAR_ROWS]
    inc edx
    call read_rewind
    cmp eax,[r15+GRAMMAR_ROWS]
    jne fail
    cmp byte ptr [r15+LEX+rax-1],0xa8
    jne fail
    mov byte ptr [r15+RAW+rbx],0xff
    call newfd
    mov r12d,eax
    mov edi,eax
    lea rsi,[r15+RAW]
    lea rdx,[rbx+1]
    call write_all
    lea rdi,[rip+lexer]
    mov esi,r12d
    call filter
    mov edi,eax
    lea rsi,[r15+LEX]
    imul edx,ebx,3
    add edx,4
    call read_rewind
    cmp rax,2
    jb fail
    mov [r15+LEX_LEN],rax
    cmp byte ptr [r15+LEX],0xa6
    jne fail
    cmp byte ptr [r15+LEX+rax-1],0xa8
    jne fail
    lea r14,[r15+LEX+rax]
    lea r13,[r15+LEX+1]

    mov edx,14
    call read_token
    cmp eax,14
    jne fail
    lea rsi,[r15+TOKEN]
    lea rdi,[rip+magic]
    mov ecx,14
    repe cmpsb
    jne fail
    mov edx,1
    call read_token
    cmp eax,1
    jne fail
    cmp byte ptr [r15+TOKEN],49
    jne fail
    mov edx,63
    call read_token
    lea rsi,[r15+TOKEN]
    lea rdi,[r15+ID]
    mov ecx,eax
    rep movsb
    mov edx,31
    call read_token
    lea rsi,[r15+TOKEN]
    lea rdi,[r15+ID+64]
    mov ecx,eax
    rep movsb
    mov edx,63
    call read_token
    cmp r13,r14
    jae fail
    cmp byte ptr [r13],0xb2
    jne fail
    inc r13
    lea rsi,[r15+ID]
    lea rdi,[rip+builtin_name]
    mov ecx,12
    repe cmpsb
    sete byte ptr [r15+BUILTIN]
    call signatures

    // The matched ABI syntax and signatures are fixed. Convert only
    // lexical transport to compact, NUL-terminated record views.
    call newfd
    mov r12d,eax
    mov edi,eax
    lea rsi,[r15+LEX]
    mov rdx,[r15+LEX_LEN]
    call write_all
    lea rdi,[rip+record_reader]
    mov esi,r12d
    call filter
    mov edi,eax
    lea rsi,[r15+LEX]
    mov rdx,[r15+LEX_LEN]
    inc rdx
    call read_rewind
    cmp rax,2
    jb fail
    cmp byte ptr [r15+LEX],0xc9
    jne fail
    cmp byte ptr [r15+LEX+rax-1],0xa8
    jne fail
    mov [r15+LEX_LEN],rax

    // ID is a separate fixed-size wire file; no raw manifest text is
    // interpreted by the C caller. Binding logic still verifies receipt.
    mov rdi,[r15+ID_FILE]
    mov esi,0x800c1
    mov edx,384
    mov eax,2
    syscall
    test rax,rax
    js fail
    mov r12,rax
    mov edi,eax
    lea rsi,[r15+ID]
    mov edx,96
    call write_all
    mov rdi,r12
    mov eax,3
    syscall
    test rax,rax
    jne fail

    mov dword ptr [r15+HEADER],0x34424143 # "CAB4"
    mov rax,[r15+RAW_LEN]
    mov [r15+HEADER+4],eax
    mov rax,[r15+LEX_LEN]
    mov [r15+HEADER+8],eax
    mov rax,[r15+SHAPE_LEN]
    mov [r15+HEADER+12],eax
    mov edi,1
    lea rsi,[r15+HEADER]
    mov edx,16
    call write_all
    mov edi,1
    lea rsi,[r15+RAW]
    mov rdx,[r15+RAW_LEN]
    call write_all
    mov edi,1
    lea rsi,[r15+LEX]
    mov rdx,[r15+LEX_LEN]
    call write_all
    mov edi,1
    lea rsi,[r15+SIGNATURES]
    mov rdx,[r15+SHAPE_LEN]
    call write_all
    xor edi,edi
    jmp exit_now

// A fixed record per actual method. The wire receiver consumes tags,
// never the original type names. It can reject an invalid receipt.
signatures:
    xor r12d,r12d
    lea rbp,[r15+SIGNATURES]
.sig_next:
    cmp r13,r14
    jae fail
    movzx eax,byte ptr [r13]
    cmp eax,0xa8
    je .sig_done
    cmp eax,0xb2
    jne .method
    inc r13
    jmp .sig_next
.method:
    cmp r12d,SIG_LIMIT
    jae fail
    // Symbol name remains in the lexer stream. Emit canonical identifiers
    // and the entire method contract in fixed-size rows.
    call skip_token
    call read_route
    mov [rbp],ax
    cmp eax,11
    setbe dl
    cmp dl,[r15+BUILTIN]
    jne fail
    call read_route
    mov [rbp+2],ax

    mov edx,191
    call read_token
    lea rsi,[r15+TOKEN]
    lea rdi,[rsi+rax]
    xor ebx,ebx
    cmp eax,1
    jne .arg_item
    cmp byte ptr [rsi],45
    je .result
.arg_item:
    cmp ebx,32
    jae fail
    mov r8,rsi
.find_delimiter:
    cmp r8,rdi
    je .type
    cmp byte ptr [r8],44
    je .type
    inc r8
    jmp .find_delimiter
.type:
    mov rdx,r8
    sub rdx,rsi
    call kind_id
    test al,al
    jz fail
    cmp al,2
    je fail
    mov [rbp+rbx+6],al
    inc ebx
    cmp r8,rdi
    je .result
    lea rsi,[r8+1]
    cmp rsi,rdi
    jae fail
    jmp .arg_item
.result:
    mov [rbp+4],bl
    mov edx,5
    call read_token
    mov edx,eax
    lea rsi,[r15+TOKEN]
    call kind_id
    mov [rbp+5],al
    cmp al,2
    jne .method_end
    cmp ebx,1
    jne fail
    cmp byte ptr [rbp+6],1
    jne fail
.method_end:
    cmp r13,r14
    jae fail
    cmp byte ptr [r13],0xb2
    jne fail
    inc r13
    inc r12d
    add rbp,SIG_WIDTH
    jmp .sig_next
.sig_done:
    inc r13
    cmp r13,r14
    jne fail
    test r12d,r12d
    jz fail
    mov byte ptr [rbp],0xa8
    imul eax,r12d,SIG_WIDTH
    inc eax
    mov [r15+SHAPE_LEN],rax
    ret

read_route:
    xor ecx,ecx
.route_next:
    cmp r13,r14
    jae fail
    movzx eax,byte ptr [r13]
    inc r13
    cmp al,0xb1
    je .route_end
    cmp al,0xb0
    jne fail
    cmp r13,r14
    jae fail
    movzx eax,byte ptr [r13]
    inc r13
    sub eax,48
    cmp eax,9
    ja fail
    imul ecx,ecx,10
    add ecx,eax
    cmp ecx,65535
    ja fail
    jmp .route_next
.route_end:
    mov eax,ecx
    test eax,eax
    jz fail
    ret

skip_token:
    xor ecx,ecx
.sk_next:
    cmp r13,r14
    jae fail
    movzx eax,byte ptr [r13]
    inc r13
    cmp al,0xb1
    je .sk_end
    cmp al,0xb0
    jne fail
    cmp r13,r14
    jae fail
    mov al,[r13]
    inc r13
    test al,al
    jz fail
    cmp al,0xff
    je fail
    inc ecx
    jmp .sk_next
.sk_end:
    test ecx,ecx
    jz fail
    ret

kind_id:
    cmp edx,2
    je .two
    cmp edx,3
    je .three
    cmp edx,4
    je .four
    cmp edx,5
    jne fail
    cmp dword ptr [rsi],0x65747962 # byte
    jne fail
    cmp byte ptr [rsi+4],115
    jne fail
    mov eax,1
    ret
.two:
    cmp word ptr [rsi],0x3875 # u8
    jne fail
    mov eax,3
    ret
.three:
    mov ecx,[rsi]
    and ecx,0xffffff
    mov eax,4
    cmp ecx,0x363175
    je .known
    mov eax,5
    cmp ecx,0x363169
    je .known
    jmp fail
.four:
    xor eax,eax
    cmp dword ptr [rsi],0x64696f76 # void
    je .known
    mov eax,2
    cmp dword ptr [rsi],0x656d6173 # same
    je .known
    mov eax,6
    cmp dword ptr [rsi],0x6c6f6f62 # bool
    jne fail
.known:
    ret

// Consume a nonempty B0/value...B1 token with a field-specific bound.
read_token:
    xor ecx,ecx
    lea rsi,[r15+TOKEN]
.t_next:
    cmp r13,r14
    jae fail
    movzx eax,byte ptr [r13]
    inc r13
    cmp al,0xb1
    je .t_end
    cmp al,0xb0
    jne fail
    cmp r13,r14
    jae fail
    cmp ecx,edx
    jae fail
    mov al,[r13]
    inc r13
    test al,al
    jz fail
    cmp al,0xff
    je fail
    mov [rsi+rcx],al
    inc ecx
    jmp .t_next
.t_end:
    test ecx,ecx
    jz fail
    mov eax,ecx
    ret
newfd:
    lea rdi,[rip+memname]
    mov esi,1
    mov eax,319
    syscall
    jmp safe_fd
// Keep anonymous/input descriptors above the standard streams even if
// the caller runs without stdin, as a sandboxed SDK build may do.
safe_fd:
    test rax,rax
    js fail
    cmp eax,3
    jae .safe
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
.safe:
    ret
open_regular:
    mov esi,0xa0800
    xor edx,edx
    mov eax,2
    syscall
    call safe_fd
    mov edi,eax
    lea rsi,[r15+STAT]
    mov eax,5
    syscall
    test rax,rax
    jne fail
    mov eax,[r15+STAT+24]
    and eax,0xf000
    cmp eax,0x8000
    jne fail
    ret
read_rewind:
    push rsi
    push rdx
    call rewind
    pop rdx
    pop rsi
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
rewind:
    xor esi,esi
    xor edx,edx
    mov eax,8
    syscall
    test rax,rax
    jne fail
    ret

// Spawn precisely one SDK relative compiler phase using fresh anonymous fd.
filter:
    mov [r15+IN],esi
    mov rdx,rdi
    mov rsi,[r15+ROOT]
    lea rdi,[r15+PATH]
    mov ecx,4032
.froot:
    lodsb
    test al,al
    jz .fextstart
    stosb
    dec ecx
    jz fail
    jmp .froot
.fextstart:
    mov rsi,rdx
.fext:
    lodsb
    stosb
    dec ecx
    jz fail
    test al,al
    jnz .fext
    lea rax,[r15+PATH]
    mov [r15+ARGV],rax
    mov edi,[r15+IN]
    call rewind
    call newfd
    mov [r15+OUT],eax
    mov eax,57
    syscall
    test rax,rax
    js fail
    jz .child
    mov [r15+PID],eax
.wait:
    mov edi,[r15+PID]
    lea rsi,[r15+STATUS]
    xor edx,edx
    xor r10d,r10d
    mov eax,61
    syscall
    cmp rax,-4
    je .wait
    cmp eax,[r15+PID]
    jne fail
    cmp dword ptr [r15+STATUS],0
    jne fail
    mov eax,[r15+OUT]
    ret
.child:
    mov edi,[r15+IN]
    xor esi,esi
    mov eax,33
    syscall
    test rax,rax
    jne .child_fail
    mov edi,[r15+OUT]
    mov esi,1
    mov eax,33
    syscall
    cmp rax,1
    jne .child_fail
    lea rdi,[r15+PATH]
    lea rsi,[r15+ARGV]
    lea rdx,[r15+ENV]
    mov eax,59
    syscall
.child_fail:
    mov edi,126
    jmp exit_now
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
exit_now:
    mov eax,60
    syscall
env_path: .asciz "PATH=/nonexistent"
memname: .asciz "cao-abi-envelope"
lexer: .asciz "/native-binding-lex"
magic: .ascii "CAO-NATIVE-ABI"
builtin_name: .asciz "cao-unified"
fail_msg: .ascii "cao-abi-envelope: invalid ABI source or lexical receipt\n"
fail_end:
usage_msg: .ascii "usage: cao-abi-envelope TOOLS_DIR ABI ID_OUTPUT > CABI\n"
usage_end:

grammar: .asciz "/abi-validate"
grammar_end_mark: .byte 0xa7

record_reader: .asciz "/../experimental/linux-x64/cao-record-reader"
