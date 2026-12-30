.intel_syntax noprefix
.text
.set GETSTD, 0x401080
.set READ,   0x401088
.set WRITE,  0x401090
.set ALLOC,  0x401098
.set FREE,   0x4010a0
.set EXIT,   0x4010a8
.set CMDLINE,0x4010b0
.set CREATE, 0x4010b8
.set CLOSE,  0x4010c0
.set DELETE, 0x4010c8
.set ARGPARSE,0x401110
.set OUTPATH,0x4013c0
.set WRITTEN,0x4013c8
.set TAILBYTE,0x4013d0
.set SELECTOR,0x4013d8
.set BUF,     0x4013e0
.set OUTCNT,  0x4013e8
.set INPOS,   0x4013ec
.set INCNT,   0x4013f0
# r12=tape cursor, r13=base, r14=bytes, r15=loop table; rdi/rsi=stdin/stdout.
entry:
 and rsp,-16
 sub rsp,32
 mov ecx,-10
 call qword ptr [GETSTD]
 mov rdi,rax
 mov ecx,-11
 call qword ptr [GETSTD]
 mov rsi,rax
 add rsp,32
 call choose_files
 mov r14d,65536
 mov rdx,r14
 call alloc
 mov r13,rax
 lea r12,[rax+32768]
 jmp prepare
alloc:
 sub rsp,40
 xor ecx,ecx
 mov r8d,0x3000
 mov r9d,4
 call qword ptr [ALLOC]
 add rsp,40
 test rax,rax
 je error
 ret
error:
 jmp failure
terminate:
 and rsp,-16
 sub rsp,32
 call qword ptr [EXIT]
 ud2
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
 push rdi
 push rsi
 push rdx
 mov rdx,r14
 shl rdx,1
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
 mov rcx,r13
 xor edx,edx
 mov r8d,0x8000
 sub rsp,40
 call qword ptr [FREE]
 add rsp,40
 test eax,eax
 je error
 pop rdx
 pop rax
 pop rsi
 pop rdi
 sub r12,r13
 add r12,rdx
 add r12,rax
 mov r13,rax
 shl r14,1
 ret
.org 0x200
input:
 mov al,[SELECTOR]
 test al,al
 je 9f
 mov byte ptr [SELECTOR],0
 mov [r12],al
 ret
9:
 cmp qword ptr [OUTPATH],0
 jne file_input
 sub rsp,56
 mov rcx,rdi
 lea rdx,[rsp+48]
 mov r8d,1
 lea r9,[rsp+40]
 mov qword ptr [rsp+32],0
 mov dword ptr [rsp+40],0
 call qword ptr [READ]
 test eax,eax
 je 1f
 cmp dword ptr [rsp+40],1
 jne 1f
 mov al,[rsp+48]
 mov [r12],al
1:
 add rsp,56
 ret
.org 0x2c0
output:
 cmp qword ptr [OUTPATH],0
 jne file_output
 sub rsp,56
 mov rcx,rsi
 mov rdx,r12
 mov r8d,1
 lea r9,[rsp+40]
 mov qword ptr [rsp+32],0
 call qword ptr [WRITE]
 test eax,eax
 je error
 cmp dword ptr [rsp+40],1
 jne error
 add rsp,56
 ret
.org 0x320
decimal:
 sub rsp,72
 call flush
 lea r10,[rsp+71]
 mov byte ptr [r10],10
 movzx eax,byte ptr [r12]
 mov r11d,10
1:
 xor edx,edx
 div r11d
 add dl,48
 dec r10
 mov [r10],dl
 test eax,eax
 jne 1b
 lea r8,[rsp+72]
 sub r8,r10
 mov [rsp+48],r8d
 mov rcx,rsi
 mov rdx,r10
 lea r9,[rsp+40]
 mov qword ptr [rsp+32],0
 call qword ptr [WRITE]
 test eax,eax
 je error
 mov eax,[rsp+48]
 cmp eax,[rsp+40]
 jne error
 add rsp,72
 ret
.org 0x400
open:
 cmp byte ptr [r12],0
 jne stay
 jmp jump
.org 0x440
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
.org 0x500
prepare:
 mov edx,262144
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
 cmp eax,0x402600b8
 je 4f
 cmp eax,0x402400b8
 jne 2f
 push r9
 jmp 3f
2:
 cmp eax,0x402440b8
 jne 3f
 cmp rsp,r10
 je error
 pop rcx
 mov rdx,rcx
 sub rdx,rbx
 shr rdx,1
 lea r11,[r9+16]
 mov [r15+rdx],r11
 mov rdx,r9
 sub rdx,rbx
 shr rdx,1
 lea r11,[rcx+16]
 mov [r15+rdx],r11
3:
 add r9,16
 jmp 1b
4:
 cmp rsp,r10
 jne error
 jmp code_start
.org 0x600
exit_ok:
 cmp qword ptr [OUTPATH],0
 jne check_file
 xor ecx,ecx
 jmp terminate
.org 0x640
exit_error:
 jmp failure
.org 0x680
choose_files:
 sub rsp,72
 call qword ptr [CMDLINE]
 mov rcx,rax
 lea rdx,[rsp+56]
 call qword ptr [ARGPARSE]
 test rax,rax
 je failure
 cmp dword ptr [rsp+56],1
 je 1f
 mov [rsp+64],rax
 mov r8d,1
 cmp dword ptr [rsp+56],3
 je 4f
 cmp dword ptr [rsp+56],4
 jne failure
 mov r10,[rax+8]
 lea r11,[rip+win64]
 call same
 mov r8d,1
 test eax,eax
 jne 3f
 lea r11,[rip+x64]
 call same
 mov r8d,2
 test eax,eax
 jne 3f
 lea r11,[rip+arm64]
 call same
 mov r8d,3
 test eax,eax
 jne 3f
 lea r11,[rip+rv64]
 call same
 mov r8d,4
 test eax,eax
 je failure
3:
 add qword ptr [rsp+64],8
4:
 mov byte ptr [SELECTOR],r8b
 mov rax,[rsp+64]
 mov rcx,[rax+8]
 mov edx,0x80000000
 mov r8d,1
 xor r9d,r9d
 mov qword ptr [rsp+32],3
 mov qword ptr [rsp+40],0x80
 mov qword ptr [rsp+48],0
 call qword ptr [CREATE]
 cmp rax,-1
 je failure
 mov rdi,rax
 mov rax,[rsp+64]
 mov rcx,[rax+16]
 mov [rsp+64],rcx
 mov edx,0x40000000
 xor r8d,r8d
 xor r9d,r9d
 mov qword ptr [rsp+32],1
 mov qword ptr [rsp+40],0x80
 mov qword ptr [rsp+48],0
 call qword ptr [CREATE]
 cmp rax,-1
 je failure
 mov rsi,rax
 mov rax,[rsp+64]
 mov [OUTPATH],rax
 mov edx,8192
 call alloc
 mov [BUF],rax
1:
 add rsp,72
 ret
same:
 xor edx,edx
1:
 mov ax,[r10+rdx*2]
 cmp ax,[r11+rdx*2]
 jne 2f
 inc rdx
 test ax,ax
 jne 1b
 mov eax,1
 ret
2:
 xor eax,eax
 ret
check_file:
 cmp qword ptr [WRITTEN],529920
 jne failure
 and rsp,-16
 sub rsp,32
 call flush
 mov rcx,rsi
 call qword ptr [CLOSE]
 xor ecx,ecx
 jmp terminate
failure:
 and rsp,-16
 sub rsp,64
 mov rax,[OUTPATH]
 test rax,rax
 je 1f
 mov rcx,rsi
 call qword ptr [CLOSE]
 mov rcx,[OUTPATH]
 call qword ptr [DELETE]
1:
 mov ecx,-12
 call qword ptr [GETSTD]
 mov rcx,rax
 lea rdx,[rip+message]
 mov r8d,message_end-message
 lea r9,[rsp+40]
 mov qword ptr [rsp+32],0
 call qword ptr [WRITE]
 mov ecx,2
 jmp terminate
message:
 .ascii "Cao: use cao.exe source.cao new-output.exe; check input, output path and syntax.\r\n"
message_end:
win64: .short 119,105,110,54,52,0
x64: .short 108,105,110,117,120,45,120,54,52,0
arm64: .short 108,105,110,117,120,45,97,114,109,54,52,0
rv64: .short 108,105,110,117,120,45,114,105,115,99,118,54,52,0
# File-mode buffers. Raw streams retain immediate I/O.
.org 0xa00
file_input:
 mov eax,[INPOS]
 cmp eax,[INCNT]
 jb consume
 sub rsp,56
 mov rcx,rdi
 mov rdx,[BUF]
 add rdx,4096
 mov r8d,4096
 lea r9,[rsp+40]
 mov qword ptr [rsp+32],0
 mov dword ptr [rsp+40],0
 call qword ptr [READ]
 test eax,eax
 je error
 mov edx,[rsp+40]
 add rsp,56
 test edx,edx
 je input_done
 cmp edx,4096
 ja error
 mov [INCNT],edx
 xor eax,eax
consume:
 mov rdx,[BUF]
 mov dl,[rdx+rax+4096]
 test dl,dl
 je error
 mov [r12],dl
 inc eax
 mov [INPOS],eax
input_done:
 ret
file_output:
 mov eax,[OUTCNT]
 mov rdx,[BUF]
 mov cl,[r12]
 mov [rdx+rax],cl
 inc eax
 mov [OUTCNT],eax
 inc qword ptr [WRITTEN]
 cmp eax,4096
 jne output_done
 jmp flush
output_done:
 ret
flush:
 mov r8d,[OUTCNT]
 test r8d,r8d
 je flush_done
 sub rsp,56
 mov rcx,rsi
 mov rdx,[BUF]
 mov [rsp+48],r8d
 lea r9,[rsp+40]
 mov qword ptr [rsp+32],0
 mov dword ptr [rsp+40],0
 call qword ptr [WRITE]
 test eax,eax
 je error
 mov eax,[rsp+40]
 cmp eax,[rsp+48]
 jne error
 mov dword ptr [OUTCNT],0
 add rsp,56
flush_done:
 ret
.org 0x1000
code_start:
