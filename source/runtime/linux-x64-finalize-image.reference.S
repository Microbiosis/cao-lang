// SPDX-License-Identifier: MIT
// Encoding reference; reconstruction uses linux-x64-finalize-image.cao.
.intel_syntax noprefix
.text
.global _start
.equ ENV,32
.equ ARGV,48
.equ STAT,256
.equ FDN,512
.equ DIGITS,560
.equ RAW,4096
.equ TABLE,0x12000
.equ RAWFD,640
.equ CHUNK,65536
.equ SLOT,1048576
.equ TABLE_MAX,110000
_start:
    cld
    mov r12,rsp
    cmp qword ptr [r12],5
    jne usage
    mov rax,[r12+16]
    cmp byte ptr [rax],'/'
    jne usage
    xor edi,edi
    mov esi,0x2e000
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r15,rax
    mov rdi,[r12+24]
    call open_regular
    mov [r15+RAWFD],edi
    mov r13,[r15+STAT+48]
    cmp r13,37
    jb fail
    lea rsi,[r15+RAW]
    mov edx,24
    call read_exact
    movabs rax,0x0031444c424f4143 # CAOBLD1 + NUL
    cmp [r15+RAW],rax
    jne fail
    mov eax,[r15+RAW+8]
    cmp eax,13
    jb fail
    mov ecx,[r15+RAW+12]
    cmp ecx,SLOT
    ja fail
    lea rax,[rax+rcx+24]
    cmp rax,r13
    jne fail
    movzx eax,word ptr [r15+RAW+20]
    test eax,eax
    jz fail
    cmp eax,512
    ja fail
    imul ebx,eax,202
    movzx eax,byte ptr [r15+RAW+22]
    test eax,eax
    jz fail
    cmp eax,32
    ja fail
    imul eax,108
    add ebx,eax
    mov rdi,[r12+32]
    call open_regular
    lea rsi,[r15+TABLE]
    mov edx,TABLE_MAX
    call read_bounded
    lea rcx,[rbx+1]
    cmp rax,rcx
    jne fail
    cmp byte ptr [r15+TABLE+rbx],0xa8
    jne fail
    mov byte ptr [r15+TABLE+rbx],0xa7
    // The member stays open over exec, but object bytes never become executable
    // until the trusted image publisher finishes its own validation.
    lea rdi,[rip+memname]
    xor esi,esi
    mov eax,319
    syscall
    test rax,rax
    js fail
    cmp eax,3
    jae .safe_memfd
    mov edi,eax
    xor esi,esi
    mov edx,3
    mov eax,72
    syscall
    test rax,rax
    js fail
    mov r8,rax
    mov eax,3
    syscall
    mov rax,r8
.safe_memfd:
    mov ebp,eax
    mov edi,eax
    lea rsi,[r15+RAW]
    mov edx,24
    call write_all
    sub r13,24
.copy_raw:
    test r13,r13
    jz .raw_eof
    mov r14d,CHUNK
    cmp r13,CHUNK
    cmovb r14d,r13d
    mov edi,[r15+RAWFD]
    lea rsi,[r15+RAW]
    mov edx,r14d
    call read_exact
    mov edi,ebp
    lea rsi,[r15+RAW]
    mov edx,r14d
    call write_all
    sub r13,r14
    jmp .copy_raw
.raw_eof:
    mov edi,[r15+RAWFD]
    lea rsi,[r15+RAW]
    mov edx,1
    xor eax,eax
    syscall
    cmp rax,-4
    je .raw_eof
    test rax,rax
    jne fail
    mov edi,ebp
    lea rsi,[r15+TABLE]
    lea rdx,[rbx+1]
    call write_all
    mov edi,ebp
    call rewind
    lea rdi,[r15+FDN]
    lea rsi,[rip+fd_prefix]
    mov ecx,14
    rep movsb
    lea rsi,[r15+DIGITS+12]
    mov eax,ebp
    mov r8d,10
.hex_loop:
    xor edx,edx
    div r8d
    add dl,48
    dec rsi
    mov [rsi],dl
    test eax,eax
    jnz .hex_loop
    lea rcx,[r15+DIGITS+12]
    sub rcx,rsi
    rep movsb
    mov byte ptr [rdi],0
    mov rax,[r12+16]
    mov [r15+ARGV],rax
    lea rax,[rip+emit]
    mov [r15+ARGV+8],rax
    lea rax,[r15+FDN]
    mov [r15+ARGV+16],rax
    mov rax,[r12+40]
    mov [r15+ARGV+24],rax
    lea rax,[rip+env_path]
    mov [r15+ENV],rax
    mov rdi,[r15+ARGV]
    lea rsi,[r15+ARGV]
    lea rdx,[r15+ENV]
    mov eax,59
    syscall
    jmp fail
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
read_exact:
    xor eax,eax
    syscall
    cmp rax,-4
    je read_exact
    test rax,rax
    jle fail
    add rsi,rax
    sub rdx,rax
    jnz read_exact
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
memname: .asciz "cao-image-parts"
fd_prefix: .ascii "/proc/self/fd/"
emit: .asciz "--emit-bound"
fail_msg: .ascii "cao-finalize-image: invalid image fragments or unavailable publisher\n"
fail_end:
usage_msg: .ascii "usage: cao-finalize-image ABS_PUBLISHER IMAGE_PREFIX ABI_TABLE OUTPUT\n"
usage_end:
