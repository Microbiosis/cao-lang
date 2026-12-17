.option norelax
.option norvc
.text
.globl _start
.type _start,@function
_start:
  auipc t0, 0
  addi t0,t0,32
  lw t1,0(t0)
  add t0,t0,t1
  li a0,19
  jalr ra,t0,0
  li a7,93
  ecall
.size _start,.-_start
.p2align 2
call_delta:
.reloc call_delta, R_RISCV_32_PCREL, provider
.word 0
.globl provider
.type provider,@function
provider:
  addi a0,a0,23
  ret
.size provider,.-provider
