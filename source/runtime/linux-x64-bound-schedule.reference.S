// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.global _start
.equ CAP,0x100000
.equ JOBS,0x110000
.equ JOBWIDTH,288
_start:
    cld
    cmp qword ptr [rsp],1
    jne fail
    xor edi,edi
    mov esi,0x120000
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail
    mov r15,rax
    xor edi,edi
    mov rsi,r15
    mov edx,CAP+1
    call read_bounded
    cmp rax,6
    jb fail
    cmp rax,CAP
    ja fail
    lea r12,[r15+5]
    lea r13,[r15+rax-1]
    cmp byte ptr [r13],0xa7
    jne fail
    movzx eax,byte ptr [r15+4]
    cmp eax,1
    ja fail
    cmp dword ptr [r15],0x32504243 # CBP2
    je .build_roles
    cmp dword ptr [r15],0x314c4243 # CBL1
    je .lock_roles
    cmp dword ptr [r15],0x314f4243 # CBO1
    je .object_roles
    cmp dword ptr [r15],0x33514243 # CBQ3
    jne fail
    lea r14d,[rax*2+20]
    lea rsi,[rip+binding_workflow]
    mov ebp,9
    jmp .role_ready
.object_roles:
    test eax,eax
    jnz fail
    mov r14d,9
    lea rsi,[rip+object_workflow]
    mov ebp,2
    jmp .role_ready
.lock_roles:
    lea r14d,[rax*4+9]
    lea rsi,[rip+lock_workflow]
    lea ebp,[rax+2]
    jmp .role_ready
.build_roles:
    imul r14d,eax,14
    add r14d,21
    lea rsi,[rip+workflow]
    mov ebp,4
.role_ready:
    mov [r15+0x111200],ebp
    lea r8,[r15+0x111000]
    xor r9d,r9d
.load_role:
    call take_string
    cmp byte ptr [rax],0
    je fail
    cmp byte ptr [r15+2],0x50   # CBP2 caller output may be relative
    jne .absolute
    cmp r9d,18
    je .save_role
.absolute:
    cmp byte ptr [rax],47
    jne fail
.save_role:
    mov [r8+r9*8],rax
    inc r9d
    cmp r9d,r14d
    jb .load_role
    cmp r12,r13
    jne fail
    mov r12,rsi
    lea rbx,[r15+JOBS]
.make_job:
    movzx eax,byte ptr [r12]
    inc r12
    call role_or_empty
    mov [rbx],rax
    movzx eax,byte ptr [r12]
    inc r12
    call role_or_empty
    mov [rbx+8],rax
    lea r9,[rbx+16]
.make_arg:
    movzx eax,byte ptr [r12]
    inc r12
    cmp al,0xff
    je .made
    cmp al,0xfe
    je .optional
    cmp al,0xfd
    je .make_arg
    cmp eax,128
    jae .literal
    mov rax,[r8+rax*8]
    jmp .put
.literal:
    sub eax,128
    lea rdi,[rip+literal_offsets]
    movsxd rax,dword ptr [rdi+rax*4]
    add rax,rdi
.put:
    mov [r9],rax
    add r9,8
    jmp .make_arg
.optional:
    cmp byte ptr [r15+4],1
    je .make_arg
.skip:
    cmp byte ptr [r12],0xfd
    lea r12,[r12+1]
    jne .skip
    jmp .make_arg
.made:
    add rbx,JOBWIDTH
    dec ebp
    jnz .make_job
    lea rbx,[r15+JOBS]
    mov ebp,[r15+0x111200]
.job:
    mov eax,57                  # fork
    syscall
    test rax,rax
    js fail
    jz .child
    mov r12,rax
.wait:
    mov edi,r12d
    lea rsi,[rbx+280]
    xor edx,edx
    xor r10d,r10d
    mov eax,61
    syscall
    cmp rax,-4
    je .wait
    cmp rax,r12
    jne fail
    cmp dword ptr [rbx+280],0
    jne job_failed
    add rbx,JOBWIDTH
    dec ebp
    jnz .job
    xor edi,edi
    jmp exit_now
.child:
    mov rdi,[rbx]
    cmp byte ptr [rdi],0
    jne .input
    lea rdi,[rip+null_path]
.input:
    xor esi,esi
    xor edx,edx
    mov eax,2
    syscall
    test rax,rax
    js fail
    mov edi,eax
    xor esi,esi
    call redirect
    mov rdi,[rbx+8]
    cmp byte ptr [rdi],0
    je .exec
    mov esi,193                 # O_WRONLY|O_CREAT|O_EXCL
    mov edx,384                 # 0600
    mov eax,2
    syscall
    test rax,rax
    js fail
    mov edi,eax
    mov esi,1
    call redirect
.exec:
    lea rsi,[rbx+16]
    mov rdi,[rsi]
    lea rdx,[rsp-24]
    lea rax,[rip+env_path]
    mov [rdx],rax
    lea rax,[rip+env_locale]
    mov [rdx+8],rax
    mov qword ptr [rdx+16],0
    mov eax,59
    syscall
    jmp fail
redirect:
    cmp edi,esi
    je .redirected
    mov eax,33
    syscall
    test rax,rax
    js fail
    mov eax,3
    syscall
.redirected:
    ret
take_string:
    mov rax,r12
.seek:
    cmp r12,r13
    jae fail
    cmp byte ptr [r12],0
    lea r12,[r12+1]
    jne .seek
    ret
role_or_empty:
    cmp al,0xff
    je .empty
    mov rax,[r8+rax*8]
    ret
.empty:
    lea rax,[rip+empty]
    ret
workflow:
    .byte 255,15, 2,1,10,14,255
    .byte 15,16, 0,128,130,7,8,9,10,11,12,13,254,21,22,131,23,24,25,26,27,28,29,30,31,32,33,34,253,132,6,142,20,139,19,255
    .byte 16,17, 3,255
    .byte 255,255, 4,5,9,17,18,255
lock_workflow:
    .byte 255,7, 0,1,2,3,133,255
    .byte 255,8, 0,1,4,5,6,255
    .byte 255,12, 0,1,9,10,11,255
object_workflow:
    .byte 255,7, 0,138,5,6,255
    .byte 255,8, 1,2,3,4,7,255
binding_workflow:
    .byte 255,9, 18,140,3,4,133,17,254,20,253,255
    .byte 9,10, 6,255
    .byte 255,11, 8,137,10,255
    .byte 255,12, 18,141,3,4,11,17,254,20,253,255
    .byte 12,13, 6,255
    .byte 255,14, 8,137,10,13,255
    .byte 255,15, 18,136,3,4,14,17,254,20,253,255
    .byte 15,16, 7,255
    .byte 255,19, 8,129,14,16,255
literal_offsets:
    .long build_str-literal_offsets,count_str-literal_offsets,plan_str-literal_offsets
    .long objects_str-literal_offsets,records_str-literal_offsets,dash_str-literal_offsets
    .long import_str-literal_offsets,binding_str-literal_offsets,type_str-literal_offsets
    .long decision_str-literal_offsets,identity_str-literal_offsets,query_plan_str-literal_offsets
    .long identity_str-literal_offsets,method_mode-literal_offsets,metadata_str-literal_offsets
build_str: .asciz "build"
count_str: .asciz "c"
plan_str: .asciz "image-plan"
objects_str: .asciz "--framed-objects"
records_str: .asciz "--native-abi-records"
dash_str: .asciz "-"
import_str: .asciz "import-query"
binding_str: .asciz "binding-query"
type_str: .asciz "t"
decision_str: .asciz "d"
identity_str: .asciz "i"
method_mode: .asciz "b"
query_plan_str: .asciz "--native-query-plan"
metadata_str: .asciz "--native-binding-metadata"
empty: .byte 0
job_failed:
    mov eax,[r15+0x111200]
    sub eax,ebp
    add eax,49
    mov [r15+0x111208],al
    mov byte ptr [r15+0x111209],10
    mov edi,2
    lea rsi,[rip+job_message]
    mov edx,job_message_end-job_message
    call write_all
    mov edi,2
    lea rsi,[r15+0x111208]
    mov edx,2
    call write_all
    mov edi,1
    jmp exit_now
job_message: .ascii "cao-bound-schedule: failed job "
job_message_end:
fail:
    lea rsi,[rip+failure]
    mov edx,failure_end-failure
    mov edi,2
    mov eax,1
    syscall
    mov edi,1
exit_now:
    mov eax,60
    syscall
failure: .ascii "cao-bound-schedule: invalid plan or failed stage\n"
failure_end:
null_path: .asciz "/dev/null"
env_path: .asciz "PATH=/nonexistent"
env_locale: .asciz "LC_ALL=C"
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
