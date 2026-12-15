/* SPDX-License-Identifier: MIT */
#include "cao-image-layout.h"
#ifdef _WIN32
.section .text$zcao,"xr"
#else
.section .text.cao_payload,"ax",@progbits
#endif
.balign 32
.globl cao_image_slot
cao_image_slot:
.ascii CAO_IMAGE_SIGNATURE
.zero 16
.globl cao_image_entry
cao_image_entry:
.fill CAO_IMAGE_SLOT-CAO_IMAGE_HEADER,1,0xcc
#ifndef _WIN32
.section .note.GNU-stack,"",@progbits
#endif
