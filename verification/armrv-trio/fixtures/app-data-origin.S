/* SPDX-License-Identifier: MIT */
#if defined(__riscv)
.option norelax
.option norvc
#endif

.macro add_data sym, offset=0
#if defined(__aarch64__)
    adr x9,1f
    ldrsw x10,[x9]
    ldr w9,[x9,x10]
    add w0,w0,w9
    b 2f
1:  .reloc 1b,R_AARCH64_PREL32,\sym+\offset
#else
    auipc t0,0
    addi t0,t0,28
    lw t1,0(t0)
    add t0,t0,t1
    lwu t1,0(t0)
    add a0,a0,t1
    jal zero,8
1:  .reloc 1b,R_RISCV_32_PCREL,\sym+\offset
#endif
    .word 0
2:
.endm

.type std_counter,%object
.type cao_provider_bias,%object
.section .text.calc,"ax",@progbits
.p2align 5
.globl app_helper
.type app_helper,%function
app_helper:
#if defined(__aarch64__)
    stp x19,x30,[sp,#-16]!
    bl cao_number_uadd
    ldp x19,x30,[sp],#16
    ret
#else
    addi sp,sp,-16
    sd ra,8(sp)
    jal ra,cao_number_uadd
    ld ra,8(sp)
    addi sp,sp,16
    ret
#endif
.size app_helper,.-app_helper
.section .text.entry,"ax",@progbits
.p2align 4
.globl _start
.type _start,%function
_start:
#if defined(__aarch64__)
    sub sp,sp,#16
    mov x0,#0
    mov x1,sp
    mov x2,#4
    mov x8,#63
    svc #0
    cmp x0,#4
    b.ne 1f
    ldrh w0,[sp]
    ldrh w1,[sp,#2]
    bl app_helper
    cbnz w1,2f
    bl provider
    bl provider_extra
    bl app_data
    strh w0,[sp]
    mov x0,#1
    mov x1,sp
    mov x2,#2
    mov x8,#64
    svc #0
    cmp x0,#2
    b.ne 1f
    mov x0,#0
    b 3f
1:  mov x0,#1
    b 3f
2:  mov x0,x1
3:  mov x8,#93
    svc #0
#else
    .option norelax
    .option norvc
    addi sp,sp,-16
    li a0,0
    mv a1,sp
    li a2,4
    li a7,63
    ecall
    li t0,4
    bne a0,t0,72
    lhu a0,0(sp)
    lhu a1,2(sp)
    jal ra,app_helper
    bnez a1,64
    jal ra,provider
    jal ra,provider_extra
    jal ra,app_data
    sh a0,0(sp)
    li a0,1
    mv a1,sp
    li a2,2
    li a7,64
    ecall
    li t0,2
    bne a0,t0,12
    li a0,0
    jal zero,16
1:  li a0,1
    jal zero,8
2:  mv a0,a1
3:  li a7,93
    ecall
#endif
.size _start,.-_start

.section .text.app_data,"ax",@progbits
.p2align 4
.globl app_data
.type app_data,%function
app_data:
    add_data app_const
    add_data std_counter
#if defined(__aarch64__)
    adr x9,1f
    ldrsw x10,[x9]
    add x9,x9,x10
    ldrsw x10,[x9]
    ldr w9,[x9,x10]
    add w0,w0,w9
    b 2f
1:  .reloc 1b,R_AARCH64_PREL32,app_ptr
#else
    auipc t0,0
    addi t0,t0,40
    lw t1,0(t0)
    add t0,t0,t1
    lw t1,0(t0)
    add t0,t0,t1
    lwu t1,0(t0)
    add a0,a0,t1
    jal zero,12
    nop
1:  .reloc 1b,R_RISCV_32_PCREL,app_ptr
#endif
    .word 0
2:
    ret
.size app_data,.-app_data
.section .rodata.app,"a",@progbits
.p2align 5
.globl app_const
.type app_const,%object
app_const: .word 2
.size app_const,.-app_const

.section .rodata.ptr,"a",@progbits
.p2align 2
.globl app_ptr
.type app_ptr,%object
app_ptr:
#if defined(__aarch64__)
.reloc app_ptr,R_AARCH64_PREL32,cao_provider_bias+4
#else
.reloc app_ptr,R_RISCV_32_PCREL,cao_provider_bias+4
#endif
.word 0
.size app_ptr,.-app_ptr
