// SPDX-License-Identifier: MIT
.intel_syntax noprefix
.text
.global cao_spark_provider
.p2align 4
cao_spark_provider:
.Lspark:
    lea r11,[rip+.Lspark]
    test r11b,15
    jnz bad_spark_alignment
    mov r10,[rsp+8]
    cmp di,43
    jne wrong
    cmp si,1
    jne wrong
    cmp rcx,3
    jne wrong
    cmp byte ptr [rdx],2
    jne wrong
    movzx eax,word ptr [rdx+1]
    cmp eax,21844
    ja overflow
    call cao_test_bias
    mov byte ptr [r8],2
    mov word ptr [r8+1],ax
    mov qword ptr [r9],3
finish:
    xor eax,eax
    ret
wrong:
    mov word ptr [r10],1
    jmp finish
overflow:
    mov word ptr [r10],6
    jmp finish
.global cao_post_bias
cao_post_bias:
    lea eax,[rax+rax*2+2]
    ret
bad_spark_alignment:
    ud2
.section .rodata,"a",@progbits
.global cao_ro_bias
.type cao_ro_bias,@object
.p2align 4
cao_ro_bias:
    .long 3
.size cao_ro_bias, .-cao_ro_bias
