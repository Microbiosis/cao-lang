// SPDX-License-Identifier: MIT
.data
.p2align 3
.globl dispatch_pc64,dispatch_pc32
dispatch_pc64:
    .quad cao_test_bias - .
dispatch_pc32:
    .long cao_ro_bias - .
