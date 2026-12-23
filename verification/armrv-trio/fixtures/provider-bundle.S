/* SPDX-License-Identifier: MIT
   Independently assembled object members with actual named calls.
   Each member is a distinct ELF object; entry provider owns the ABI. */
#if defined(__riscv)
.option norelax
.option norvc
#endif
.text
.p2align 2
#if defined(ENTRY)
/* Explicit unique entry and callee (or LEAF) for scalable chain fixtures. */
#elif PART==0
#define ENTRY provider
#define CALLEE helper1
#elif PART==1
#define ENTRY helper1
#if CHAIN==2
#define LEAF 3
#else
#define CALLEE helper2
#endif
#elif PART==2
#define ENTRY helper2
#if CHAIN==3
#define LEAF 3
#else
#define CALLEE helper3
#endif
#elif PART==3
#define ENTRY helper3
#if CHAIN==4
#define LEAF 3
#else
#define CALLEE helper4
#endif
#elif PART==4
#define ENTRY helper4
#if CHAIN==5
#define LEAF 3
#else
#define CALLEE helper5
#endif
#elif PART==5
#define ENTRY helper5
#define LEAF 3
#endif
.globl ENTRY
.type ENTRY,%function
ENTRY:
#if defined(__aarch64__)
#ifdef LEAF
    add w0,w0,#LEAF
    ret
#else
    stp x19,x30,[sp,#-16]!
    bl CALLEE
    add w0,w0,#1
    ldp x19,x30,[sp],#16
    ret
#endif
#else
#ifdef LEAF
    addi a0,a0,LEAF
    ret
#else
    addi sp,sp,-16
    sd ra,8(sp)
    jal ra,CALLEE
    addi a0,a0,1
    ld ra,8(sp)
    addi sp,sp,16
    ret
#endif
#endif
.size ENTRY,.-ENTRY
