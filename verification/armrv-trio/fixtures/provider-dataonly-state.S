/* SPDX-License-Identifier: MIT */
.section .data.provider,"aw",@progbits
.p2align 4
.globl provider_state
.type provider_state,%object
provider_state: .word 11
.size provider_state,.-provider_state
.section .bss.provider,"aw",@nobits
.p2align 6
.globl provider_zero
.type provider_zero,%object
provider_zero: .zero 4
.size provider_zero,.-provider_zero
