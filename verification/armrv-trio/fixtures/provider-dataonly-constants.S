/* SPDX-License-Identifier: MIT */
.section .rodata.bias,"a",@progbits
.p2align 4
.globl cao_provider_bias
.type cao_provider_bias,%object
cao_provider_bias: .word 23,3
.size cao_provider_bias,.-cao_provider_bias
.type provider_state,%object
.section .rodata.pointer,"a",@progbits
.p2align 2
.globl provider_ptr
.type provider_ptr,%object
provider_ptr:
#if defined(__aarch64__)
.reloc provider_ptr,R_AARCH64_PREL32,provider_state
#else
.reloc provider_ptr,R_RISCV_32_PCREL,provider_state
#endif
.word 0
.size provider_ptr,.-provider_ptr
