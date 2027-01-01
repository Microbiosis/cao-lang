// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.global _start
.equ CAP,0x100000
.equ JOBS,0x110000
.equ JOBWIDTH,336
.equ JOBSTATUS,JOBWIDTH-8
_start:
    cld
    mov r12,rsp
    xor r14d,r14d
    cmp qword ptr [r12],1
    je .allocate
    mov rdi,[r12+16]
    lea rsi,[rip+pub_bound_word]
    mov ecx,15
    repe cmpsb
    je public_build
    mov rdi,[r12+16]
    lea rsi,[rip+bound_two_word]
    mov ecx,19
    repe cmpsb
    je .bound_two
    mov rdi,[r12+16]
    lea rsi,[rip+bound_three_word]
    mov ecx,21
    repe cmpsb
    je .bound_three
    mov rdi,[r12+16]
    lea rsi,[rip+bound_four_word]
    mov ecx,20
    repe cmpsb
    je .bound_four
    mov rdi,[r12+16]
    lea rsi,[rip+bound_many_word]
    mov ecx,20
    repe cmpsb
    je .bound_many
    mov rdi,[r12+16]
    cmp word ptr [rdi],0x0072       # r: internal bounded receipts
    je receipts
    cmp qword ptr [r12],3
    jne fail
    lea rsi,[rip+pipeline_word]
    mov ecx,11                    # includes NUL
    repe cmpsb
    jne fail
    mov rdi,[r12+24]
    call regular_open
    mov r14d,eax
    jmp .allocate
.bound_two:
    cmp qword ptr [r12],13
    jb fail
    cmp qword ptr [r12],37
    ja fail
    jmp .bound_root
.bound_three:
    cmp qword ptr [r12],15
    jb fail
    cmp qword ptr [r12],39
    ja fail
    jmp .bound_root
.bound_four:
    cmp qword ptr [r12],17
    jb fail
    cmp qword ptr [r12],41
    ja fail
    jmp .bound_root
.bound_many:
    mov rax,[r12]
    cmp rax,13
    jb fail
.bound_root:
    mov rsi,[r12+24]
    cmp byte ptr [rsi],'/'
    jne fail
    sub rsp,4096
    mov rdi,rsp
    mov ecx,4000
.copy_two_root:
    lodsb
    test al,al
    jz .two_suffix
    stosb
    loop .copy_two_root
    jmp fail
.two_suffix:
    lea rsi,[rip+bound_two_path]
    mov ecx,bound_two_path_end-bound_two_path
    rep movsb
    mov rdi,rsp
    lea rsi,[r12+8]
    xor edx,edx
    mov eax,59
    syscall
    jmp fail
bound_two_word: .asciz "--native-bound-two"
bound_three_word: .asciz "--native-bound-three"
bound_four_word: .asciz "--native-bound-four"
bound_many_word: .asciz "--native-bound-many"
bound_two_path: .asciz "/native-toolchain/experimental/linux-x64/cao-bound-two"
bound_two_path_end:
.allocate:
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
    mov edi,r14d
    mov rsi,r15
    mov edx,CAP+1
    call read_bounded
    cmp rax,6
    jb fail
    cmp rax,CAP
    ja fail
    test r14d,r14d
    jz .unopened
    cmp dword ptr [r15],0x31564243   # CBV1 only on file CLI
    jne fail
    push rax
    mov edi,r14d
    mov eax,3
    syscall
    test eax,eax
    jne fail
    pop rax
.unopened:
    lea r12,[r15+5]
    lea r13,[r15+rax-1]
    cmp byte ptr [r13],0xa7
    jne fail
    movzx eax,byte ptr [r15+4]
    cmp eax,1
    ja fail
    cmp dword ptr [r15],0x31564243 # CBV1
    je .supervisor
    cmp dword ptr [r15],0x36504243 # CBP6
    je .builtin_build_roles
    cmp dword ptr [r15],0x38504243 # CBP8
    je .build_roles
    cmp dword ptr [r15],0x32494243 # CBI2
    je .ingress_roles
    cmp dword ptr [r15],0x334f4243 # CBO3
    je .object_roles
    cmp dword ptr [r15],0x33514243 # CBQ3
    jne fail
    lea r14d,[rax*2+20]
    lea rsi,[rip+binding_workflow]
    mov ebp,9
    jmp .role_ready
.supervisor:
    test r14d,r14d
    jz fail                       # no alternate stdin path for top-level pipeline
    mov r14d,12
    lea rsi,[rip+super_builtin]
    mov ebp,6
    test eax,eax
    jz .role_ready
    mov r14d,20
    lea rsi,[rip+super_provider]
    mov ebp,9
    jmp .role_ready
.object_roles:
    mov r14d,23
    lea rsi,[rip+object_binary_workflow]
    mov ebp,11
    test eax,eax
    jz .role_ready
    mov r14d,27
    lea rsi,[rip+object_text_workflow]
    mov ebp,13
    jmp .role_ready
.ingress_roles:
    imul r14d,eax,10
    add r14d,25
    lea rsi,[rip+ingress_workflow]
    imul ebp,eax,7
    add ebp,13
    jmp .role_ready
.build_roles:
    cmp eax,1
    jne fail
    mov r14d,34
    lea rsi,[rip+workflow]
    mov ebp,9
    jmp .role_ready
.builtin_build_roles:
    test eax,eax
    jnz fail
    mov r14d,27
    lea rsi,[rip+builtin_workflow]
    mov ebp,8
.role_ready:
    mov [r15+0x114200],ebp
    lea r8,[r15+0x114000]
    xor r9d,r9d
