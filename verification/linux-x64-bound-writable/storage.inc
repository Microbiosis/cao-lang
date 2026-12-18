// SPDX-License-Identifier: MIT
.data
.p2align 2
.globl mutable_initial
mutable_initial:
    .long 7
.bss
.p2align 2
.skip 4096
.globl mutable_zero
mutable_zero:
    .zero 4
