// SPDX-License-Identifier: MIT
// Instruction-level review reference for the pure Cao ELF emitter.
// This file does not participate in SDK reconstruction.
.intel_syntax noprefix
.text
.global _start
.equ ROOT,0
.equ DEST,8
.equ COMP,16
.equ LIVE,24
.equ PID,32
.equ STATUS,40
.equ ARGS,48
.equ ENVS,96
.equ RAND,120
.equ CURRENT_SOURCE,136
.equ SOURCE,4096
.equ OUTPUT,8192
.equ STAGE,12288
.equ COUNT_FILE,16384
.equ FRAME_FILE,20480
.equ PATH_LOWER,24576
.equ COMPILER_SOURCE,28672
.equ SEED_PATH,32768
.equ PACKER_PATH,36864
_start:
    cmp qword ptr [rsp],4
    jne usage
    mov r12,[rsp+16]
    mov r13,[rsp+24]
    mov r14,[rsp+32]
    cmp byte ptr [r12],47
    jne usage
    cmp byte ptr [r13],47
    jne usage
    cmp byte ptr [r14],47
    jne usage
    xor edi,edi
    mov esi,40960
    mov edx,3
    mov r10d,34
    mov r8,-1
    xor r9d,r9d
    mov eax,9
    syscall
    cmp rax,-4095
    jae fail_no_stage
    mov r15,rax
    mov [r15+COMP],r12
    mov [r15+ROOT],r13
    mov [r15+DEST],r14
    lea rax,[rip+env_path]
    mov [r15+ENVS],rax
    lea rdi,[r15+COMPILER_SOURCE]
    mov rsi,r13
    lea rdx,[rip+compiler_source]
    call join_path
    jc fail
    // open(O_RDONLY|O_DIRECTORY) probes an existing directory without writing.
    // For the destination itself lstat catches also symlinks and files.
    mov rdi,r14
    lea rsi,[r15+256]
    mov eax,6
    syscall
    cmp rax,-2
    jne fail
    lea rdi,[r15+RAND]
    mov esi,8
    xor edx,edx
    mov eax,318
    syscall
    cmp rax,8
    jne fail
    lea rdi,[r15+STAGE]
    mov rsi,r14
    lea rdx,[rip+suffix]
    call join_path
    jc fail
    lea rax,[r15+STAGE+3950]
    cmp rdi,rax
    ja fail
    lea rsi,[r15+RAND]
    lea rdx,[rip+hex]
    mov ecx,8
.stage_hex:
    movzx eax,byte ptr [rsi]
    inc rsi
    mov r8d,eax
    shr eax,4
    and r8d,15
    mov al,[rdx+rax]
    stosb
    mov al,[rdx+r8]
    stosb
    loop .stage_hex
    mov byte ptr [rdi],0
    lea rdi,[r15+STAGE]
    mov esi,448
    mov eax,83
    syscall
    test rax,rax
    jnz fail
    mov byte ptr [r15+LIVE],1
    lea r12,[rip+compile_jobs]
.compile_next:
    mov eax,[r12]
    test eax,eax
    jz emit_begin
    lea rsi,[rip+labels_base]
    add rax,rsi
    mov rdx,rax
    lea rdi,[r15+SOURCE]
    mov rsi,[r15+ROOT]
    call join_path
    jc fail
    call output_name
    jc fail
    mov rax,[r15+COMP]
    mov [r15+ARGS],rax
    lea rax,[r15+SOURCE]
    mov [r15+ARGS+8],rax
    lea rax,[r15+OUTPUT]
    mov [r15+ARGS+16],rax
    mov qword ptr [r15+ARGS+24],0
    xor ebx,ebx
    call spawn
    jc fail_job
    add r12,8
    jmp .compile_next
emit_begin:
    lea r12,[rip+emit_jobs]
.emit_next:
    mov eax,[r12]
    test eax,eax
    jz stream_begin
    lea rdx,[rip+labels_base]
    add rdx,rax
    lea rdi,[r15+SOURCE]
    lea rsi,[r15+STAGE]
    call join_path
    jc fail
    call output_name
    jc fail
    lea rax,[r15+SOURCE]
    mov [r15+ARGS],rax
    mov qword ptr [r15+ARGS+8],0
    mov ebx,1
    call spawn
    jc fail_job
    add r12,8
    jmp .emit_next
stream_begin:
    lea rdi,[r15+PATH_LOWER]
    lea rsi,[r15+STAGE]
.ifdef CAO_WORKSPACE_REBUILD
    lea rdx,[rip+w40]
.else
    lea rdx,[rip+lstream_tool]
.endif
    call join_path
    jc fail
    lea r12,[rip+stream_jobs]
.stream_next:
    mov eax,[r12]
    test eax,eax
.ifdef CAO_WORKSPACE_REBUILD
    jz finish_private
.else
    jz install_begin
.endif
    lea rdx,[rip+labels_base]
    add rdx,rax
    lea rdi,[r15+SOURCE]
    mov rsi,[r15+ROOT]
    call join_path
    jc fail
    call output_name
    jc fail
    lea rax,[r15+PATH_LOWER]
    mov [r15+ARGS],rax
    mov rax,[r15+COMP]
    mov [r15+ARGS+8],rax
    lea rax,[r15+SOURCE]
    mov [r15+ARGS+16],rax
    lea rax,[r15+OUTPUT]
    mov [r15+ARGS+24],rax
    mov qword ptr [r15+ARGS+32],0
    xor ebx,ebx
    call spawn
    jc fail_job
    add r12,8
    jmp .stream_next
install_begin:
    lea rdi,[r15+COUNT_FILE]
    lea rsi,[r15+STAGE]
    lea rdx,[rip+count_name]
    call join_path
    jc fail
    lea rdi,[r15+FRAME_FILE]
    lea rsi,[r15+STAGE]
    lea rdx,[rip+frame_name]
    call join_path
    jc fail
    lea rdi,[r15+COUNT_FILE]
    mov esi,193
    mov edx,384
    mov eax,2
    syscall
    test rax,rax
    js fail
    mov r8,rax
    mov edi,eax
    lea rsi,[rip+empty_count]
    mov edx,3
    mov eax,1
    syscall
    mov r9,rax
    mov rdi,r8
    mov eax,3
    syscall
    cmp r9,3
    jne fail

    lea rdi,[r15+PATH_LOWER]
    lea rsi,[r15+STAGE]
    lea rdx,[rip+lower_name]
    call join_path
    jc fail
    lea rdi,[r15+PACKER_PATH]
    lea rsi,[r15+STAGE]
    lea rdx,[rip+installer_name]
    call join_path
    jc fail

    // The pinned compiler's small ELF limit is not a limit on runtime
    // generator source. The freshly reconstructed lowerer and packer
    // bootstrap these two seeds into a source-built 1 MiB tape image.
    lea r12,[rip+runtime_jobs]
.runtime_next:
    mov eax,[r12]
    test eax,eax
    jz .lower_compiler
    lea rdx,[rip+labels_base]
    add rdx,rax
    lea rdi,[r15+SOURCE]
    mov rsi,[r15+ROOT]
    call join_path
    jc fail
    lea rax,[r15+SOURCE]
    mov [r15+CURRENT_SOURCE],rax
    call lower_current
    jc fail
    lea rdi,[r15+SEED_PATH]
    lea rsi,[r15+STAGE]
    lea rdx,[rip+tape_seed_name]
    call join_path
    jc fail
    call output_name
    jc fail
    lea rax,[r15+PACKER_PATH]
    mov [r15+ARGS],rax
    lea rax,[r15+SEED_PATH]
    mov [r15+ARGS+8],rax
    lea rax,[r15+FRAME_FILE]
    mov [r15+ARGS+16],rax
    mov qword ptr [r15+ARGS+24],0
    mov ebx,1
    call spawn
    jc fail_job
    lea rdi,[r15+FRAME_FILE]
    mov eax,87
    syscall
    test rax,rax
    jne fail
    lea rdi,[r15+SOURCE]
    lea rsi,[r15+OUTPUT]
    lea rdx,[rip+empty]
    call join_path
    jc fail
    mov eax,[r12+8]
    lea rdx,[rip+labels_base]
    add rdx,rax
    lea rdi,[r15+OUTPUT]
    lea rsi,[r15+STAGE]
    call join_path
    jc fail
    lea rax,[r15+SOURCE]
    mov [r15+ARGS],rax
    mov qword ptr [r15+ARGS+8],0
    mov ebx,1
    call spawn
    jc fail_job
    add r12,12
    jmp .runtime_next
.lower_compiler:
    lea rax,[r15+COMPILER_SOURCE]
    mov [r15+CURRENT_SOURCE],rax
    call lower_current
    jc fail
    lea r12,[rip+install_jobs]
.install_next:
    mov eax,[r12]
    test eax,eax
    jz finish_private
    lea rdx,[rip+labels_base]
    add rdx,rax
    lea rdi,[r15+SOURCE]
    lea rsi,[r15+STAGE]
    call join_path
    jc fail
    call output_name
    jc fail
    lea rax,[r15+PACKER_PATH]
    mov [r15+ARGS],rax
    lea rax,[r15+SOURCE]
    mov [r15+ARGS+8],rax
    lea rax,[r15+FRAME_FILE]
    mov [r15+ARGS+16],rax
    mov qword ptr [r15+ARGS+24],0
    mov ebx,1
    call spawn
    jc fail_job
    add r12,8
    jmp .install_next
finish_private:
    call clean_private
    jc fail
publish:
    mov edi,-100
    lea rsi,[r15+STAGE]
    mov edx,-100
    mov r10,[r15+DEST]
    mov r8d,1
    mov eax,316
    syscall
    test rax,rax
    jne fail
    xor edi,edi
    jmp exit_now

lower_current:
    lea rdi,[r15+OUTPUT]
    lea rsi,[r15+FRAME_FILE]
    lea rdx,[rip+empty]
    call join_path
    jc .no_lower
    lea rax,[r15+PATH_LOWER]
    mov [r15+ARGS],rax
    lea rax,[r15+STAGE]
    mov [r15+ARGS+8],rax
    mov rax,[r15+CURRENT_SOURCE]
    mov [r15+ARGS+16],rax
    lea rax,[r15+COUNT_FILE]
    mov [r15+ARGS+24],rax
    mov qword ptr [r15+ARGS+32],0
    mov ebx,2
    jmp spawn
.no_lower:
    stc
    ret

// Join bounded full prefix with an embedded suffix. Suffix always begins
// with '/' except the stage suffix, which follows the path directly.
// Caller may append 16 hex digits: reserve at least 32 spare bytes.
join_path:
    mov ecx,4032
.j_first:
    lodsb
    test al,al
    jz .j_second_start
    stosb
    dec ecx
    jz .j_bad
    jmp .j_first
.j_second_start:
    mov rsi,rdx
.j_second:
    lodsb
    test al,al
    jz .j_done
    stosb
    dec ecx
    jz .j_bad
    jmp .j_second
.j_done:
    mov byte ptr [rdi],0
    clc
    ret
.j_bad:
    stc
    ret
output_name:
    mov eax,[r12+4]
    lea rdx,[rip+labels_base]
    add rdx,rax
    lea rsi,[r15+STAGE]
    lea rdi,[r15+OUTPUT]
    jmp join_path

// Run the fixed child in a sanitized environment. For an emitter,
// open a fresh output and redirect stdout without shell expansion.
spawn:
    mov eax,57
    syscall
    test rax,rax
    js .spawn_bad
    jz .child
    mov [r15+PID],rax
.wait:
    mov rdi,[r15+PID]
    lea rsi,[r15+STATUS]
    xor edx,edx
    xor r10d,r10d
    mov eax,61
    syscall
    cmp rax,-4
    je .wait
    cmp rax,[r15+PID]
    jne .spawn_bad
    cmp dword ptr [r15+STATUS],0
    jne .spawn_bad
    cmp ebx,2
    je .spawn_ok
    lea rdi,[r15+OUTPUT]
    lea rsi,[r15+256]
    mov eax,6
    syscall
    test rax,rax
    jnz .spawn_bad
    mov eax,[r15+280]
    and eax,0170100
    cmp eax,0100100
    jne .spawn_bad
    cmp qword ptr [r15+304],64
    jbe .spawn_bad
    lea rdi,[r15+OUTPUT]
    xor esi,esi
    xor edx,edx
    mov eax,2
    syscall
    test rax,rax
    js .spawn_bad
    mov r8,rax
    mov edi,eax
    lea rsi,[r15+480]
    mov edx,4
    xor eax,eax
    syscall
    mov r9,rax
    mov rdi,r8
    mov eax,3
    syscall
    cmp r9,4
    jne .spawn_bad
    cmp dword ptr [r15+480],0x464c457f
    jne .spawn_bad
.spawn_ok:
    clc
    ret
.spawn_bad:
    stc
    ret
.child:
    test ebx,ebx
    jz .exec
    lea rdi,[r15+OUTPUT]
    mov esi,193
    mov edx,493
    mov eax,2
    syscall
    test rax,rax
    js .exec_fail
    cmp eax,1
    je .exec
    mov r8,rax
    mov edi,eax
    mov esi,1
    mov eax,33
    syscall
    cmp rax,1
    jne .exec_fail
    mov rdi,r8
    mov eax,3
    syscall
.exec:
    mov rdi,[r15+ARGS]
    lea rsi,[r15+ARGS]
    lea rdx,[r15+ENVS]
    mov eax,59
    syscall
.exec_fail:
    mov edi,126
    jmp exit_now

fail_job:
    // Status and a deterministic per-job name; never print arbitrary user paths.
    mov eax,[r12+4]
    lea rsi,[rip+labels_base]
    add rsi,rax
    xor edx,edx
.job_len:
    cmp byte ptr [rsi+rdx],0
    je .job_print
    inc edx
    jmp .job_len
.job_print:
    mov edi,2
    mov eax,1
    syscall
fail:
    cmp byte ptr [r15+LIVE],0
    je fail_no_stage
    lea r12,[rip+compile_jobs]
    call unlink_jobs
    lea r12,[rip+emit_jobs]
    call unlink_jobs
    lea r12,[rip+stream_jobs]
    call unlink_jobs
    lea r12,[rip+install_jobs]
    call unlink_jobs
    lea r12,[rip+runtime_cleanup]
    call unlink_jobs
    call clean_private
    lea rdi,[r15+STAGE]
    mov eax,84
    syscall
fail_no_stage:
    lea rsi,[rip+fail_msg]
    mov edx,fail_end-fail_msg
    mov edi,2
    mov eax,1
    syscall
    mov edi,1
    jmp exit_now
clean_private:
    xor r8d,r8d
    cmp byte ptr [r15+COUNT_FILE],0
    je .try_frame
    lea rdi,[r15+COUNT_FILE]
    mov eax,87
    syscall
    test rax,rax
    jz .try_frame
    cmp rax,-2
    je .try_frame
    inc r8d
.try_frame:
    cmp byte ptr [r15+FRAME_FILE],0
    je .clean_done
    lea rdi,[r15+FRAME_FILE]
    mov eax,87
    syscall
    test rax,rax
    jz .clean_done
    cmp rax,-2
    je .clean_done
    inc r8d
.clean_done:
    test r8d,r8d
    jnz .clean_error
    clc
    ret
.clean_error:
    stc
    ret
unlink_jobs:
    cmp dword ptr [r12],0
    je .unlink_done
    call output_name
    jc .unlink_step
    lea rdi,[r15+OUTPUT]
    mov eax,87
    syscall
.unlink_step:
    add r12,8
    jmp unlink_jobs
.unlink_done:
    ret
usage:
    lea rsi,[rip+usage_msg]
    mov edx,usage_end-usage_msg
    mov edi,2
    mov eax,1
    syscall
    mov edi,2
exit_now:
    mov eax,60
    syscall
env_path: .asciz "PATH=/nonexistent"
count_name: .asciz "/.binding-count"
frame_name: .asciz "/.compiler-machine"
compiler_source: .asciz "/source/compiler.cao"
lower_name: .asciz "/cao-lower-x64"
installer_name: .asciz "/cao-install-compiler"
tape_seed_name: .asciz "/cao-tape-seed"
empty: .byte 0
empty_count: .byte 0,0,0xa3
suffix: .asciz ".cao-stage."
hex: .ascii "0123456789abcdef"
fail_msg: .ascii ": SDK reconstruction failed; destination not published\n"
fail_end:
.ifdef CAO_WORKSPACE_REBUILD
usage_msg: .ascii "usage: cao-workspace-rebuild ABS_COMPILER ABS_SOURCE_ROOT ABS_NEW_OUTPUT\n"
.else
usage_msg: .ascii "usage: cao-sdk-rebuild ABS_COMPILER ABS_SOURCE_ROOT ABS_NEW_SDK\n"
.endif
usage_end:

labels_base:
 .byte 0
s0: .asciz "/source/compiler.cao"
s1: .asciz "/cao"
s2: .asciz "/source/tools/abi-validate.cao"
s3: .asciz "/abi-validate"
s4: .asciz "/source/tools/elf-object-pack.cao"
s5: .asciz "/elf-object-pack"
s6: .asciz "/source/tools/elf-rx-write.cao"
s7: .asciz "/elf-rx-write"
s8: .asciz "/source/tools/native-binding-lex.cao"
s9: .asciz "/native-binding-lex"
s10: .asciz "/source/tools/native-binding-match.cao"
s11: .asciz "/native-binding-match"
s12: .asciz "/source/tools/native-binding-table.cao"
s13: .asciz "/native-binding-table"
s14: .asciz "/source/tools/native-binding-types.cao"
s15: .asciz "/native-binding-types"
s16: .asciz "/source/tools/native-lock-compare.cao"
s17: .asciz "/native-lock-compare"
s18: .asciz "/source/tools/native-loop-layout.cao"
s19: .asciz "/native-loop-layout"
s20: .asciz "/source/tools/native-primitive-fold.cao"
s21: .asciz "/native-primitive-fold"
s22: .asciz "/source/tools/native-provider-elf-header.cao"
s23: .asciz "/native-provider-elf-header"
s24: .asciz "/source/tools/native-provider-elf-rela.cao"
s25: .asciz "/native-provider-elf-rela"
s26: .asciz "/source/tools/native-provider-elf-sections.cao"
s27: .asciz "/native-provider-elf-sections"
s28: .asciz "/source/tools/native-provider-elf-symbols.cao"
s29: .asciz "/native-provider-elf-symbols"
s30: .asciz "/source/tools/native-seed-identity.cao"
s31: .asciz "/native-seed-identity"
s32: .asciz "/source/tools/native-slot-write.cao"
s33: .asciz "/native-slot-write"
s34: .asciz "/source/tools/native-source-decode.cao"
s35: .asciz "/native-source-decode"
s36: .asciz "/source/tools/native-structure.cao"
s37: .asciz "/native-structure"
s38: .asciz "/source/tools/native-x64-app-code.cao"
s39: .asciz "/native-x64-app-code"
s40: .asciz "/source/tools/provider-hex.cao"
s41: .asciz "/provider-hex"
s42: .asciz "/source/tools/rel32-patch.cao"
s43: .asciz "/rel32-patch"
s44: .asciz "/source/tools/section-layout.cao"
s45: .asciz "/section-layout"
s46: .asciz "/source/tools/sha256-block-driver-matrix.cao"
s47: .asciz "/sha256-block-driver-matrix"
s48: .asciz "/source/tools/sha256-digestbytes.cao"
s49: .asciz "/sha256-digestbytes"
s50: .asciz "/source/tools/sha256-framepad-u24.cao"
s51: .asciz "/sha256-framepad-u24"
s52: .asciz "/source/tools/sha256-wordframe.cao"
s53: .asciz "/sha256-wordframe"
s54: .asciz "/source/tools/static-object-lock-verify.cao"
s55: .asciz "/static-object-lock-verify"
s56: .asciz "/source/tools/symbol-resolve.cao"
s57: .asciz "/symbol-resolve"
s58: .asciz "/source/runtime/linux-x64-tape-seed.cao"
s59: .asciz "/emit-tape-seed"
s60: .asciz "/source/runtime/linux-x64-bound-seed.cao"
s61: .asciz "/emit-bound-seed"
s62: .asciz "/source/runtime/linux-x64-cli-seed.cao"
s63: .asciz "/emit-cli-seed"
s64: .asciz "/source/runtime/linux-x64-image-seed.cao"
s65: .asciz "/emit-image-seed"
s66: .asciz "/source/runtime/linux-x64-sdk-rebuild.cao"
s67: .asciz "/emit-sdk-rebuild"
s68: .asciz "/cao-tape-seed"
s69: .asciz "/cao-bound-seed"
s70: .asciz "/cao-cli-seed"
s71: .asciz "/cao-image-seed"
s72: .asciz "/cao-sdk-rebuild"
s73: .asciz "/source/runtime/linux-x64-lower.cao"
s74: .asciz "/emit-lower-x64"
s75: .asciz "/cao-lower-x64"
s76: .asciz "/source/runtime/linux-x64-install-compiler.cao"
s77: .asciz "/emit-install-compiler"
s78: .asciz "/cao-install-compiler"
s79: .asciz "/cao-file-compiler"
s80: .asciz "/cao-image-compiler"
s81: .asciz "/source/runtime/linux-x64-sha-driver.cao"
s82: .asciz "/emit-sha-driver"
s83: .asciz "/cao-sha256"
s84: .asciz "/source/runtime/linux-x64-finalize-image.cao"
s85: .asciz "/emit-finalize-image"
s86: .asciz "/cao-finalize-image"
s87: .asciz "/source/runtime/linux-x64-provider-frames.cao"
s88: .asciz "/emit-provider-frames"
s89: .asciz "/cao-object-frames"
s90: .asciz "/source/runtime/linux-x64-abi-envelope.cao"
s91: .asciz "/emit-abi-envelope"
s92: .asciz "/cao-abi-envelope"
s93: .asciz "/source/runtime/linux-x64-provider-compose.cao"
s94: .asciz "/emit-provider-compose"
s95: .asciz "/cao-provider-compose"
s96: .asciz "/source/runtime/linux-x64-provider-entry.cao"
s97: .asciz "/emit-provider-entry"
s98: .asciz "/cao-provider-entry"
s99: .asciz "/source/runtime/linux-x64-provider-reloc-plan.cao"
s100: .asciz "/emit-provider-reloc-plan"
s101: .asciz "/cao-provider-reloc-plan"
s102: .asciz "/source/runtime/linux-x64-provider-owner.cao"
s103: .asciz "/emit-provider-owner"
s104: .asciz "/cao-provider-owner"
s105: .asciz "/source/runtime/linux-x64-abi-records.cao"
s106: .asciz "/emit-abi-records"
s107: .asciz "/cao-abi-records"
s108: .asciz "/source/runtime/linux-x64-bound-schedule.cao"
s109: .asciz "/emit-bound-schedule"
s110: .asciz "/cao-bound-schedule"
s111: .asciz "/source/runtime/linux-x64-front-data.cao"
s112: .asciz "/emit-front-data"
s113: .asciz "/cao-front-data"
s114: .asciz "/source/runtime/linux-x64-query-plan.cao"
s115: .asciz "/emit-query-plan"
s116: .asciz "/cao-query-plan"
s117: .asciz "/source/runtime/linux-x64-record-reader.cao"
s118: .asciz "/emit-record-reader"
s119: .asciz "/cao-record-reader"
s120: .asciz "/source/runtime/linux-x64-abi-keys.cao"
s121: .asciz "/emit-abi-keys"
s122: .asciz "/cao-abi-keys"
s123: .asciz "/source/runtime/linux-x64-binding-shape.cao"
s124: .asciz "/emit-binding-shape"
s125: .asciz "/cao-binding-shape"
s126: .asciz "/source/runtime/linux-x64-query-source.cao"
s127: .asciz "/emit-query-source"
s128: .asciz "/cao-query-source"
s129: .asciz "/source/runtime/linux-x64-bound-two.cao"
s131: .asciz "/cao-bound-two"
s132: .asciz "/source/runtime/linux-x64-two-object.cao"
s133: .asciz "/emit-two-object"
s134: .asciz "/cao-two-object"
s135: .asciz "/source/runtime/linux-x64-archive.cao"
s136: .asciz "/emit-archive"
s137: .asciz "/cao-archive"
.ifndef CAO_WORKSPACE_REBUILD
s138: .asciz "/source/tools/native-source-ir.cao"
s139: .asciz "/native-source-ir"
s140: .asciz "/source/tools/native-source-plan.cao"
s141: .asciz "/native-source-plan"
lstream_src: .asciz "/source/runtime/linux-x64-workspace-stream.cao"
lstream_emit: .asciz "/emit-workspace-stream"
lstream_tool: .asciz "/cao-workspace-stream"
.endif
.ifdef CAO_WORKSPACE_REBUILD
w0: .asciz "/source/tools/workspace-lock-write.cao"
w1: .asciz "/lock-write"
w2: .asciz "/source/tools/workspace-lock-compare.cao"
w3: .asciz "/lock-compare"
w4: .asciz "/source/tools/workspace-effects-check.cao"
w5: .asciz "/effects"
w6: .asciz "/source/tools/workspace-version-match.cao"
w7: .asciz "/versions"
w8: .asciz "/source/tools/workspace-graph-peel.cao"
w9: .asciz "/graph"
w10: .asciz "/source/tools/workspace-compose.cao"
w11: .asciz "/compose"
w12: .asciz "/source/tools/workspace-deps-scan.cao"
w13: .asciz "/deps-scan"
w14: .asciz "/source/runtime/linux-x64-workspace-rebuild.cao"
w15: .asciz "/emit-workspace-rebuild"
w16: .asciz "/cao-workspace-rebuild"
w17: .asciz "/source/runtime/linux-x64-workspace-solve.cao"
w18: .asciz "/emit-workspace-solve"
w19: .asciz "/cao-workspace-solve"
w20: .asciz "/source/runtime/linux-x64-workspace-registry.cao"
w21: .asciz "/emit-workspace-registry"
w22: .asciz "/cao-workspace-registry"
w23: .asciz "/source/runtime/linux-x64-workspace-replay.cao"
w24: .asciz "/emit-workspace-replay"
w25: .asciz "/cao-workspace-replay"
w26: .asciz "/source/runtime/linux-x64-workspace-build.cao"
w28: .asciz "/cao-workspace-build"
w29: .asciz "/source/runtime/linux-x64-workspace-range.cao"
w30: .asciz "/emit-workspace-range"
w31: .asciz "/cao-workspace-range"
w32: .asciz "/source/runtime/linux-x64-workspace-integrity.cao"
w33: .asciz "/emit-workspace-integrity"
w34: .asciz "/cao-integrity"
w35: .asciz "/source/runtime/linux-x64-package-pack.cao"
w36: .asciz "/emit-package-pack"
w37: .asciz "/cao-package-pack"
w38: .asciz "/source/runtime/linux-x64-workspace-stream.cao"
w39: .asciz "/emit-workspace-stream"
w40: .asciz "/cao-workspace-stream"
.endif
.balign 4
compile_jobs:
.ifdef CAO_WORKSPACE_REBUILD
 .long s0-labels_base,s1-labels_base
 .long w0-labels_base,w1-labels_base
 .long w2-labels_base,w3-labels_base
 .long w4-labels_base,w5-labels_base
 .long w6-labels_base,w7-labels_base
 .long w8-labels_base,w9-labels_base
 .long w10-labels_base,w11-labels_base
 .long w12-labels_base,w13-labels_base
 .long w14-labels_base,w15-labels_base
 .long w17-labels_base,w18-labels_base
 .long w20-labels_base,w21-labels_base
 .long w38-labels_base,w39-labels_base
 .long w32-labels_base,w33-labels_base
 .long w35-labels_base,w36-labels_base
.else
 .long s0-labels_base,s1-labels_base
 .long s2-labels_base,s3-labels_base
 .long s4-labels_base,s5-labels_base
 .long s6-labels_base,s7-labels_base
 .long s8-labels_base,s9-labels_base
 .long s10-labels_base,s11-labels_base
 .long s12-labels_base,s13-labels_base
 .long s14-labels_base,s15-labels_base
 .long s16-labels_base,s17-labels_base
 .long s18-labels_base,s19-labels_base
 .long s20-labels_base,s21-labels_base
 .long s22-labels_base,s23-labels_base
 .long s24-labels_base,s25-labels_base
 .long s26-labels_base,s27-labels_base
 .long s28-labels_base,s29-labels_base
 .long s30-labels_base,s31-labels_base
 .long s32-labels_base,s33-labels_base
 .long s34-labels_base,s35-labels_base
 .long s36-labels_base,s37-labels_base
 .long s38-labels_base,s39-labels_base
 .long s40-labels_base,s41-labels_base
 .long s42-labels_base,s43-labels_base
 .long s44-labels_base,s45-labels_base
 .long s46-labels_base,s47-labels_base
 .long s48-labels_base,s49-labels_base
 .long s50-labels_base,s51-labels_base
 .long s52-labels_base,s53-labels_base
 .long s54-labels_base,s55-labels_base
 .long s56-labels_base,s57-labels_base
 .long s58-labels_base,s59-labels_base
 .long s62-labels_base,s63-labels_base
 .long s66-labels_base,s67-labels_base
 .long s73-labels_base,s74-labels_base
 .long s76-labels_base,s77-labels_base
 .long s81-labels_base,s82-labels_base
 .long s84-labels_base,s85-labels_base
 .long s87-labels_base,s88-labels_base
 .long s90-labels_base,s91-labels_base
 .long s93-labels_base,s94-labels_base
 .long s96-labels_base,s97-labels_base
 .long s99-labels_base,s100-labels_base
 .long s102-labels_base,s103-labels_base
 .long s105-labels_base,s106-labels_base
 .long s108-labels_base,s109-labels_base
 .long s111-labels_base,s112-labels_base
 .long s114-labels_base,s115-labels_base
 .long s117-labels_base,s118-labels_base
 .long s120-labels_base,s121-labels_base
 .long s123-labels_base,s124-labels_base
 .long s126-labels_base,s127-labels_base
 .long lstream_src-labels_base,lstream_emit-labels_base
 .long s132-labels_base,s133-labels_base
 .long s135-labels_base,s136-labels_base
 .long s138-labels_base,s139-labels_base
 .long s140-labels_base,s141-labels_base
.endif
 .long 0,0
.balign 4
emit_jobs:
.ifdef CAO_WORKSPACE_REBUILD
 .long w15-labels_base,w16-labels_base
 .long w18-labels_base,w19-labels_base
 .long w21-labels_base,w22-labels_base
 .long w39-labels_base,w40-labels_base
 .long w33-labels_base,w34-labels_base
 .long w36-labels_base,w37-labels_base
.else
 .long s59-labels_base,s68-labels_base
 .long s63-labels_base,s70-labels_base
 .long s67-labels_base,s72-labels_base
 .long s74-labels_base,s75-labels_base
 .long s77-labels_base,s78-labels_base
 .long s82-labels_base,s83-labels_base
 .long s85-labels_base,s86-labels_base
 .long s88-labels_base,s89-labels_base
 .long s91-labels_base,s92-labels_base
 .long s94-labels_base,s95-labels_base
 .long s97-labels_base,s98-labels_base
 .long s100-labels_base,s101-labels_base
 .long s103-labels_base,s104-labels_base
 .long s106-labels_base,s107-labels_base
 .long s109-labels_base,s110-labels_base
 .long s112-labels_base,s113-labels_base
 .long s115-labels_base,s116-labels_base
 .long s118-labels_base,s119-labels_base
 .long s121-labels_base,s122-labels_base
 .long s124-labels_base,s125-labels_base
 .long s127-labels_base,s128-labels_base
 .long lstream_emit-labels_base,lstream_tool-labels_base
 .long s133-labels_base,s134-labels_base
 .long s136-labels_base,s137-labels_base
.endif
 .long 0,0
stream_jobs:
.ifdef CAO_WORKSPACE_REBUILD
 .long w26-labels_base,w28-labels_base
 .long w23-labels_base,w25-labels_base
 .long w29-labels_base,w31-labels_base
.else
 .long s129-labels_base,s131-labels_base
.endif
 .long 0,0
.balign 4
install_jobs:
.ifndef CAO_WORKSPACE_REBUILD
 .long s70-labels_base,s79-labels_base
 .long s71-labels_base,s80-labels_base
.endif
 .long 0,0
runtime_jobs:
.ifndef CAO_WORKSPACE_REBUILD
 .long s60-labels_base,s61-labels_base,s69-labels_base
 .long s64-labels_base,s65-labels_base,s71-labels_base
.endif
 .long 0,0,0
runtime_cleanup:
.ifndef CAO_WORKSPACE_REBUILD
 .long s60-labels_base,s61-labels_base
 .long s60-labels_base,s69-labels_base
 .long s64-labels_base,s65-labels_base
 .long s64-labels_base,s71-labels_base
.endif
 .long 0,0