.load_role:
    call take_string
    cmp byte ptr [rax],0
    je fail
    cmp byte ptr [r15+2],0x50   # CBP6 and CBP8 caller output may be relative
    jne .absolute
    cmp dword ptr [r15],0x38504243
    jne .builtin_output
    cmp r9d,29
    je .save_role
    jmp .absolute
.builtin_output:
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
    mov ebp,[r15+0x114200]
.job:
    mov eax,57                  # fork
    syscall
    test rax,rax
    js fail
    jz .child
    mov r12,rax
.wait:
    mov edi,r12d
    lea rsi,[rbx+JOBSTATUS]
    xor edx,edx
    xor r10d,r10d
    mov eax,61
    syscall
    cmp rax,-4
    je .wait
    cmp rax,r12
    jne fail
    cmp dword ptr [rbx+JOBSTATUS],0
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
super_builtin:
    .byte 255,255, 0,153,154,1,2,3,255
    .byte 1,255, 0,255
    .byte 255,255, 0,153,155,4,5,6,7,8,9,255
    .byte 2,255, 0,255
    .byte 255,255, 0,153,157,10,11,255
    .byte 3,255, 0,255
super_provider:
    .byte 255,255, 0,153,154,1,2,3,15,255
    .byte 1,255, 0,255
    .byte 255,255, 0,153,155,4,5,6,7,8,9,255
    .byte 255,255, 0,153,156,12,13,14,255
    .byte 2,255, 0,255
    .byte 255,255, 0,153,157,10,11,255
    .byte 15,255, 0,255
    .byte 255,255, 0,153,158,16,17,18,19,255
    .byte 3,255, 0,255
workflow:
    # roles: lower, code, source, typed, qsource, bind, builtin, decisions,
    # provider ABI, qplan, type checker, second query, second typed, provider
    # entry, reloc, compose, sha, tools, object, symbols, object/ABI digest,
    # provider receipt, binding rows, image plan, records tool, table,
    # finalizer, seed, final output. No C bridge role.
    .byte 255,1, 0,30,2,31,255
    .byte 255,11, 4,136,5,6,7,9,8,255
    .byte 11,12, 10,255
    .byte 255,22, 13,164,14,15,16,17,18,19,20,21,8,255
    .byte 255,23, 4,165,5,6,7,12,8,255
    .byte 255,24, 9,166,22,23,1,3,12,255
    .byte 23,32, 25,153,255
    .byte 32,26, 33,255
    .byte 255,255, 27,28,24,26,29,255
builtin_workflow:
    .byte 255,15, 2,1,10,14,255
    .byte 255,25, 20,136,11,12,7,19,255
    .byte 25,26, 21,255
    .byte 255,24, 20,160,11,12,7,26,161,255
    .byte 15,9, 19,162,24,8,26,255
    .byte 24,16, 6,163,255
    .byte 16,17, 3,255
    .byte 255,255, 4,5,9,17,18,255
ingress_workflow:
    # 0 front-data, 1 envelope, 2 native tools; outputs are scratch paths.
    .byte 255,4, 0,148,3,255
    .byte 255,6, 0,149,5,255
    .byte 255,8, 0,149,7,255
    .byte 255,10, 0,149,9,255
    .byte 255,11, 1,2,8,12,255
    .byte 255,14, 13,2,4,6,133,255
    .byte 255,15, 13,2,8,10,12,255
    .byte 255,16, 0,150,6,255
    .byte 16,18, 17,255
    .byte 18,20, 19,255
    .byte 20,22, 21,255
    .byte 11,24, 23,255
    # First validate the builtin rows; provider mode then checks the combined namespace.
    .byte 255,255, 23,151,24,255
    .byte 255,26, 0,149,25,255
    .byte 255,28, 0,149,27,255
    .byte 255,30, 0,149,29,255
    .byte 255,31, 1,2,26,32,255
    .byte 255,33, 13,2,26,28,32,255
    .byte 31,34, 23,255
    .byte 255,255, 23,151,24,34,255

.macro object_tail
    .byte 255,7, 0,138,5,6,255
    .byte 255,8, 1,2,3,4,7,255
    .byte 255,14, 9,144,3,255
    .byte 14,15, 10,255
    .byte 255,16, 9,145,3,15,255
    .byte 16,17, 11,255
    .byte 255,18, 9,146,3,17,255
    .byte 18,19, 12,255
    .byte 255,20, 9,147,3,17,255
    .byte 20,21, 13,255
.endm
object_binary_workflow:
    .byte 255,3, 0,152,22,255
    object_tail
object_text_workflow:
    .byte 255,23, 0,149,22,255
    .byte 23,24, 25,255
    .byte 24,3, 26,255
    object_tail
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
    .long identity_str-literal_offsets,method_mode-literal_offsets,metadata_str-literal_offsets,snapshot_sha_str-literal_offsets
    .long header_str-literal_offsets,sections_str-literal_offsets,symbols_str-literal_offsets,rela_str-literal_offsets
    .long source_mode-literal_offsets,snapshot_mode-literal_offsets,binding_frame_mode-literal_offsets,unique_mode-literal_offsets,object_mode-literal_offsets
    .long receipts_word-literal_offsets,verify_plans_mode-literal_offsets,verify_ingress_mode-literal_offsets
    .long verify_abi_mode-literal_offsets,verify_binding_mode-literal_offsets,verify_object_mode-literal_offsets
    .long type_validator_str-literal_offsets
    .long meta_native_str-literal_offsets,no_service_str-literal_offsets,builtin_pack_str-literal_offsets,unsealed_str-literal_offsets
    .long provider_verified_str-literal_offsets,provider_meta_str-literal_offsets,provider_files_str-literal_offsets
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
snapshot_sha_str: .asciz "--native-snapshot-sha"
header_str: .asciz "h"
sections_str: .asciz "s"
symbols_str: .asciz "y"
rela_str: .asciz "r"
source_mode: .asciz "s"
snapshot_mode: .asciz "a"
binding_frame_mode: .asciz "f"
unique_mode: .asciz "u"
object_mode: .asciz "o"
pipeline_word: .asciz "--pipeline"
receipts_word: .asciz "r"
verify_plans_mode: .asciz "v"
verify_ingress_mode: .asciz "i"
verify_abi_mode: .asciz "p"
verify_binding_mode: .asciz "q"
verify_object_mode: .asciz "o"
type_validator_str: .asciz "--native-binding-types"
meta_native_str: .asciz "n"
no_service_str: .asciz "0000"
builtin_pack_str: .asciz "b"
unsealed_str: .asciz "s"
provider_verified_str: .asciz "g"
provider_meta_str: .asciz "m"
provider_files_str: .asciz "z"
empty: .byte 0
job_failed:
    mov eax,[r15+0x114200]
    sub eax,ebp
    inc eax
    cmp eax,10
    jb .small
    cmp eax,20
    jb .ten
    mov byte ptr [r15+0x114208],50
    sub eax,20
    jmp .ones
.ten:
    mov byte ptr [r15+0x114208],49
    sub eax,10
.ones:
    add eax,48
    mov [r15+0x114209],al
    jmp .job_line
.small:
    mov byte ptr [r15+0x114208],32
    add eax,48
    mov [r15+0x114209],al
.job_line:
    mov byte ptr [r15+0x11420a],10
    mov edi,2
    lea rsi,[rip+job_message]
    mov edx,job_message_end-job_message
    call write_all
    mov edi,2
    lea rsi,[r15+0x114208]
    mov edx,3
    call write_all
    mov edi,1
    jmp exit_now
job_message: .ascii "cao-bound-schedule: failed job "
job_message_end:
# r MODE FILE... : validate exact sizes or bounded sizes/terminal markers
# before the supervisor is allowed to start the next child phase.

# User-facing bound entry: explicit SDK, output, program and binding files.
# C is not used to parse this command, choose its mode, or stage phase plans.
.equ PUB_COUNT,97
.equ PUB_SCRATCH_COUNT,51
.equ PUB_SCHED_ID,62
.equ PUB_PIPE_ID,44
.equ PUB_MODE,0xd0000
.equ PUB_MADE,0xd0004
.equ PUB_STATUS,0xd0008
.equ PUB_ROOT,0xc0000
.equ PUB_CWD,0xc1000
.equ PUB_TEMP,0xc2000
.equ PUB_ARGV,0xc2100
.equ PUB_BUF,0x80000
public_build:
    lea r14,[r12+24]
    mov eax,[r12]
    xor ebp,ebp
    cmp eax,6
    je .public_ready
    mov ebp,1
    cmp eax,10
    je .public_ready
    cmp eax,11
    jne public_usage
    mov rdi,[r14]
    lea rsi,[rip+pub_obj_word]
    mov ecx,18
    repe cmpsb
    jne public_usage
    add r14,8
    mov ebp,2
.public_ready:
    xor edi,edi
    mov esi,0xe0000
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae public_usage
    mov r15,rax
    mov [r15+PUB_MODE],ebp
    lea rdi,[r15+PUB_CWD]
    mov esi,4096
    mov eax,79                     # getcwd
    syscall
    test rax,rax
    jle public_abort
    mov rsi,[r14]
    lea rdi,[r15+PUB_ROOT]
    call pub_absolute
    lea rdi,[r15+PUB_TEMP]
    lea rsi,[rip+pub_temp_prefix]
    mov ecx,pub_temp_end-pub_temp_prefix
    rep movsb
    mov ebx,8
.random:
    lea rdi,[r15+PUB_TEMP+80]
    mov esi,12
    xor edx,edx
    mov eax,318
    syscall
    cmp rax,-4
    je .random
    cmp eax,12
    jne public_abort
    lea rdi,[r15+PUB_TEMP+pub_temp_end-pub_temp_prefix]
    lea rsi,[r15+PUB_TEMP+80]
    lea r11,[rip+pub_hex]
    mov ecx,12
.hex_byte:
    movzx eax,byte ptr [rsi]
    mov edx,eax
    shr eax,4
    and edx,15
    mov al,[r11+rax]
    mov [rdi],al
    mov al,[r11+rdx]
    mov [rdi+1],al
    add rdi,2
    inc rsi
    dec ecx
    jnz .hex_byte
    mov byte ptr [rdi],0
    lea rdi,[r15+PUB_TEMP]
    mov esi,448                    # 0700
    mov eax,83
    syscall
    test eax,eax
    je .directory
    cmp eax,-17
    jne public_abort
    dec ebx
    jnz .random
    jmp public_abort
.directory:
    mov dword ptr [r15+PUB_MADE],1
    lea r13,[rip+pub_paths]
    xor ebx,ebx
.public_path:
    mov edi,ebx
    shl rdi,12
    add rdi,r15
    movzx eax,byte ptr [r13+rbx*8]
    cmp eax,3
    je .argument
    lea rsi,[r15+PUB_ROOT]
    cmp eax,1
    jne .family
    lea rsi,[r15+PUB_TEMP]
.family:
    movsxd r10,dword ptr [r13+rbx*8+4]
    add r10,r13
    mov ecx,4096
    call pub_copy
    dec rdi
    inc ecx
    mov rsi,r10
    call pub_copy
    jmp .next_path
.argument:
    movzx eax,byte ptr [r13+rbx*8+1]
    cmp eax,4
    jb .needed_arg
    cmp dword ptr [r15+PUB_MODE],0
    je .next_path
.needed_arg:
    mov rsi,[r14+rax*8]
    call pub_absolute
.next_path:
    inc ebx
    cmp ebx,PUB_COUNT
    jb .public_path
    lea r13,[rip+pub_plan_descriptors]
    xor ebp,ebp
.plan_loop:
    lea r14,[r13+rbp*4]           # add 8*descriptor index for 12-byte row
    lea r14,[r14+rbp*8]
    mov eax,[r15+PUB_MODE]
    movzx r10d,byte ptr [r14+5]
    test eax,eax
    jz .base_count
    movzx r10d,byte ptr [r14+6]
.base_count:
    test r10d,r10d
    jz .skip_plan
    movzx r8d,byte ptr [r14+7]
    xor r9d,r9d
    test r8d,r8d
    jnz .object_flag
    test eax,eax
    setne r9b
    jmp .emit_plan
.object_flag:
    cmp eax,1
    sete r9b
    je .emit_plan
    mov r10d,23
.emit_plan:
    lea rdi,[r15+PUB_BUF]
    mov eax,[r14]
    cmp eax,0x38504243
    jne .emit_tag
    test r9d,r9d
    jne .emit_tag
    mov eax,0x36504243
.emit_tag:
    stosd
    mov eax,r9d
    stosb
    movsxd r8,dword ptr [r14+8]
    add r8,r13
    cmp ebp,3
    jne .role_bytes
    test eax,eax
    jnz .role_bytes
    lea r8,[rip+pub_rows_3_builtin]
.role_bytes:
    mov ecx,0x28000-5
.role_path:
    movzx esi,byte ptr [r8]
    shl rsi,12
    add rsi,r15
    call pub_copy
    inc r8
    dec r10d
    jnz .role_path
    mov al,0xa7
    stosb
    lea r10,[r15+PUB_BUF]
    sub rdi,r10
    mov r9,rdi
    movzx edi,byte ptr [r14+4]
    shl rdi,12
    add rdi,r15
    mov esi,0x800c1                # O_EXCL, CLOEXEC, create, output
    mov edx,384                    # 0600
    mov eax,2
    syscall
    cmp eax,3
    jl public_abort
    mov ebx,eax
    mov rsi,r10
    mov rdx,r9
.plan_write:
    mov edi,ebx
    mov eax,1
    syscall
    cmp rax,-4
    je .plan_write
    test rax,rax
    jle public_abort
    add rsi,rax
    sub rdx,rax
    jnz .plan_write
    mov edi,ebx
    mov eax,3
    syscall
    test eax,eax
    jne public_abort
.skip_plan:
    inc ebp
    cmp ebp,5
    jb .plan_loop
    mov eax,57
    syscall
    test eax,eax
    js public_abort
    jz .pipeline_child
    mov ebx,eax
.public_wait:
    mov edi,ebx
    lea rsi,[r15+PUB_STATUS]
    xor edx,edx
    xor r10d,r10d
    mov eax,61
    syscall
    cmp eax,-4
    je .public_wait
    cmp eax,ebx
    jne public_abort
    cmp dword ptr [r15+PUB_STATUS],0
    jne public_abort
    xor ebp,ebp
    jmp public_cleanup
.pipeline_child:
    lea rdi,[r15+(PUB_SCHED_ID*4096)]
    lea rsi,[r15+PUB_ARGV]
    mov [rsi],rdi
    lea rax,[rip+pipeline_word]
    mov [rsi+8],rax
    lea rax,[r15+(PUB_PIPE_ID*4096)]
    mov [rsi+16],rax
    lea rdx,[rsi+32]
    lea rax,[rip+env_path]
    mov [rdx],rax
    lea rax,[rip+env_locale]
    mov [rdx+8],rax
    mov eax,59
    syscall
    mov edi,126
    jmp exit_now
pub_absolute:
    mov ecx,4096
    cmp byte ptr [rsi],0
    je public_abort
    cmp byte ptr [rsi],47
    je pub_copy
    mov r11,rsi
    lea rsi,[r15+PUB_CWD]
    call pub_copy
    test ecx,ecx
    jz public_abort
    mov byte ptr [rdi-1],47
    mov rsi,r11
pub_copy:                           # bounded ASCIZ; updates rdi and ecx
    test ecx,ecx
    jz public_abort
    lodsb
    stosb
    dec ecx
    test al,al
    jnz pub_copy
    ret
public_abort:
    mov edi,2
    lea rsi,[rip+pub_build_error]
    mov edx,pub_error_end-pub_build_error
    mov eax,1
    syscall
    mov ebp,1
public_cleanup:
    cmp dword ptr [r15+PUB_MADE],1
    jne .public_exit
    xor ebx,ebx
.cleanup_item:
    mov edi,ebx
    shl rdi,12
    add rdi,r15
    cmp byte ptr [rdi],0
    je .cleanup_next
    mov eax,87
    syscall
.cleanup_next:
    inc ebx
    cmp ebx,PUB_SCRATCH_COUNT
    jb .cleanup_item
    jne .tail_cleanup
    mov ebx,93
.tail_cleanup:
    cmp ebx,PUB_COUNT
    jb .cleanup_item
    lea rdi,[r15+PUB_TEMP]
    mov eax,84
    syscall
    test eax,eax
    jns .public_exit
    mov ebp,1
.public_exit:
    mov edi,ebp
    jmp exit_now
public_usage:
    mov edi,2
    lea rsi,[rip+pub_usage_msg]
    mov edx,pub_usage_end-pub_usage_msg
    mov eax,1
    syscall
    mov edi,2
    jmp exit_now
pub_bound_word: .asciz "--native-bound"
pub_obj_word: .asciz "--provider-object"
pub_temp_prefix: .ascii "/tmp/cao-bound-"
pub_temp_end:
pub_hex: .ascii "0123456789abcdef"
pub_usage_msg: .ascii "usage: cao-bound-schedule --native-bound [--provider-object] SDK OUTPUT SOURCE BIND [ABI ABI_LOCK INPUT OBJECT_LOCK]\n"
pub_usage_end:
pub_build_error: .ascii "cao-bound-schedule: native public build failed\n"
pub_error_end:

pub_paths:
 .byte 1,0
 .short 0
 .long pubstr_0-pub_paths # bind_checked
 .byte 1,0
 .short 0
 .long pubstr_1-pub_paths # bind_frame
 .byte 1,0
 .short 0
 .long pubstr_2-pub_paths # bind_raw_words
 .byte 1,0
 .short 0
 .long pubstr_3-pub_paths # bind_words
 .byte 1,0
 .short 0
 .long pubstr_4-pub_paths # binding_schedule
 .byte 1,0
 .short 0
 .long pubstr_5-pub_paths # bindings
 .byte 1,0
 .short 0
 .long pubstr_6-pub_paths # builtin_digest_path
 .byte 1,0
 .short 0
 .long pubstr_7-pub_paths # builtin_id_path
 .byte 1,0
 .short 0
 .long pubstr_8-pub_paths # builtin_keys
 .byte 1,0
 .short 0
 .long pubstr_9-pub_paths # builtin_wire
 .byte 1,0
 .short 0
 .long pubstr_10-pub_paths # code
 .byte 1,0
 .short 0
 .long pubstr_11-pub_paths # count
 .byte 1,0
 .short 0
 .long pubstr_12-pub_paths # decisions
 .byte 1,0
 .short 0
 .long pubstr_13-pub_paths # frame
 .byte 1,0
 .short 0
 .long pubstr_14-pub_paths # header_frame
 .byte 1,0
 .short 0
 .long pubstr_15-pub_paths # header_receipt
 .byte 1,0
 .short 0
 .long pubstr_16-pub_paths # image_frame
 .byte 1,0
 .short 0
 .long pubstr_17-pub_paths # imports
 .byte 1,0
 .short 0
 .long pubstr_18-pub_paths # ingress_schedule
 .byte 1,0
 .short 0
 .long pubstr_19-pub_paths # iq
 .byte 1,0
 .short 0
 .long pubstr_20-pub_paths # matched
 .byte 1,0
 .short 0
 .long pubstr_21-pub_paths # obj
 .byte 1,0
 .short 0
 .long pubstr_22-pub_paths # object_digest_path
 .byte 1,0
 .short 0
 .long pubstr_23-pub_paths # object_identity_path
 .byte 1,0
 .short 0
 .long pubstr_24-pub_paths # object_schedule
 .byte 1,0
 .short 0
 .long pubstr_25-pub_paths # pinned_abi
 .byte 1,0
 .short 0
 .long pubstr_26-pub_paths # pinned_abi_lock
 .byte 1,0
 .short 0
 .long pubstr_27-pub_paths # pinned_object_lock
 .byte 1,0
 .short 0
 .long pubstr_28-pub_paths # pinned_provider
 .byte 1,0
 .short 0
 .long pubstr_29-pub_paths # pinned_provider_lock
 .byte 1,0
 .short 0
 .long pubstr_30-pub_paths # provider_digest_path
 .byte 1,0
 .short 0
 .long pubstr_31-pub_paths # provider_id_path
 .byte 1,0
 .short 0
 .long pubstr_32-pub_paths # provider_keys
 .byte 1,0
 .short 0
 .long pubstr_33-pub_paths # provider_text
 .byte 1,0
 .short 0
 .long pubstr_34-pub_paths # provider_wire
 .byte 1,0
 .short 0
 .long pubstr_35-pub_paths # query_frame
 .byte 1,0
 .short 0
 .long pubstr_36-pub_paths # records
 .byte 1,0
 .short 0
 .long pubstr_37-pub_paths # rela_frame
 .byte 1,0
 .short 0
 .long pubstr_38-pub_paths # rela_receipt
 .byte 1,0
 .short 0
 .long pubstr_39-pub_paths # schedule_frame
 .byte 1,0
 .short 0
 .long pubstr_40-pub_paths # section_frame
 .byte 1,0
 .short 0
 .long pubstr_41-pub_paths # section_receipt
 .byte 1,0
 .short 0
 .long pubstr_42-pub_paths # source
 .byte 1,0
 .short 0
 .long pubstr_43-pub_paths # source_digest_path
 .byte 1,0
 .short 0
 .long pubstr_44-pub_paths # supervisor
 .byte 1,0
 .short 0
 .long pubstr_45-pub_paths # symbol_frame
 .byte 1,0
 .short 0
 .long pubstr_46-pub_paths # symbol_receipt
 .byte 1,0
 .short 0
 .long pubstr_47-pub_paths # table
 .byte 1,0
 .short 0
 .long pubstr_48-pub_paths # type_frame
 .byte 1,0
 .short 0
 .long pubstr_49-pub_paths # typed
 .byte 1,0
 .short 0
 .long pubstr_50-pub_paths # unsigned_decisions
 .byte 2,0
 .short 0
 .long pubstr_51-pub_paths # abi
 .byte 2,0
 .short 0
 .long pubstr_52-pub_paths # abi_envelope
 .byte 2,0
 .short 0
 .long pubstr_53-pub_paths # abi_keys_tool
 .byte 2,0
 .short 0
 .long pubstr_54-pub_paths # abi_lock
 .byte 2,0
 .short 0
 .long pubstr_55-pub_paths # abi_records_tool
 .byte 3,1
 .short 0
 .long 0 # argv[2]
 .byte 2,0
 .short 0
 .long pubstr_57-pub_paths # binding_lex
 .byte 2,0
 .short 0
 .long pubstr_58-pub_paths # binding_match
 .byte 2,0
 .short 0
 .long pubstr_59-pub_paths # binding_shape_tool
 .byte 2,0
 .short 0
 .long pubstr_60-pub_paths # binding_types
 .byte 2,0
 .short 0
 .long pubstr_61-pub_paths # binding_writer
 .byte 2,0
 .short 0
 .long pubstr_62-pub_paths # bound_schedule
 .byte 2,0
 .short 0
 .long pubstr_62-pub_paths # reserved slot, no C build entry
 .byte 2,0
 .short 0
 .long pubstr_64-pub_paths # elf_header
 .byte 2,0
 .short 0
 .long pubstr_65-pub_paths # elf_rela
 .byte 2,0
 .short 0
 .long pubstr_66-pub_paths # elf_sections
 .byte 2,0
 .short 0
 .long pubstr_67-pub_paths # elf_symbols
 .byte 2,0
 .short 0
 .long pubstr_68-pub_paths # encode
 .byte 2,0
 .short 0
 .long pubstr_69-pub_paths # front_data
 .byte 2,0
 .short 0
 .long pubstr_70-pub_paths # image_compiler
 .byte 2,0
 .short 0
 .long pubstr_71-pub_paths # image_finalize
 .byte 2,0
 .short 0
 .long pubstr_72-pub_paths # native_lower
 .byte 2,0
 .short 0
 .long pubstr_73-pub_paths # native_tools
 .byte 2,0
 .short 0
 .long pubstr_74-pub_paths # object_frames
 .byte 2,0
 .short 0
 .long pubstr_75-pub_paths # pack
 .byte 3,6
 .short 0
 .long 0 # provider_arg
 .byte 2,0
 .short 0
 .long pubstr_77-pub_paths # provider_compose
 .byte 2,0
 .short 0
 .long pubstr_78-pub_paths # provider_entry
 .byte 2,0
 .short 0
 .long pubstr_79-pub_paths # provider_layout
 .byte 2,0
 .short 0
 .long pubstr_80-pub_paths # provider_owner
 .byte 2,0
 .short 0
 .long pubstr_81-pub_paths # provider_patch
 .byte 2,0
 .short 0
 .long pubstr_82-pub_paths # provider_reloc_plan
 .byte 2,0
 .short 0
 .long pubstr_83-pub_paths # query_plan_tool
 .byte 2,0
 .short 0
 .long pubstr_84-pub_paths # query_source_tool
 .byte 3,4
 .short 0
 .long 0 # raw_abi
 .byte 3,3
 .short 0
 .long 0 # raw_bind
 .byte 3,5
 .short 0
 .long 0 # raw_lock
 .byte 3,7
 .short 0
 .long 0 # raw_object_lock
 .byte 3,2
 .short 0
 .long 0 # raw_source
 .byte 2,0
 .short 0
 .long pubstr_90-pub_paths # record_reader
 .byte 2,0
 .short 0
 .long pubstr_91-pub_paths # sha.driver
 .byte 2,0
 .short 0
 .long pubstr_92-pub_paths # sha.tools
 .byte 1,0
 .short 0
 .long pubstr_93-pub_paths
 .byte 1,0
 .short 0
 .long pubstr_94-pub_paths
 .byte 1,0
 .short 0
 .long pubstr_95-pub_paths
 .byte 1,0
 .short 0
 .long pubstr_96-pub_paths
pubstr_93: .asciz "/binding.recheck.query"
pubstr_94: .asciz "/binding.recheck.types"
pubstr_95: .asciz "/provider.verified.receipt"
pubstr_96: .asciz "/provider.binding.rows"
pubstr_0: .asciz "/binding.checked"
pubstr_1: .asciz "/binding.source.frame"
pubstr_2: .asciz "/binding.raw.words"
pubstr_3: .asciz "/binding.words"
pubstr_4: .asciz "/binding.schedule"
pubstr_5: .asciz "/source.bind"
pubstr_6: .asciz "/builtin.digest"
pubstr_7: .asciz "/builtin.identity"
pubstr_8: .asciz "/builtin.keys"
pubstr_9: .asciz "/builtin.abi.wire"
pubstr_10: .asciz "/machine.code"
pubstr_11: .asciz "/callsite.count"
pubstr_12: .asciz "/namespace.receipt"
pubstr_13: .asciz "/provider.frame"
pubstr_14: .asciz "/object-header.frame"
pubstr_15: .asciz "/object-header.receipt"
pubstr_16: .asciz "/image.frame"
pubstr_17: .asciz "/import.match"
pubstr_18: .asciz "/ingress.schedule"
pubstr_19: .asciz "/import.query"
pubstr_20: .asciz "/binding.match"
pubstr_21: .asciz "/provider.o"
pubstr_22: .asciz "/object.digest"
pubstr_23: .asciz "/object.identity"
pubstr_24: .asciz "/object.schedule"
pubstr_25: .asciz "/builtin.abi"
pubstr_26: .asciz "/builtin.lock"
pubstr_27: .asciz "/provider.objlock"
pubstr_28: .asciz "/provider.abi"
pubstr_29: .asciz "/provider.lock"
pubstr_30: .asciz "/provider.digest"
pubstr_31: .asciz "/provider.identity"
pubstr_32: .asciz "/provider.keys"
pubstr_33: .asciz "/provider.text"
pubstr_34: .asciz "/provider.abi.wire"
pubstr_35: .asciz "/binding.query"
pubstr_36: .asciz "/bindings.frame"
pubstr_37: .asciz "/object-rela.frame"
pubstr_38: .asciz "/object-rela.receipt"
pubstr_39: .asciz "/bound.schedule"
pubstr_40: .asciz "/object-sections.frame"
pubstr_41: .asciz "/object-sections.receipt"
pubstr_42: .asciz "/source.cao"
pubstr_43: .asciz "/source.digest"
pubstr_44: .asciz "/build.pipeline"
pubstr_45: .asciz "/object-symbols.frame"
pubstr_46: .asciz "/object-symbols.receipt"
pubstr_47: .asciz "/bindings.table"
pubstr_48: .asciz "/binding.types"
pubstr_49: .asciz "/binding.typed"
pubstr_50: .asciz "/import.decisions"
pubstr_51: .asciz "/stdlib/native/abi.tsv"
pubstr_52: .asciz "/native-toolchain/experimental/linux-x64/cao-abi-envelope"
pubstr_53: .asciz "/native-toolchain/experimental/linux-x64/cao-abi-keys"
pubstr_54: .asciz "/stdlib/native/abi.lock"
pubstr_55: .asciz "/native-toolchain/experimental/linux-x64/cao-abi-records"
pubstr_57: .asciz "/native-toolchain/linux-x64/native-binding-lex"
pubstr_58: .asciz "/native-toolchain/linux-x64/native-binding-match"
pubstr_59: .asciz "/native-toolchain/experimental/linux-x64/cao-binding-shape"
pubstr_60: .asciz "/native-toolchain/linux-x64/native-binding-types"
pubstr_61: .asciz "/native-toolchain/linux-x64/native-binding-table"
pubstr_62: .asciz "/native-toolchain/experimental/linux-x64/cao-bound-schedule"
pubstr_64: .asciz "/native-toolchain/linux-x64/native-provider-elf-header"
pubstr_65: .asciz "/native-toolchain/linux-x64/native-provider-elf-rela"
pubstr_66: .asciz "/native-toolchain/linux-x64/native-provider-elf-sections"
pubstr_67: .asciz "/native-toolchain/linux-x64/native-provider-elf-symbols"
pubstr_68: .asciz "/native-toolchain/linux-x64/provider-hex"
pubstr_69: .asciz "/native-toolchain/experimental/linux-x64/cao-front-data"
pubstr_70: .asciz "/native-toolchain/experimental/linux-x64/cao-image-seed"
pubstr_71: .asciz "/native-toolchain/experimental/linux-x64/cao-finalize-image"
pubstr_72: .asciz "/native-toolchain/experimental/linux-x64/cao-lower-x64"
pubstr_73: .asciz "/native-toolchain/linux-x64"
pubstr_74: .asciz "/native-toolchain/experimental/linux-x64/cao-object-frames"
pubstr_75: .asciz "/native-toolchain/linux-x64/elf-object-pack"
pubstr_77: .asciz "/native-toolchain/experimental/linux-x64/cao-provider-compose"
pubstr_78: .asciz "/native-toolchain/experimental/linux-x64/cao-provider-entry"
pubstr_79: .asciz "/native-toolchain/linux-x64/section-layout"
pubstr_80: .asciz "/native-toolchain/experimental/linux-x64/cao-provider-owner"
pubstr_81: .asciz "/native-toolchain/linux-x64/rel32-patch"
pubstr_82: .asciz "/native-toolchain/experimental/linux-x64/cao-provider-reloc-plan"
pubstr_83: .asciz "/native-toolchain/experimental/linux-x64/cao-query-plan"
pubstr_84: .asciz "/native-toolchain/experimental/linux-x64/cao-query-source"
pubstr_90: .asciz "/native-toolchain/experimental/linux-x64/cao-record-reader"
pubstr_91: .asciz "/native-toolchain/experimental/linux-x64/cao-sha256"
pubstr_92: .asciz "/native-toolchain/linux-x64"
pub_plan_descriptors:
 .ascii "CBI2"
 .byte 18,25,35,0
 .long pub_rows_0-pub_plan_descriptors
 .ascii "CBQ3"
 .byte 4,20,22,0
 .long pub_rows_1-pub_plan_descriptors
 .ascii "CBO3"
 .byte 24,0,27,1
 .long pub_rows_2-pub_plan_descriptors
 .ascii "CBP8"
 .byte 39,27,34,0
 .long pub_rows_3-pub_plan_descriptors
 .ascii "CBV1"
 .byte 44,12,20,0
 .long pub_rows_4-pub_plan_descriptors
pub_rows_0: .byte 69,52,73,89,42,86,5,51,25,54,26,9,7,91,43,6,1,57,2,90,3,59,0,53,8,85,28,87,29,88,27,34,31,30,32
pub_rows_1: .byte 63,16,42,0,9,26,58,60,69,19,17,50,35,20,12,48,49,83,84,11,34,29
pub_rows_2: .byte 69,91,92,21,27,31,30,23,22,74,64,66,67,65,14,15,40,41,45,46,37,38,76,33,13,68,75
pub_rows_3_builtin: .byte 63,73,72,61,71,70,55,12,49,16,42,0,9,26,11,10,36,47,56,83,84,60,91,92,13,14,15
pub_rows_3: .byte 72,10,42,49,84,0,9,12,34,83,60,93,94,78,82,77,91,92,21,46,22,30,95,96,16,55,47,71,70,56,73,11,36,61
pub_rows_4: .byte 62,18,4,39,9,7,6,43,3,0,49,11,34,31,30,24,22,15,37,38
receipts:
    cmp qword ptr [r12],5
    jb fail
    mov rax,[r12+24]
    cmp byte ptr [rax+1],0
    jne fail
    movzx eax,byte ptr [rax]
    cmp eax,'v'
    je .plans
    cmp eax,'i'
    je .ingress
    cmp eax,'p'
    je .provider
    cmp eax,'q'
    je .bindings
    cmp eax,'o'
    je .object
    jmp fail
.plans:
    mov r13d,0
    cmp qword ptr [r12],6
    je .plan_fields
    cmp qword ptr [r12],7
    jne fail
    mov r13d,1
.plan_fields:
    mov rdi,[r12+32]
    mov esi,0x32494243 # CBI2
    mov edx,r13d
    call plan_tag
    mov rdi,[r12+40]
    mov esi,0x33514243 # CBQ3
    mov edx,r13d
    call plan_tag
    mov rdi,[r12+48]
    mov esi,0x38504243 # CBP8
    mov edx,r13d
    call plan_tag
    test r13d,r13d
    jz .ok
    mov rdi,[r12+56]
    mov esi,0x334f4243 # CBO3
    mov edx,2
    call plan_tag
    jmp .ok
.ingress:
    cmp qword ptr [r12],9
    jne fail
    call receipt_abi
    mov rdi,[r12+56]
    call digest_receipt
    mov rdi,[r12+64]
    mov esi,2
    mov edx,786435
    mov ecx,0xa8
    call inspect_file
    mov rdi,[r12+72]
    mov esi,eax
    mov edx,eax
    mov ecx,0xa8
    call inspect_file
    jmp .ok
.provider:
    cmp qword ptr [r12],6
    jne fail
    call receipt_abi
    jmp .ok
.bindings:
    cmp qword ptr [r12],5
    jne fail
    mov rdi,[r12+32]
    mov esi,9
    mov edx,86017
    mov ecx,0xa8
    call inspect_file
    mov rdi,[r12+40]
    mov esi,3
    mov edx,3
    mov ecx,0xa3
    call inspect_file
    jmp .ok
.object:
    cmp qword ptr [r12],7
    jne fail
    mov rdi,[r12+32]
    call digest_receipt
    mov rdi,[r12+40]
    mov esi,8
    mov edx,8
    mov ecx,0xa8
    call inspect_file
    # Independent pure Cao RELA preflight must seal exactly one
    # widened 11-byte receipt for each framed 24-byte raw row.
    mov rdi,[r12+48]
    mov esi,1
    mov edx,1092251
    mov ecx,0xa6
    call inspect_file
    dec eax
    xor edx,edx
    mov ecx,25
    div ecx
    test edx,edx
    jne fail
    imul esi,eax,11
    inc esi
    mov edx,esi
    mov ecx,0xa8
    mov rdi,[r12+56]
    call inspect_file
.ok:
    xor edi,edi
    jmp exit_now
receipt_abi:
    mov rdi,[r12+32]
    mov esi,58
    mov edx,1068052
    mov ecx,0xa8
    call inspect_file
    mov rdi,[r12+40]
    mov esi,96
    mov edx,96
    mov ecx,-1
    call inspect_file
    mov rdi,[r12+48]
digest_receipt:
    mov esi,33
    mov edx,33
    mov ecx,0xa6
    jmp inspect_file
regular_open:
    cmp byte ptr [rdi],47
    jne fail
    mov esi,0xa0800
    xor edx,edx
    mov eax,2
    syscall
    cmp eax,3
    jl fail
    ret
plan_tag:
    push rsi
    push rdx
    call regular_open
    mov ebx,eax
    sub rsp,16
    mov edi,ebx
    mov rsi,rsp
    mov edx,5
    xor eax,eax
    syscall
    cmp eax,5
    jne fail
    mov eax,[rsp+24]
    cmp [rsp],eax
    je .tag_magic_ok
    cmp eax,0x38504243
    jne fail
    cmp dword ptr [rsp],0x36504243
    jne fail
    cmp dword ptr [rsp+16],0
    jne fail
.tag_magic_ok:
    movzx eax,byte ptr [rsp+4]
    cmp eax,1
    ja fail
    mov edx,[rsp+16]
    cmp edx,2
    je .tag_good
    cmp eax,edx
    jne fail
.tag_good:
    add rsp,32
    mov edi,ebx
    mov eax,3
    syscall
    test eax,eax
    jne fail
    ret
# absolute path, min, max, marker (-1 means size-only)
inspect_file:
    push rsi
    push rdx
    push rcx
    call regular_open
    mov ebx,eax
    sub rsp,160
    mov edi,ebx
    mov rsi,rsp
    mov eax,5
    syscall
    test eax,eax
    jne fail
    mov eax,[rsp+24]
    and eax,0xf000
    cmp eax,0x8000
    jne fail
    mov r8,[rsp+48]
    cmp r8,[rsp+176]
    jb fail
    cmp r8,[rsp+168]
    ja fail
    cmp dword ptr [rsp+160],-1
    je .close
    lea r10,[r8-1]
    mov edi,ebx
    mov rsi,rsp
    mov edx,1
    mov eax,17
    syscall
    cmp eax,1
    jne fail
    movzx eax,byte ptr [rsp]
    cmp eax,[rsp+160]
    jne fail
.close:
    mov edi,ebx
    mov eax,3
    syscall
    test eax,eax
    jne fail
    mov rax,r8
    add rsp,184
    ret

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
