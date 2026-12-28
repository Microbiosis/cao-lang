/* SPDX-License-Identifier: MIT */
.option norelax
.option rvc
.text
.p2align 1
    c.nop
#ifdef UNUSED
.globl rvc_unused
.type rvc_unused,%function
rvc_unused:
    c.jr ra
.size rvc_unused,.-rvc_unused
#else
.globl provider_extra
.type provider_extra,%function
provider_extra:
    c.addi a0,10
    c.jr ra
.size provider_extra,.-provider_extra
#endif
