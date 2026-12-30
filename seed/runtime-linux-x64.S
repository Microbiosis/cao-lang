.intel_syntax noprefix
.text
# The RX ELF image maps this section at 0x10100; guest code starts at 0x11600.
# r12=guest data pointer, r13=base, r14=length, r15=jump table, rbx=guest code base.
entry:
 xor ebp,ebp
 call files
 mov r14d,65536
 mov rsi,r14
 call alloc
 mov r13,rax
 lea r12,[rax+32768]
 jmp prepare_loops
alloc:
 xor edi,edi
 mov edx,3
 mov r10d,34
 mov r8,-1
 xor r9d,r9d
 mov eax,9
 syscall
 test rax,rax
 js error
 ret
error:
 jmp failure
.org 0x100
check:
 cmp r12,r13
 jb grow_left
 lea rax,[r13+r14]
 cmp r12,rax
 jae grow_right
 ret
grow_left:
 mov rdx,r14
 jmp grow
grow_right:
 xor edx,edx
grow:
 push rdx
 mov rsi,r14
 shl rsi,1
 jc error
 call alloc
 pop rdx
 push rax
 push rdx
 lea rdi,[rax+rdx]
 mov rsi,r13
 mov rcx,r14
 shr rcx,3
 cld
 rep movsq
 mov rdi,r13
 mov rsi,r14
 mov eax,11
 syscall
 pop rdx
 pop rax
 sub r12,r13
 add r12,rdx
 add r12,rax
 mov r13,rax
 shl r14,1
 ret
.org 0x200
input:
 jmp buf_input
.org 0x280
output:
 jmp buf_output
.org 0x300
decimal:
 call flush
 sub rsp,16
 lea r8,[rsp+15]
 mov byte ptr [r8],10
 movzx eax,byte ptr [r12]
 mov r9d,10
1:
 xor edx,edx
 div r9d
 add dl,48
 dec r8
 mov [r8],dl
 test eax,eax
 jne 1b
 lea rdx,[rsp+16]
 sub rdx,r8
 mov rsi,r8
 mov edi,[rbp+8]
 mov eax,1
 syscall
 add rsp,16
 cmp rax,rdx
 jne error
 ret
.org 0x380
open:
 cmp byte ptr [r12],0
 jne stay
 jmp jump
.org 0x3c0
close:
 cmp byte ptr [r12],0
 je stay
jump:
 pop rax
 sub rax,7
 sub rax,rbx
 shr rax,1
 jmp [r15+rax]
stay:
 ret
.org 0x440
prepare_loops:
 mov esi,262144
 call alloc
 mov r15,rax
 lea rbx,[rip+code_start]
 mov r9,rbx
 lea r8,[rbx+524288]
 mov r10,rsp
1:
 cmp r9,r8
 jae error
 mov eax,[r9]
 cmp eax,0x010700b8
 je 4f
 cmp eax,0x010480b8
 jne 2f
 push r9
 jmp 3f
2:
 cmp eax,0x0104c0b8
 jne 3f
 cmp rsp,r10
 je error
 pop rdi
 mov rdx,rdi
 sub rdx,rbx
 shr rdx,1
 lea rsi,[r9+16]
 mov [r15+rdx],rsi
 mov rdx,r9
 sub rdx,rbx
 shr rdx,1
 lea rsi,[rdi+16]
 mov [r15+rdx],rsi
3:
 add r9,16
 jmp 1b
4:
 cmp rsp,r10
 jne error
 jmp code_start
.org 0x600
exit_ok:
 cmp qword ptr [rbp+16],0
 je 1f
 cmp qword ptr [rbp+24],529920
 jne failure
 call flush
1:
 xor edi,edi
 mov eax,60
 syscall
 ud2
.org 0x640
exit_bad:
 jmp failure
.org 0x680
files:
 mov esi,12288
 call alloc
 mov rbp,rax
 mov dword ptr [rbp+8],1
 mov rcx,[rsp+8]
 cmp rcx,1
 je 3f
 lea rbx,[rsp+24]
 mov r15d,2
 cmp rcx,3
 je 2f
 cmp rcx,4
 jne failure
 mov r8,[rbx]
 lea r9,[rip+win64]
 call same
 mov r15d,1
 test eax,eax
 jne 1f
 lea r9,[rip+x64]
 call same
 mov r15d,2
 test eax,eax
 jne 1f
 lea r9,[rip+arm64]
 call same
 mov r15d,3
 test eax,eax
 jne 1f
 lea r9,[rip+rv64]
 call same
 mov r15d,4
 test eax,eax
 je failure
1:
 add rbx,8
2:
 mov rsi,[rbx]
 mov edi,-100
 xor edx,edx
 xor r10d,r10d
 mov eax,257
 syscall
 test rax,rax
 js failure
 mov [rbp],eax
 mov rsi,[rbx+8]
 mov edi,-100
 mov edx,193
 mov r10d,0x1ed
 mov eax,257
 syscall
 test rax,rax
 js failure
 mov [rbp+8],eax
 mov rax,[rbx+8]
 mov [rbp+16],rax
 mov [rbp+32],r15b
3:
 ret
same:
 xor ecx,ecx
1:
 mov al,[r8+rcx]
 cmp al,[r9+rcx]
 jne 2f
 inc rcx
 test al,al
 jne 1b
 mov eax,1
 ret
2:
 xor eax,eax
 ret
failure:
 test rbp,rbp
 je 1f
 mov rsi,[rbp+16]
 test rsi,rsi
 je 1f
 mov edi,-100
 xor edx,edx
 mov eax,263
 syscall
1:
 mov edi,2
 lea rsi,[rip+hint]
 mov edx,hint_end-hint
 mov eax,1
 syscall
 mov edi,2
 mov eax,60
 syscall
 ud2
win64: .asciz "win64"
x64: .asciz "linux-x64"
arm64: .asciz "linux-arm64"
rv64: .asciz "linux-riscv64"
hint: .ascii "usage: cao [win64|linux-x64|linux-arm64|linux-riscv64] source.cao new-output\n"
hint_end:
# Only compiler file mode is buffered. Raw stdin/stdout retain the old
# single-byte behavior and cannot wait for a full buffer on interactive I/O.
.org 0x1000
buf_input:
 mov al,[rbp+32]
 test al,al
 je 1f
 mov byte ptr [rbp+32],0
 mov [r12],al
 ret
1:
 cmp qword ptr [rbp+16],0
 jne 2f
 mov edi,[rbp]
 mov rsi,r12
 mov edx,1
 xor eax,eax
 syscall
 ret
2:
 mov ecx,[rbp+40]
 cmp ecx,[rbp+44]
 jb 3f
 mov edi,[rbp]
 lea rsi,[rbp+4096]
 mov edx,4096
 xor eax,eax
 syscall
 test rax,rax
 js error
 je 4f
 mov [rbp+44],eax
 xor ecx,ecx
3:
 mov al,[rbp+rcx+4096]
 test al,al
 je error
 mov [r12],al
 inc ecx
 mov [rbp+40],ecx
4:
 ret
buf_output:
 cmp qword ptr [rbp+16],0
 jne 1f
 mov edi,[rbp+8]
 mov rsi,r12
 mov edx,1
 mov eax,1
 syscall
 cmp eax,1
 jne error
 inc qword ptr [rbp+24]
 ret
1:
 mov ecx,[rbp+48]
 mov al,[r12]
 mov [rbp+rcx+8192],al
 inc ecx
 mov [rbp+48],ecx
 inc qword ptr [rbp+24]
 cmp ecx,4096
 je flush
 ret
flush:
 mov edx,[rbp+48]
 test edx,edx
 je 1f
 mov edi,[rbp+8]
 lea rsi,[rbp+8192]
 mov eax,1
 syscall
 cmp rax,rdx
 jne error
 mov dword ptr [rbp+48],0
1:
 ret
.org 0x1500
code_start:
