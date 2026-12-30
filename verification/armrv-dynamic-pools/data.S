// SPDX-License-Identifier: MIT
#ifndef SIZE
#define SIZE 8193
#endif
// Symbol sizes are exact; the actual accessed cell is the last aligned word.
#define LAST (((SIZE-4)/4)*4)
.section .rodata.wide,"a",@progbits
.p2align 4
.globl wide_ro
.type wide_ro,%object
wide_ro:
.zero LAST
#ifndef RO_VALUE
#define RO_VALUE 7
#endif
.word RO_VALUE
.zero SIZE-LAST-4
.size wide_ro,.-wide_ro
.section .data.wide,"aw",@progbits
.p2align 5
.globl wide_rw
.type wide_rw,%object
wide_rw:
.zero LAST
.word 23
.zero SIZE-LAST-4
.size wide_rw,.-wide_rw
.section .bss.wide,"aw",@nobits
.p2align 6
.globl wide_bss
.type wide_bss,%object
wide_bss:
.zero SIZE
.size wide_bss,.-wide_bss
