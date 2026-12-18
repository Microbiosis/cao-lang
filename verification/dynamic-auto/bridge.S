// SPDX-License-Identifier: MIT
.text
.p2align 4
.globl cao_test_bias
.type cao_test_bias,@function
cao_test_bias:
    // The sample provider has an internal EAX convention. Adapt it to the
    // platform C ABI; no ELF import thunk or dynamic marker is present here.
    push %r8
    push %r9
    sub $8,%rsp
    mov %eax,%edi
    call cao_external_bias
    add $8,%rsp
    pop %r9
    pop %r8
    ret
