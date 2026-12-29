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
.equ SHA_STATE,704
.equ SHA_W,736
.equ SHA_WORK,992
.equ SHA_T1,1024
.equ SHA_T2,1028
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
    // SHA-256 length is a 64-bit bit count (not a u24 byte count).
    mov rax,rbx
    shr rax,61
    jnz fail
    lea rsi,[rip+sha_iv]
    lea rdi,[r15+SHA_STATE]
    mov ecx,8
    rep movsd
    mov rax,rbx
    shl rax,3
    bswap rax
    mov [r15+HEAD],rax
    // Compress each canonical padded block directly. No intermediate
    // bit-frame files or external SHA library/process is needed.
.full_block:
    cmp rbx,64
    jb .partial
    lea rsi,[r15+BUF+1]
    mov edx,64
    call read_exact_raw
    sub rbx,64
    call sha_block
    jmp .full_block
.partial:
    lea rdi,[r15+BUF+1]
    xor eax,eax
    mov ecx,8
    rep stosq
    test rbx,rbx
    jz .pad
    lea rsi,[r15+BUF+1]
    mov rdx,rbx
    call read_exact_raw
.pad:
    mov byte ptr [r15+BUF+1+rbx],0x80
    cmp rbx,56
    jb .bit_length
    call sha_block
    lea rdi,[r15+BUF+1]
    xor eax,eax
    mov ecx,8
    rep stosq
.bit_length:
    mov rax,[r15+HEAD]
    mov [r15+BUF+57],rax
    call sha_block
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
    test rax,rax
    jne fail
    xor ecx,ecx
.digest_word:
    mov eax,[r15+SHA_STATE+rcx*4]
    bswap eax
    mov [r15+HASH_RESULT+rcx*4],eax
    inc ecx
    cmp ecx,8
    jb .digest_word
    mov byte ptr [r15+HASH_RESULT+32],0xa6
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

// Read the remaining bytes of a single known-size file block.
read_exact_raw:
    mov edi,r13d
    xor eax,eax
    syscall
    cmp rax,-4
    je read_exact_raw
    test rax,rax
    jle fail
    add rsi,rax
    sub rdx,rax
    jnz read_exact_raw
    ret
// FIPS 180-4 SHA-256: W[0..63] schedule and eight 32-bit state
// words. All arithmetic wraps modulo 2^32, shifts are logical.
// Inputs BUF+1..64; preserves snapshot fd/length and driver base.
sha_block:
    xor r10d,r10d
.sha_parse:
    mov eax,[r15+BUF+1+r10*4]
    bswap eax
    mov [r15+SHA_W+r10*4],eax
    inc r10d
    cmp r10d,16
    jb .sha_parse
.sha_schedule:
    mov eax,[r15+SHA_W+r10*4-60]
    mov ecx,eax
    mov edx,eax
    ror eax,7
    ror ecx,18
    shr edx,3
    xor eax,ecx
    xor eax,edx
    add eax,[r15+SHA_W+r10*4-64]
    add eax,[r15+SHA_W+r10*4-28]
    mov esi,[r15+SHA_W+r10*4-8]
    mov ecx,esi
    mov edx,esi
    ror esi,17
    ror ecx,19
    shr edx,10
    xor esi,ecx
    xor esi,edx
    add eax,esi
    mov [r15+SHA_W+r10*4],eax
    inc r10d
    cmp r10d,64
    jb .sha_schedule
    lea rsi,[r15+SHA_STATE]
    lea rdi,[r15+SHA_WORK]
    mov ecx,8
    rep movsd
    lea r11,[rip+sha_k]
    xor r10d,r10d
.sha_round:
    // T1 = h + Sigma1(e) + Ch(e,f,g) + K[t] + W[t]
    mov eax,[r15+SHA_WORK+16]
    mov ecx,eax
    mov edx,eax
    ror eax,6
    ror ecx,11
    ror edx,25
    xor eax,ecx
    xor eax,edx
    mov ecx,[r15+SHA_WORK+16]
    mov edx,[r15+SHA_WORK+20]
    xor edx,[r15+SHA_WORK+24]
    and edx,ecx
    xor edx,[r15+SHA_WORK+24]
    add eax,edx
    add eax,[r15+SHA_WORK+28]
    add eax,[r11+r10*4]
    add eax,[r15+SHA_W+r10*4]
    mov [r15+SHA_T1],eax
    // T2 = Sigma0(a) + Maj(a,b,c)
    mov eax,[r15+SHA_WORK]
    mov ecx,eax
    mov edx,eax
    ror eax,2
    ror ecx,13
    ror edx,22
    xor eax,ecx
    xor eax,edx
    mov ecx,[r15+SHA_WORK]
    mov edx,[r15+SHA_WORK+4]
    mov esi,ecx
    and esi,edx
    xor ecx,edx
    and ecx,[r15+SHA_WORK+8]
    xor ecx,esi
    add eax,ecx
    mov [r15+SHA_T2],eax
    mov eax,[r15+SHA_WORK+24]
    mov [r15+SHA_WORK+28],eax
    mov eax,[r15+SHA_WORK+20]
    mov [r15+SHA_WORK+24],eax
    mov eax,[r15+SHA_WORK+16]
    mov [r15+SHA_WORK+20],eax
    mov eax,[r15+SHA_WORK+12]
    add eax,[r15+SHA_T1]
    mov [r15+SHA_WORK+16],eax
    mov eax,[r15+SHA_WORK+8]
    mov [r15+SHA_WORK+12],eax
    mov eax,[r15+SHA_WORK+4]
    mov [r15+SHA_WORK+8],eax
    mov eax,[r15+SHA_WORK]
    mov [r15+SHA_WORK+4],eax
    mov eax,[r15+SHA_T1]
    add eax,[r15+SHA_T2]
    mov [r15+SHA_WORK],eax
    inc r10d
    cmp r10d,64
    jb .sha_round
    xor ecx,ecx
.sha_accumulate:
    mov eax,[r15+SHA_WORK+rcx*4]
    add [r15+SHA_STATE+rcx*4],eax
    inc ecx
    cmp ecx,8
    jb .sha_accumulate
    ret
.balign 4
sha_iv:
    .long 0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a
    .long 0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19
sha_k:
    .long 0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5
    .long 0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5
    .long 0xd807aa98,0x12835b01,0x243185be,0x550c7dc3
    .long 0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174
    .long 0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc
    .long 0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da
    .long 0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7
    .long 0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967
    .long 0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13
    .long 0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85
    .long 0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3
    .long 0xd192e819,0xd6990624,0xf40e3585,0x106aa070
    .long 0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5
    .long 0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3
    .long 0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208
    .long 0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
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
