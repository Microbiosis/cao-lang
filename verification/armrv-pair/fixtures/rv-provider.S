.option norelax
.option norvc
.text
.p2align 4
.globl provider
.type provider,@function
provider:
  addi a0,a0,23
  ret
.size provider,.-provider
