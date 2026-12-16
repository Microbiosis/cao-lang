// SPDX-License-Identifier: MIT
// Optional instruction reference. Rebuild uses linux-x64-sha-driver.cao.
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
.equ LOCKPATH,104
.equ IDPATH,112
.equ IDMODE,120
.equ WRITELOCK,124
.equ DIGESTPATH,128
.equ STAT,256
.equ HEAD,512
.equ TAIL,520
.equ HASH_RESULT,640
.equ LOCKLINE,2048
.equ IDENTITY,2336
.equ EXPECTED,2496
.equ COMPARE,2816
.equ PATH,8192
.equ BUF,16384
.equ CAP,4096
_start:
    cld
    mov r12,rsp
    cmp qword ptr [r12],3
    je .args
    cmp qword ptr [r12],5
    je .args
    cmp qword ptr [r12],6
    jne usage
.args:
    xor edi,edi
    mov esi,24576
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
    cmp qword ptr [r12],3
    je .normal
    mov rax,[r12+40]
    mov [r15+IDPATH],rax
    mov rax,[r12+32]
    lea rsi,[rip+emit_option]
    mov rdi,rax
    cmp qword ptr [r12],6
    jne .emit_scan
    lea rsi,[rip+emit_object_option]
    mov rdx,[r12+48]
    mov [r15+DIGESTPATH],rdx
.emit_scan:
    lodsb
    cmp al,[rdi]
    jne .verify_arg
    inc rdi
    test al,al
    jnz .emit_scan
    mov byte ptr [r15+WRITELOCK],1
    jmp .normal
.verify_arg:
    cmp qword ptr [r12],5
    jne usage
    mov rax,[r12+32]
    mov [r15+LOCKPATH],rax
.normal:
    lea rax,[rip+env_path]
    mov [r15+ENV],rax
    mov rdi,[r12+24]
    cmp word ptr [rdi],0x002d   # explicit stdin snapshot mode
    jne .path
    cmp qword ptr [r12],3
    jne usage
    xor edi,edi
    call check_regular
    jmp .input
.path:
    call open_regular
.input:
    mov r13d,edi
    mov rbx,[r15+STAT+48]
    cmp rbx,0xffffff
    ja fail
    lea r14,[rbx+72]
    shr r14,6
    // Exact snapshot contents become [u24 length][data][A5].
    call newfd
    mov r12d,eax
    mov [r15+HEAD],ebx
    mov edi,r12d
    lea rsi,[r15+HEAD]
    mov edx,3
    call write_all
.copy:
    test rbx,rbx
    jz .raw_done
    mov edx,CAP
    cmp rbx,CAP
    cmovb edx,ebx
    mov edi,r13d
    lea rsi,[r15+BUF]
    xor eax,eax
    syscall
    cmp rax,-4
    je .copy
    test rax,rax
    jle fail
    sub rbx,rax
    mov rdx,rax
    mov edi,r12d
    lea rsi,[r15+BUF]
    call write_all
    jmp .copy
.raw_done:
    mov edi,r13d
    lea rsi,[r15+TAIL]
    mov edx,1
    xor eax,eax
    syscall
    cmp rax,-4
    je .raw_done
    test rax,rax
    jne fail
    mov edi,r13d
    mov eax,3
    syscall
    mov byte ptr [r15+TAIL],0xa5
    mov edi,r12d
    lea rsi,[r15+TAIL]
    mov edx,1
    call write_all

    lea rdi,[rip+pad]
    mov esi,r12d
    call filter
    mov edi,eax
    imul rsi,r14,65
    add rsi,2
    mov edx,0xe0
    mov ecx,0xa3
    call check_frame

    lea rdi,[rip+words]
    mov esi,[r15+OUT]
    call filter
    mov edi,eax
    imul rsi,r14,513
    add rsi,2
    mov edx,0xe0
    mov ecx,0xa3
    call check_frame

    lea rdi,[rip+compress]
    mov esi,[r15+OUT]
    call filter
    mov edi,eax
    mov esi,257
    mov edx,0xa6
    mov ecx,-1
    call check_frame

    lea rdi,[rip+digest]
    mov esi,[r15+OUT]
    call filter
    mov edi,eax
    lea rsi,[r15+BUF]
    mov edx,34
    call read_rewind
    cmp rax,33
    jne fail
    cmp byte ptr [r15+BUF+32],0xa6
    jne fail
    lea rsi,[r15+BUF]
    lea rdi,[r15+HASH_RESULT]
    mov ecx,33
    rep movsb
    cmp byte ptr [r15+WRITELOCK],1
    je write_lock
    cmp qword ptr [r15+LOCKPATH],0
    je .verified
    call check_lock
.verified:
    mov edi,1
    lea rsi,[r15+HASH_RESULT]
    mov edx,33
    call write_all
    xor edi,edi
    jmp exit_now

// The textual lock is an exact record, not a C string or a shell
// fragment. IDs are the binary lexical package/version receipt.
read_identity:
    mov rdi,[r15+IDPATH]
    cmp word ptr [rdi],0x002d
    je .identity_done
    call open_regular
    lea rsi,[r15+IDENTITY]
    mov edx,129
    call read_bounded
    cmp rax,96
    je .id_abi
    cmp rax,128
    jne fail
    mov byte ptr [r15+IDMODE],2
    ret
.id_abi:
    mov byte ptr [r15+IDMODE],1
.identity_done:
    ret
check_lock:
    call read_identity
    mov rdi,[r15+LOCKPATH]
    call open_regular
    mov r12,[r15+STAT+48]
    test r12,r12
    jz fail
    mov rbx,256
    cmp r12,rbx
    cmovb rbx,r12
    lea rsi,[r15+LOCKLINE]
    mov rdx,rbx
.next_read:
    xor eax,eax
    syscall
    cmp rax,-4
    je .next_read
    test rax,rax
    jle fail
    add rsi,rax
    sub rdx,rax
    jnz .next_read
    mov eax,3
    syscall
    lea rdi,[r15+LOCKLINE]
    mov rcx,rbx
    mov eax,10
    repne scasb
    jne fail
    mov rbp,rbx
    sub rbp,rcx
    cmp rbp,2
    jb fail
    cmp rbp,256
    jae fail
    cmp byte ptr [r15+IDMODE],0
    jne .abi_expected

    cmp rbp,19
    jb fail
    lea rdi,[r15+EXPECTED]
    lea rsi,[rip+source_prefix]
    mov ecx,15
    rep movsb
    mov al,[r15+LOCKLINE+15]
    call sep
    mov al,49
    stosb
    mov al,[r15+LOCKLINE+17]
    call sep
    jmp .add_hash
.abi_expected:
    cmp rbp,r12
    jne fail
    cmp byte ptr [r15+IDMODE],2
    je .object_frame
    lea rdi,[r15+EXPECTED]
    lea rsi,[rip+abi_prefix]
    mov ecx,18
    rep movsb
    lea rsi,[r15+IDENTITY]
    mov ecx,64
    call identity_field
    lea rsi,[r15+IDENTITY+64]
    mov ecx,32
    call identity_field
.add_hash:
    lea rsi,[r15+HASH_RESULT]
    lea rdx,[rip+hex_chars]
    mov ecx,32
.digit:
    movzx eax,byte ptr [rsi]
    inc rsi
    mov r8d,eax
    shr eax,4
    and r8d,15
    mov al,[rdx+rax]
    stosb
    mov al,[rdx+r8]
    stosb
    loop .digit
    cmp byte ptr [r15+LOCKLINE+rbp-2],13
    jne .line_end
    mov al,13
    stosb
.line_end:
    mov al,10
    stosb
    lea rsi,[r15+EXPECTED]
    sub rdi,rsi
    cmp rdi,rbp
    jne fail
    lea rdi,[r15+COMPARE]
    mov al,0xb7
    stosb
    mov eax,ebp
    stosb
    mov ecx,ebp
    lea rdx,[r15+LOCKLINE]
.interleave:
    lodsb
    stosb
    mov al,[rdx]
    inc rdx
    stosb
    loop .interleave
    mov al,0xa7
    stosb
    lea rbx,[rbp+rbp+3]
    lea r13,[rip+lock_compare]
    jmp .lock_verify
.object_frame:
    lea rdi,[r15+COMPARE]
    mov eax,ebp
    stosb
    lea rsi,[r15+IDENTITY]
    mov ecx,128
    rep movsb
    lea rsi,[r15+HASH_RESULT]
    mov ecx,32
    rep movsb
    mov al,0xa6
    stosb
    lea rsi,[r15+LOCKLINE]
    mov ecx,ebp
    rep movsb
    mov al,0xa7
    stosb
    lea rbx,[rbp+163]
    lea r13,[rip+object_verify]
.lock_verify:
    call newfd
    mov r12d,eax
    mov edi,eax
    lea rsi,[r15+COMPARE]
    mov rdx,rbx
    call write_all
    mov rdi,r13
    mov esi,r12d
    call filter
    mov edi,eax
    lea rsi,[r15+TAIL]
    mov edx,2
    call read_rewind
    cmp rax,1
    jne fail
    cmp byte ptr [r15+TAIL],0xa8
    jne fail
    ret
// Serialize canonical metadata from the exact input digest and a fixed
// identity receipt. The ABI envelope emits the 96-byte package/version
// receipt. Appending its binary ABI digest selects static-object locking.
write_lock:
    call read_identity
    cmp qword ptr [r15+DIGESTPATH],0
    je .write_identity_ready
    cmp byte ptr [r15+IDMODE],1
    jne fail
    mov rdi,[r15+DIGESTPATH]
    call open_regular
    lea rsi,[r15+IDENTITY+96]
    mov edx,34
    call read_bounded
    cmp rax,33
    jne fail
    cmp byte ptr [r15+IDENTITY+128],0xa6
    jne fail
    mov byte ptr [r15+IDMODE],2
