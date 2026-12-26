/* SPDX-License-Identifier: MIT */
.text
.p2align 2
.globl conditional_far_probe
.type conditional_far_probe,%function
conditional_far_probe:
    tbz wzr,#0,std_extra
    brk #0
.size conditional_far_probe,.-conditional_far_probe
