// SPDX-License-Identifier: MIT
#ifndef SIZE
#define SIZE 8193
#endif
#ifndef PAD
#define PAD 8192
#endif
#ifndef CELL
#define CELL (((SIZE-4)/4)*4)
#endif
#if defined(__riscv)
.option norelax
.option norvc
#endif
.text
.p2align 2
.globl provider
.type provider,%function
provider:
#if defined(__aarch64__)
#ifdef RANGE_BAD
    tbz w0,#0,far_work
    ret
#else
    b far_work
#endif
#else
#ifdef LONG_CALL
    tail far_work
#else
    jal zero,far_work
#endif
#endif
.size provider,.-provider
.section .text.padding,"ax",@progbits
.p2align 2
.zero PAD
.section .text.far,"ax",@progbits
.p2align 2
.globl far_work
.type far_work,%function
far_work:
#if defined(__aarch64__)
    adrp x9,wide_ro+CELL
#ifdef PAIR_BAD
    .zero 65536
#endif
    ldr w10,[x9,:lo12:wide_ro+CELL]
    add w0,w0,w10
    adrp x9,wide_rw+CELL
    add x9,x9,:lo12:wide_rw+CELL
    ldr w10,[x9]
    add w0,w0,w10
    add w10,w10,#1
    str w10,[x9]
    ldr w10,[x9]
    add w0,w0,w10
    adrp x9,wide_bss+CELL
    add x9,x9,:lo12:wide_bss+CELL
    ldr w10,[x9]
    add w0,w0,w10
    mov w10,#13
    str w10,[x9]
    ldr w10,[x9]
    add w0,w0,w10
    uxth w0,w0
    ret
#else
1:  auipc t0,%pcrel_hi(wide_ro+CELL)
#ifdef PAIR_BAD
    .zero 65536
#endif
    lw t1,%pcrel_lo(1b)(t0)
    add a0,a0,t1
2:  auipc t0,%pcrel_hi(wide_rw+CELL)
    addi t0,t0,%pcrel_lo(2b)
    lw t1,0(t0)
    add a0,a0,t1
    addi t1,t1,1
    sw t1,0(t0)
    lw t1,0(t0)
    add a0,a0,t1
3:  auipc t0,%pcrel_hi(wide_bss+CELL)
    addi t0,t0,%pcrel_lo(3b)
    lw t1,0(t0)
    add a0,a0,t1
    li t1,13
    sw t1,0(t0)
    lw t1,0(t0)
    add a0,a0,t1
    slli a0,a0,48
    srli a0,a0,48
    ret
#endif
.size far_work,.-far_work
.type wide_ro,%object
.type wide_rw,%object
.type wide_bss,%object
#ifndef CROSS_DATA
#include "data.S"
#endif