.write_identity_ready:
    lea rdi,[r15+EXPECTED]
    cmp byte ptr [r15+IDMODE],0
    jne .write_package
    lea rsi,[rip+source_emit_prefix]
    mov ecx,18
    rep movsb
    jmp .write_digest
.write_package:
    lea rsi,[rip+abi_prefix]
    mov ecx,18
    cmp byte ptr [r15+IDMODE],1
    je .write_prefix
    lea rsi,[rip+object_prefix]
    mov ecx,20
.write_prefix:
    rep movsb
    lea rsi,[r15+IDENTITY]
    mov ecx,64
    call write_id_field
    lea rsi,[r15+IDENTITY+64]
    mov ecx,32
    call write_id_field
    cmp byte ptr [r15+IDMODE],2
    jne .write_digest
    lea rsi,[r15+IDENTITY+96]
    call encode_digest
    mov al,9
    stosb
.write_digest:
    lea rsi,[r15+HASH_RESULT]
    call encode_digest
    mov al,10
    stosb
    lea rsi,[r15+EXPECTED]
    mov rdx,rdi
    sub rdx,rsi
    mov edi,1
    call write_all
    xor edi,edi
    jmp exit_now
write_id_field:
    mov r9d,ecx
    call identity_field
    test ecx,ecx
    jz .id_padding_done
    dec ecx
    jz .id_padding_done
.id_padding:
    lodsb
    test al,al
    jnz fail
    loop .id_padding
.id_padding_done:
    ret
encode_digest:
    lea rdx,[rip+hex_chars]
    mov ecx,32
.hex_digit:
    movzx eax,byte ptr [rsi]
    inc rsi
    mov r8d,eax
    shr eax,4
    and r8d,15
    mov al,[rdx+rax]
    stosb
    mov al,[rdx+r8]
    stosb
    loop .hex_digit
    ret
sep:
    cmp al,9
    je .sep_pass
    cmp al,32
    jne fail
.sep_pass:
    stosb
    ret
identity_field:
    mov r9d,ecx
.id_next:
    lodsb
    test al,al
    jz .field_done
    cmp al,0x21
    jb fail
    cmp al,0x7e
    ja fail
    stosb
    loop .id_next
    mov al,9
    stosb
    ret
.field_done:
    cmp ecx,r9d
    je fail
    mov al,9
    stosb
    ret

// Independently verify exact record stream length and boundary markers.
// Trusted Cao stages establish semantics; never trust a success byte alone.
check_frame:
    mov r8,rsi
    mov r9d,edx
    mov r10d,ecx
    lea rsi,[r15+STAT]
    mov eax,5
    syscall
    test rax,rax
    jne fail
    cmp [r15+STAT+48],r8
    jne fail
    cmp r10d,-1
    je .last
    lea rsi,[r15+TAIL]
    mov edx,1
    push r10
    xor r10d,r10d
    mov eax,17
    syscall
    pop rcx
    cmp rax,1
    jne fail
    cmp [r15+TAIL],cl
    jne fail
.last:
    lea rsi,[r15+TAIL]
    mov edx,1
    lea r10,[r8-1]
    mov eax,17
    syscall
    cmp rax,1
    jne fail
    cmp [r15+TAIL],r9b
    jne fail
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
check_regular:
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
memname: .asciz "cao-sha-driver"
pad: .asciz "/sha256-framepad-u24"
words: .asciz "/sha256-wordframe"
compress: .asciz "/sha256-block-driver-matrix"
digest: .asciz "/sha256-digestbytes"
lock_compare: .asciz "/native-lock-compare"
object_verify: .asciz "/static-object-lock-verify"
emit_option: .asciz "--emit-lock"
emit_object_option: .asciz "--emit-object-lock"
source_emit_prefix: .ascii "CAO-SOURCE-BIND 1 "
object_prefix: .ascii "CAO-STATIC-OBJECT\t1\t"
source_prefix: .ascii "CAO-SOURCE-BIND"
abi_prefix: .ascii "CAO-NATIVE-LOCK\t1\t"
hex_chars: .ascii "0123456789abcdef"
fail_msg: .ascii "cao-sha256: invalid file or incomplete digest stage\n"
fail_end:
usage_msg: .ascii "usage: cao-sha256 TOOLS_DIR INPUT [LOCK IDENTITY_OR_DASH] | TOOLS_DIR INPUT --emit-lock IDENTITY_OR_DASH | TOOLS_DIR OBJECT --emit-object-lock IDENTITY ABI_DIGEST | TOOLS_DIR - > DIGEST_AND_A6\n"
usage_end:
