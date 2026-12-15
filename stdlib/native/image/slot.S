/* SPDX-License-Identifier: MIT */
#ifdef _WIN32
.section .text$zcao,"xr"
#else
.section .text.cao_payload,"ax",@progbits
#endif
.balign 32
.globl cao_image_slot
cao_image_slot:
.ascii "CAOIMGX64V1:::::"
.zero 16
.globl cao_image_entry
cao_image_entry:
.fill 1048576-32,1,0xcc
#ifndef _WIN32
.section .note.GNU-stack,"",@progbits
#endif
