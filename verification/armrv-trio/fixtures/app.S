/* SPDX-License-Identifier: MIT */
.text
.p2align 2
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
    adr x3,std_delta
    ldrsw x4,[x3]
    add x4,x3,x4
    blr x4
    cbnz w1,2f
    adr x3,ext_delta
    ldrsw x4,[x3]
    add x4,x3,x4
    blr x4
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
.p2align 2
std_delta:
.reloc std_delta,R_AARCH64_PREL32,cao_number_uadd
.word 0
ext_delta:
.reloc ext_delta,R_AARCH64_PREL32,provider
.word 0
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
    bne a0,t0,96
    lhu a0,0(sp)
    lhu a1,2(sp)
.Lstd:
    auipc t0,0
    addi t0,t0,104  # std_delta minus .Lstd
    lw t1,0(t0)
    add t0,t0,t1
    jalr ra,t0,0
    bnez a1,72
.Lext:
    auipc t0,0
    addi t0,t0,84   # ext_delta minus .Lext
    lw t1,0(t0)
    add t0,t0,t1
    jalr ra,t0,0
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
.p2align 2
std_delta:
.reloc std_delta,R_RISCV_32_PCREL,cao_number_uadd
.word 0
ext_delta:
.reloc ext_delta,R_RISCV_32_PCREL,provider
.word 0
#endif
.size _start,.-_start
