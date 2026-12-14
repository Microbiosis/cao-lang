.option norvc
.option norelax
.text
.globl entry
entry:
 li s5,0
 lla s10,entry
 call files
 li s2,65536
 mv a1,s2
 call alloc
 mv s1,a0
 srli t0,s2,1
 add s0,s1,t0
 j prepare
alloc:
 li a0,0
 li a2,3
 li a3,34
 li a4,-1
 li a5,0
 li a7,222
 ecall
 bltz a0,bad
 ret
.org 0x100
right:
 add s0,s0,t6
 add t0,s1,s2
 bgeu s0,t0,grow_right
 ret
.org 0x120
left:
 sub s0,s0,t6
 bltu s0,s1,grow_left
 ret
grow_right:
 li s6,0
 j grow
grow_left:
 mv s6,s2
grow:
 mv s8,ra
 slli a1,s2,1
 bleu a1,s2,bad
 call alloc
 mv s7,a0
 add t0,s7,s6
 mv t1,s1
 add t2,s1,s2
1:
 ld t3,0(t1)
 sd t3,0(t0)
 addi t0,t0,8
 addi t1,t1,8
 bltu t1,t2,1b
 sub s0,s0,s1
 add s0,s0,s6
 add s0,s0,s7
 mv a0,s1
 mv a1,s2
 li a7,215
 ecall
 mv s1,s7
 slli s2,s2,1
 jr s8
.org 0x1c0
add_cell:
 lbu t0,0(s0)
 add t0,t0,t6
 sb t0,0(s0)
 ret
sub_cell:
 lbu t0,0(s0)
 sub t0,t0,t6
 sb t0,0(s0)
 ret
.org 0x200
input:
 j buf_input
.org 0x280
output:
 j buf_output
.org 0x300
decimal:
 jal t4,flush
 addi sp,sp,-16
 addi a1,sp,15
 li t0,10
 sb t0,0(a1)
 lbu t1,0(s0)
1:
 remu t2,t1,t0
 divu t1,t1,t0
 addi t2,t2,48
 addi a1,a1,-1
 sb t2,0(a1)
 bnez t1,1b
 addi a2,sp,16
 sub a2,a2,a1
 lw a0,8(s5)
 li a7,64
 ecall
 addi sp,sp,16
 bne a0,a2,bad
 ret
.org 0x380
open:
 lbu t0,0(s0)
 bnez t0,stay
 j jump
.org 0x3c0
close:
 lbu t0,0(s0)
 beqz t0,stay
jump:
 addi t0,ra,-12
 sub t0,t0,s4
 srli t0,t0,1
 add t0,s3,t0
 ld t0,0(t0)
 jr t0
stay:
 ret
.org 0x440
prepare:
 li a1,262144
 call alloc
 mv s3,a0
 lla s4,code_start
 mv t0,s4
 li t1,524288
 add t1,t1,s4
 mv t2,sp
 li t3,0x11100013
 li t4,0x11200013
 li t5,0x11300013
1:
 bgeu t0,t1,bad
 lw t6,0(t0)
 beq t6,t5,4f
 bne t6,t3,2f
 addi sp,sp,-16
 sd t0,0(sp)
 j 3f
2:
 bne t6,t4,3f
 beq sp,t2,bad
 ld a0,0(sp)
 addi sp,sp,16
 sub a1,a0,s4
 srli a1,a1,1
 add a1,a1,s3
 addi a2,t0,16
 sd a2,0(a1)
 sub a1,t0,s4
 srli a1,a1,1
 add a1,a1,s3
 addi a2,a0,16
 sd a2,0(a1)
3:
 addi t0,t0,16
 j 1b
4:
 bne sp,t2,bad
 jr s4
.org 0x600
ok:
 ld t0,16(s5)
 beqz t0,1f
 ld t0,24(s5)
 li t1,529920
 bne t0,t1,bad
 jal t4,flush
1:
 li a0,0
 li a7,93
 ecall
 unimp
.org 0x640
bad:
 j failure
.org 0x680
files:
 mv s8,ra
 li a1,12288
 call alloc
 mv s5,a0
 li t0,1
 sw t0,8(s5)
 ld t1,0(sp)
 beq t1,t0,3f
 addi s6,sp,16
 li s7,4
 li t0,3
 beq t1,t0,2f
 li t0,4
 bne t1,t0,bad
 ld t2,0(s6)
 lla t3,win64
 call same
 li s7,1
 bnez a0,1f
 lla t3,x64
 call same
 li s7,2
 bnez a0,1f
 lla t3,arm64
 call same
 li s7,3
 bnez a0,1f
 lla t3,rv64
 call same
 li s7,4
 beqz a0,bad
1:
 addi s6,s6,8
2:
 ld a1,0(s6)
 li a0,-100
 li a2,0
 li a3,0
 li a7,56
 ecall
 bltz a0,bad
 sw a0,0(s5)
 ld a1,8(s6)
 li a0,-100
 li a2,193
 li a3,493
 li a7,56
 ecall
 bltz a0,bad
 sw a0,8(s5)
 ld t0,8(s6)
 sd t0,16(s5)
 sb s7,32(s5)
3:
 jr s8
same:
 mv t4,t2
1:
 lbu t5,0(t4)
 lbu t6,0(t3)
 bne t5,t6,2f
 addi t4,t4,1
 addi t3,t3,1
 bnez t5,1b
 li a0,1
 ret
2:
 li a0,0
 ret
failure:
 beqz s5,1f
 ld a1,16(s5)
 beqz a1,1f
 li a0,-100
 li a2,0
 li a7,35
 ecall
1:
 li a0,2
 lla a1,hint
 li a2,61
 li a7,64
 ecall
 li a0,2
 li a7,93
 ecall
 unimp
win64: .asciz "win64"
x64: .asciz "linux-x64"
arm64: .asciz "linux-arm64"
rv64: .asciz "linux-riscv64"
hint: .ascii "cao: invalid source, target, or path; expected a new output.\n"
# Input/output are buffered only in file mode; stdio stays interactive in raw mode.
.org 0x1000
buf_input:
 lbu t0,32(s5)
 beqz t0,1f
 sb zero,32(s5)
 sb t0,0(s0)
 ret
1:
 ld t0,16(s5)
 bnez t0,2f
 lw a0,0(s5)
 mv a1,s0
 li a2,1
 li a7,63
 ecall
 ret
2:
 li t3,4096
 add t3,s5,t3
 lw t0,40(s5)
 lw t1,44(s5)
 bltu t0,t1,3f
 lw a0,0(s5)
 mv a1,t3
 li a2,4096
 li a7,63
 ecall
 bltz a0,bad
 beqz a0,4f
 sw a0,44(s5)
 li t0,0
3:
 add t2,t3,t0
 lbu t1,0(t2)
 beqz t1,bad
 sb t1,0(s0)
 addi t0,t0,1
 sw t0,40(s5)
4:
 ret
buf_output:
 ld t0,16(s5)
 bnez t0,1f
 lw a0,8(s5)
 mv a1,s0
 li a2,1
 li a7,64
 ecall
 bne a0,a2,bad
 ret
1:
 lw t0,48(s5)
 li t1,8192
 add t1,t1,s5
 add t1,t1,t0
 lbu t2,0(s0)
 sb t2,0(t1)
 addi t0,t0,1
 sw t0,48(s5)
 ld t1,24(s5)
 addi t1,t1,1
 sd t1,24(s5)
 li t1,4096
 bne t0,t1,2f
 jal t4,flush
2:
 ret
flush:
 lw a2,48(s5)
 beqz a2,1f
 lw a0,8(s5)
 li a1,8192
 add a1,a1,s5
 li a7,64
 ecall
 bne a0,a2,bad
 sw zero,48(s5)
1:
 jr t4
.org 0x1500
code_start:
