// SPDX-License-Identifier: MIT
// Instruction-level development reference; build/replay uses the Cao emitter.
.intel_syntax noprefix
.equ LIMIT, 2177
.text
.globl _start
_start:
    lea r12,[rip+frame]
    xor ebx,ebx
.read:
    xor eax,eax
    xor edi,edi
    lea rsi,[r12+rbx]
    mov edx,LIMIT
    sub edx,ebx
    jz bad
    syscall
    cmp rax,-4
    je .read
    test rax,rax
    js bad
    jz .parse
    add ebx,eax
    jmp .read
.parse:
    cmp ebx,10
    jb bad
    cmp dword ptr [r12],0x31504443
    jne bad
    movzx r13d, byte ptr [r12+4]
    movzx r14d, byte ptr [r12+5]
    lea eax,[r13-1]
    cmp eax,15
    ja bad
    lea eax,[r14-1]
    cmp eax,31
    ja bad
    lea r15d,[4*r13+3]
    mov eax,r15d
    imul eax,r14d
    add eax,10
    cmp eax,ebx
    jne bad
    mov ecx,r13d
    mov eax,1
    shl eax,cl
    dec eax
    mov dword ptr [rip+valid_slots],eax
    movzx ecx,word ptr [r12+6]
    test ecx,ecx
    jz bad
    not eax
    test eax,ecx
    jnz bad
    movzx ecx,word ptr [r12+8]
    test eax,ecx
    jnz bad
    lea rbp,[rip+slot_masks]
    lea rsi,[r12+10]
    xor ecx,ecx
.slots:
    movzx eax,byte ptr [rsi]
    cmp eax,r13d
    jae bad
    bts dword ptr [rbp+rax*4],ecx
    add rsi,r15
    inc ecx
    cmp ecx,r14d
    jb .slots
    lea rsi,[r12+10]
    xor ebx,ebx
.rows:
    movzx r8d, word ptr [rsi+1]
    mov eax,dword ptr [rip+valid_slots]
    not eax
    test eax,r8d
    jnz bad
    xor ecx,ecx
.cells:
    mov eax,[rsi+rcx*4+3]
    bt r8d,ecx
    jc .required
    test eax,eax
    jnz bad
    jmp .next_cell
.required:
    // A zero mask is valid: this candidate is unsatisfiable.
    mov edx,[rbp+rcx*4]
    not edx
    test eax,edx
    jnz bad
.next_cell:
    inc ecx
    cmp ecx,r13d
    jb .cells
    add rsi,r15
    inc ebx
    cmp ebx,r14d
    jb .rows
    lea rbx,[rip+selection]
    pcmpeqb xmm0,xmm0
    movdqu [rbx],xmm0
    call search
    test eax,eax
    jz unsat
    mov byte ptr [rbx-1],0xa7
    mov edi,1
    lea rsi,[rbx-1]
    lea edx,[r13+1]
.write:
    mov eax,1
    syscall
    cmp rax,-4
    je .write
    test rax,rax
    jle bad
    add rsi,rax
    sub rdx,rax
    jnz .write
    xor edi,edi
    jmp exit
bad: mov edi,1
    jmp exit
unsat: mov edi,2
    jmp exit
budget: mov edi,3
exit: mov eax,60
    syscall

// Recursive search, depth <=16; each invocation derives requirements afresh.
search:
    sub dword ptr [rip+steps],1
    jz budget
    sub rsp,128
    movdqu xmm0,[rbp]
    movdqu xmm1,[rbp+16]
    movdqu xmm2,[rbp+32]
    movdqu xmm3,[rbp+48]
    movdqu [rsp],xmm0
    movdqu [rsp+16],xmm1
    movdqu [rsp+32],xmm2
    movdqu [rsp+48],xmm3
    movzx r8d,word ptr [r12+6]
    xor ecx,ecx
    xor r9d,r9d
.selected:
    movzx eax,byte ptr [rbx+rcx]
    cmp eax,255
    je .next_selected
    bts r9d,ecx
    imul eax,r15d
    lea rsi,[r12+rax+10]
    movzx r10d,word ptr [rsi+1]
    or r8d,r10d
    mov [rsp+64+rcx*4],r10d
    test r10d,r10d
    jz .next_selected
.requirements:
    bsf edx,r10d
    btr r10d,edx
    mov eax,[rsi+rdx*4+3]
    and [rsp+rdx*4],eax
    test r10d,r10d
    jnz .requirements
.next_selected:
    inc ecx
    cmp ecx,r13d
    jb .selected
    mov r10d,r8d
    xor edi,edi
    // Verify every active slot, collect the first unassigned slot.
.check:
    test r10d,r10d
    jz .choose
    bsf ecx,r10d
    btr r10d,ecx
    mov edx,[rsp+rcx*4]
    test edx,edx
    jz .no
    movzx eax,byte ptr [rbx+rcx]
    cmp eax,255
    je .unassigned
    bt edx,eax
    jnc .no
    jmp .check
.unassigned:
    test edi,edi
    jnz .check
    mov r11d,ecx
    mov edi,edx
    jmp .check
.choose:
    test edi,edi
    jz .acyclic
    mov [rsp+64],r11d
    mov [rsp+68],edi
.another:
    mov edi,[rsp+68]
    test edi,edi
    jz .none_left
    bsf eax,edi
    btr edi,eax
    mov [rsp+68],edi
    mov ecx,[rsp+64]
    mov [rbx+rcx],al
    call search
    test eax,eax
    jnz .done
    jmp .another
.none_left:
    mov ecx,[rsp+64]
    mov byte ptr [rbx+rcx],255
.no:
    xor eax,eax
    jmp .done
.acyclic:
    movzx eax,word ptr [r12+8]
    not r8d
    test eax,r8d
    jnz .no
    // Remove dependency-free slots until all selected slots are removed.
    // A full sweep with no progress means the selected graph contains a cycle.
.sweep:
    mov r10d,r9d
    test r10d,r10d
    jz .yes
    mov r8d,r9d
.leaf:
    bsf ecx,r10d
    btr r10d,ecx
    test [rsp+64+rcx*4],r9d
    jnz .next_leaf
    btr r9d,ecx
.next_leaf:
    test r10d,r10d
    jnz .leaf
    cmp r8d,r9d
    je .no
    jmp .sweep
.yes:
    mov eax,1
.done:
    add rsp,128
    ret

.data
steps: .long 100001
.bss
.p2align 4
slot_masks: .skip 64
valid_slots: .skip 4
receipt: .skip 1
selection: .skip 16
frame: .skip LIMIT
.section .note.GNU-stack,"",@progbits
