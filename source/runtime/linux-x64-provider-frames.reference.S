// SPDX-License-Identifier: MIT
// Reference only; a Cao emitter constructs the executable.
.intel_syntax noprefix
.text
.global _start
.equ STAT,256
.equ MODE,512
.equ OBJ,4096
.equ META,0x104000
.equ OUT,0x110000
.equ SLOT,1048576
.equ SECTION_LIMIT,256
.equ SECTION_FACT,52
.equ SYM_BYTES,24
.equ ROW_LIMIT,43690
_start:
    cld
    mov r12,rsp
    mov rax,[r12]
    cmp rax,3
    je .arg_ready
    cmp rax,4
    jne usage
.arg_ready:
    mov rbx,[r12+16]
    cmp byte ptr [rbx+1],0
    jne usage
    movzx ebx,byte ptr [rbx]
    cmp ebx,'h'
    je .header_arg
    cmp ebx,'s'
    je .table_arg
    cmp ebx,'y'
    je .table_arg
    cmp ebx,'r'
    jne usage
.table_arg:
    cmp rax,4
    jne usage
    jmp .allocate
.header_arg:
    cmp rax,3
    jne usage
.allocate:
    xor edi,edi
    mov esi,0x224000
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r15,rax
    mov [r15+MODE],bl
    mov rdi,[r12+24]
    call open_regular
    lea rsi,[r15+OBJ]
    mov edx,SLOT+1
    call read_bounded
    mov r13,rax
    cmp rax,64
    jb fail
    cmp rax,SLOT
    ja fail
    cmp byte ptr [r15+MODE],'h'
    jne .meta
    mov byte ptr [r15+OBJ+64],0xa5
    lea rsi,[r15+OBJ]
    mov edx,65
    jmp .flush
.meta:
    mov rdi,[r12+32]
    call open_regular
    lea rsi,[r15+META]
    mov edx,SECTION_FACT*SECTION_LIMIT+2
    call read_bounded
    cmp byte ptr [r15+MODE],'s'
    jne .section_facts
    cmp rax,7
    jne fail
    cmp byte ptr [r15+META+6],0xa8
    jne fail
    mov eax,[r15+META]
    and eax,0xffffff
    cmp eax,64
    jb fail
    cmp rax,r13
    ja fail
    movzx r8d,word ptr [r15+META+3]
    cmp r8d,4
    jb fail
    cmp r8d,SECTION_LIMIT
    ja fail
    movzx ecx,byte ptr [r15+META+5]
    test ecx,ecx
    jz fail
    cmp ecx,r8d
    jae fail
    mov edx,r8d
    shl edx,6
    add rdx,rax
    cmp rdx,r13
    ja fail
    lea rsi,[r15+OBJ+rax]
    lea rdi,[r15+OUT]
    mov r9d,64
    call append_rows
    jmp .table_done
.section_facts:
    cmp rax,4*SECTION_FACT+1
    jb fail
    cmp rax,SECTION_FACT*SECTION_LIMIT+1
    ja fail
    cmp byte ptr [r15+META+rax-1],0xa8
    jne fail
    dec eax
    xor edx,edx
    mov ecx,SECTION_FACT
    div ecx
    test edx,edx
    jnz fail
    mov r14d,eax
    xor ebp,ebp
    lea rbx,[r15+META]
    lea rdi,[r15+OUT]
.next_section:
    test r14d,r14d
    jz .done_sections
    cmp byte ptr [r15+MODE],'y'
    jne .relas
    cmp dword ptr [rbx],2
    jne .next_step
    test ebp,ebp
    jnz fail
    cmp qword ptr [rbx+12],64
    jb fail
    cmp qword ptr [rbx+20],48
    jb fail
    jmp .selected
.relas:
    cmp dword ptr [rbx],4
    jne .next_step
.selected:
    cmp qword ptr [rbx+44],SYM_BYTES
    jne fail
    mov r10,[rbx+12]
    cmp r10,r13
    ja fail
    mov rdx,r13
    sub rdx,r10
    cmp qword ptr [rbx+20],rdx
    ja fail
    mov eax,[rbx+20]
    xor edx,edx
    mov ecx,SYM_BYTES
    div ecx
    test edx,edx
    jnz fail
    add ebp,eax
    cmp ebp,ROW_LIMIT
    ja fail
    mov r8d,eax
    mov r9d,SYM_BYTES
    lea rsi,[r15+OBJ+r10]
    call append_rows
.next_step:
    add rbx,SECTION_FACT
    dec r14d
    jmp .next_section
.done_sections:
    cmp byte ptr [r15+MODE],'y'
    jne .table_done
    cmp ebp,2
    jb fail
.table_done:
    mov al,0xa6
    stosb
    lea rsi,[r15+OUT]
    mov rdx,rdi
    sub rdx,rsi
.flush:
    mov edi,1
    call write_all
    xor edi,edi
    jmp exit_now

append_rows:
    test r8d,r8d
    jz .rows_done
    mov al,0xa5
    stosb
    mov ecx,r9d
    rep movsb
    dec r8d
    jmp append_rows
.rows_done:
    ret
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

fail_msg: .ascii "cao-object-frames: invalid ELF fragment or metadata receipt\n"
fail_end:
usage_msg: .ascii "usage: cao-object-frames {h|s|y|r} OBJECT [DECODED_METADATA]\n"
usage_end:
