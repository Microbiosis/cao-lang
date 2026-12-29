// SPDX-License-Identifier: MIT
// Reviewable encoding for linux-x64-lower.cao; not a rebuild input.
.intel_syntax noprefix
.text
.global _start
.equ ROOT,0
.equ SRC,8
.equ CNT,16
.equ ENV,24
.equ ARGV,40
.equ IN,56
.equ OUT,60
.equ STATUS,64
.equ PID,68
.equ FD,72
.equ BIND,80
.equ LEN,88
.equ PLANFD,96
.equ MACHFD,100
.equ EXPECT,104
.equ ROWS,112
.equ PLANPTR,120
.equ MACHPTR,128
.equ HEADER,144
.equ STAT,256
.equ STACK,4096
.equ PATH,8192
.equ BUF,65536
.equ MAPSIZE,BUF+65536
.equ CHUNK,65536
.equ MAX_APP,0xffffffdf # u32 image extent minus 32-byte header
_start:
    cld
    mov r12,rsp
    cmp qword ptr [r12],4
    jne usage
    xor edi,edi
    mov esi,MAPSIZE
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
    mov rax,[r12+24]
    mov [r15+SRC],rax
    mov rax,[r12+32]
    mov [r15+CNT],rax
    lea rax,[rip+env_path]
    mov [r15+ENV],rax

    mov rdi,[r15+CNT]
    call open_regular
    lea rsi,[r15+BIND]
    mov edx,4
    call read_bounded
    cmp rax,3
    jne fail
    cmp byte ptr [r15+BIND+2],0xa3
    jne fail
    cmp word ptr [r15+BIND],512
    ja fail

    // Frame a regular source snapshot in constant-size chunks. No
    // source-length or primitive-expansion budget is imposed here.
    mov rdi,[r15+SRC]
    call open_regular
    mov r13d,edi
    mov rbx,[r15+STAT+48]
    test rbx,rbx
    js fail
    mov byte ptr [r15+HEADER],3
    mov ax,[r15+BIND]
    mov [r15+HEADER+1],ax
    call newfd
    mov [r15+FD],eax
    mov edi,eax
    lea rsi,[r15+HEADER]
    mov edx,3
    call write_all
.source_copy:
    test rbx,rbx
    jz .source_end
    mov edx,CHUNK
    cmp rbx,CHUNK
    cmovb edx,ebx
    mov edi,r13d
    lea rsi,[r15+BUF]
    xor eax,eax
    syscall
    cmp rax,-4
    je .source_copy
    test rax,rax
    jle fail
    sub rbx,rax
    mov r14,rax
    mov rcx,rax
    lea rdi,[r15+BUF]
    mov eax,255
    repne scasb
    je fail
    mov edi,[r15+FD]
    lea rsi,[r15+BUF]
    mov rdx,r14
    call write_all
    jmp .source_copy
.source_end:
    mov edi,r13d
    lea rsi,[r15+BUF]
    mov edx,1
    xor eax,eax
    syscall
    cmp rax,-4
    je .source_end
    test rax,rax
    jne fail
    mov edi,r13d
    mov eax,3
    syscall
    test rax,rax
    jne fail
    mov byte ptr [r15+HEADER],0xff
    mov edi,[r15+FD]
    lea rsi,[r15+HEADER]
    mov edx,1
    call write_all

    // Decode, fold and validate the binding-aware skeleton in one pure Cao stage.
    lea rdi,[rip+source_plan]
    mov esi,[r15+FD]
    call filter
    mov [r15+PLANFD],eax
    mov edi,[r15+PLANFD]
    call map_stage
    cmp rdx,2
    jb fail
    cmp byte ptr [rax],0xa4
    jne fail
    cmp byte ptr [rax+rdx-1],0xa7
    jne fail
    mov [r15+PLANPTR],rax
    mov [r15+LEN],rdx
    lea rax,[rdx-2]
    xor edx,edx
    mov ecx,5
    div rcx
    test edx,edx
    jnz fail
    mov [r15+ROWS],rax

    // Size and validate the zero-span skeleton before machine generation.
    // Keep counters full width; only actual target representation limits apply.
    mov rsi,[r15+PLANPTR]
    inc rsi
    mov rcx,[r15+ROWS]
    xor r10d,r10d
    xor r8d,r8d
    mov ebx,13
.pre_size:
    test rcx,rcx
    jz .pre_done
    movzx eax,byte ptr [rsi]
    cmp al,9
    je .pre_open
    cmp al,10
    je .pre_close
    cmp al,1
    jb fail
    cmp al,7
    ja fail
    cmp al,3
    je fail
    cmp al,7
    jne .ordinary
    cmp [rsi+1],r8d
    jne fail
    inc r8d
.ordinary:
    add rbx,25
    jmp .pre_advance
.pre_open:
    cmp dword ptr [rsi+1],0
    jne fail
    cmp r10d,120
    jae fail
    add rbx,21
    mov [r15+STACK+r10*8],rbx
    inc r10d
    jmp .pre_advance
.pre_close:
    cmp dword ptr [rsi+1],0
    jne fail
    test r10d,r10d
    jz fail
    dec r10d
    mov rax,rbx
    sub rax,[r15+STACK+r10*8]
    // The backwards JMP displacement is -(body+26), signed rel32.
    cmp rax,0x7fffffe6
    ja resource_fail
    add rbx,5
.pre_advance:
    mov eax,MAX_APP
    cmp rbx,rax
    ja resource_fail
    add rsi,5
    dec rcx
    jmp .pre_size
.pre_done:
    test r10d,r10d
    jnz fail
    movzx eax,word ptr [r15+BIND]
    cmp r8d,eax
    jne fail
    inc rbx
    mov [r15+EXPECT],rbx

    // Existing pure Cao machine stage emits zero-span branch templates.
    // Patch their signed rel32 displacements with actual checked offsets.
    lea rdi,[rip+machine]
    mov esi,[r15+PLANFD]
    call filter
    mov [r15+MACHFD],eax
    mov edi,eax
    call map_stage
    cmp rdx,[r15+EXPECT]
    jne fail
    cmp byte ptr [rax+rdx-1],0xa8
    jne fail
    mov [r15+MACHPTR],rax
    mov rsi,[r15+PLANPTR]
    inc rsi
    mov rcx,[r15+ROWS]
    mov rdi,rax
    add rdi,5
    xor r10d,r10d
.patch:
    test rcx,rcx
    jz .patch_done
    cmp byte ptr [rsi],9
    je .patch_open
    cmp byte ptr [rsi],10
    je .patch_close
    add rdi,25
    jmp .patch_advance
.patch_open:
    cmp word ptr [rdi+15],0x840f
    jne fail
    cmp dword ptr [rdi+17],5
    jne fail
    add rdi,21
    mov [r15+STACK+r10*8],rdi
    inc r10d
    jmp .patch_advance
.patch_close:
    cmp byte ptr [rdi],0xe9
    jne fail
    cmp dword ptr [rdi+1],-26
    jne fail
    dec r10d
    mov r8,[r15+STACK+r10*8]
    mov rax,rdi
    sub rax,r8
    lea edx,[rax+5]
    mov [r8-4],edx
    add eax,26
    neg eax
    mov [rdi+1],eax
    add rdi,5
.patch_advance:
    add rsi,5
    dec rcx
    jmp .patch
.patch_done:
    mov rax,[r15+MACHPTR]
    add rax,[r15+EXPECT]
    sub rax,9
    cmp rdi,rax
    jne fail
    mov edi,1
    mov rsi,[r15+MACHPTR]
    mov rdx,[r15+EXPECT]
    call write_all
    xor edi,edi
    jmp exit_now

// Map the actual anonymous stage extent, private writable for branch patching.
// rax=address, rdx=length. The child has exited; no writer remains.
map_stage:
    push rdi
    lea rsi,[r15+STAT]
    mov eax,5
    syscall
    test rax,rax
    jne fail
    mov rsi,[r15+STAT+48]
    test rsi,rsi
    jle fail
    pop r8
    push rsi
    xor edi,edi
    mov edx,3
    mov r10d,2
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae resource_fail
    pop rdx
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
    je .child_ok
    mov eax,[r15+STATUS]
    and eax,127
    cmp eax,25                  # SIGXFSZ
    je resource_fail
    jmp fail
.child_ok:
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
resource_fail:
    lea rsi,[rip+resource_msg]
    mov edx,resource_end-resource_msg
    mov edi,2
    mov eax,1
    syscall
    mov edi,1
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
memname: .asciz "cao-lower"
source_plan: .asciz "/native-source-plan"
machine: .asciz "/native-x64-app-code"
resource_msg: .ascii "cao-lower-x64: actual machine frame exceeds target representation or available resources\n"
resource_end:
fail_msg: .ascii "cao-lower-x64: incomplete or invalid lowering stage\n"
fail_end:
usage_msg: .ascii "usage: cao-lower-x64 TOOLS_DIR SOURCE BINDING_COUNT > MACHINE_FRAME\n"
usage_end:
